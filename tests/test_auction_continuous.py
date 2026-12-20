import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from utils import auction_live as live
from utils.api import TornClient, TornError

CFG = live.Settings(earliest=100)
STATE = dict(cursor_to=None, recovery_head=None, covered_through=500)


def page(prev=None, times=(600, 400)):
    return {'auctionhouse': [{'id': i+1, 'timestamp': ts} for i, ts in enumerate(times)],
            '_metadata': {'links': {'prev': prev}}}


@pytest.mark.parametrize('prev', ['', False, 0, {}, [], 10, 'bad',
                                  live.cursor_for(400)+'&to=400'])
def test_malformed_prev(prev):
    with pytest.raises(live.Gap):
        live.inspect_page(page(prev), STATE, 450, 700, CFG)


@pytest.mark.parametrize('times', [(0,), (-5,), (True,), (2.1,), ('500',), (99,),
                                   (761,), (400, 600), (400,), (500,), ()])
def test_invalid_or_incomplete(times):
    with pytest.raises(live.Gap):
        live.inspect_page(page(times=times), STATE, 450, 700, CFG)


def test_valid_terminal_and_missing_boundary():
    assert live.inspect_page(page(), STATE, 450, 700, CFG) == (600, 400)
    with pytest.raises(live.Gap, match='inclusive'):
        live.inspect_page(page(), dict(STATE, cursor_to=650), 450, 700, CFG)


@pytest.mark.parametrize('field,value', [('POLL','1'),('RETRY_MAX','20'),('PAGE','0'),
                                         ('LOOKBACK','2'),('FUTURE','301'),('WARN','abc'),
                                         ('ANCHOR_ID','-3'),('STALE','59')])
def test_invalid_settings(monkeypatch, field, value):
    monkeypatch.setenv('AUCTION_'+field, value)
    with pytest.raises(ValueError):
        live.Settings.load()


def test_activation_reconnect_and_shutdown(monkeypatch):
    async def scenario():
        worker = live.Worker()
        monkeypatch.setenv('AUCTION_CONTINUOUS_ENABLED', '0')
        worker.start(object())
        assert worker.task is None
        monkeypatch.setenv('AUCTION_CONTINUOUS_ENABLED', '1')
        worker.start(None)
        assert 'unavailable' in worker.summary()
        event = asyncio.Event()
        async def wait(pool):
            await event.wait()
        monkeypatch.setattr(worker, 'run', wait)
        worker.start(object())
        task = worker.task
        worker.start(object())
        assert worker.task is task
        await asyncio.sleep(0)
        await worker.close()
        assert task.cancelled()
        event.set()
        worker.start(object())
        await worker.task
        assert 'unexpected termination' in worker.summary()
    asyncio.run(scenario())


def test_schedule_interleaves_and_rechecks(monkeypatch):
    clock = [0]
    visits = []
    async def sleep(delay):
        clock[0] += delay
    async def scan(conn, stream, cfg, fetch):
        visits.append((stream, clock[0]))
        if len(visits) == 6:
            raise asyncio.CancelledError
        if len(visits) == 1:
            return 0
        if stream == 'primary':
            return cfg.poll
        return cfg.page if len(visits) == 3 else cfg.reconcile
    monkeypatch.setattr(live, 'time', SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(live, 'asyncio', SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(live, 'scan', scan)
    conn = SimpleNamespace(fetchval=AsyncMock(return_value=0))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(live.Worker().schedule(conn))
    assert visits == [('primary', 0), ('primary', 0), ('reconcile', 30),
                      ('primary', 60), ('reconcile', 90), ('primary', 120)]
    conn.fetchval.assert_awaited_once()


@pytest.mark.parametrize('status', [429, 503, 0])
def test_transport_failures_are_sanitised(status):
    class Response:
        async def __aenter__(self):
            if not status:
                raise asyncio.TimeoutError('fixture-secret')
            self.status = status
            return self
        async def __aexit__(self, *args):
            pass
    client = TornClient()
    client.session = SimpleNamespace(closed=False, get=lambda *a, **kw: Response())
    with pytest.raises(TornError) as error:
        asyncio.run(client.get(live.cursor_for() + '&key=fixture-secret'))
    assert 'fixture-secret' not in str(error.value)
    assert len(client.calls) == 1


def test_worker_log_sanitised(monkeypatch, capsys):
    class Broken:
        def acquire(self, **kwargs):
            raise RuntimeError('fixture-secret')
    async def stop(delay):
        raise asyncio.CancelledError
    monkeypatch.setattr(live, 'asyncio', SimpleNamespace(sleep=stop, CancelledError=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(live.Worker().run(Broken()))
    log = capsys.readouterr().out
    assert 'RuntimeError' in log and 'fixture-secret' not in log


def test_bot_health_and_setup_offline(monkeypatch, tmp_path):
    monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path))
    monkeypatch.setenv('MPLBACKEND', 'Agg')
    import tfl_war_bot as app
    async def scenario():
        monkeypatch.setattr(app, 'initialise', AsyncMock(return_value=None))
        await app.bot.setup_hook()
        assert app.bot.live.task is None
        interaction = SimpleNamespace(response=AsyncMock(), followup=AsyncMock())
        await app.health.callback(interaction)
        message = interaction.followup.send.await_args.args[0]
        assert app.VERSION in message and 'Continuous disabled' in message
        assert interaction.followup.send.await_args.kwargs['ephemeral']
        monkeypatch.setattr(app, 'started', True)
        await app.on_ready()
        assert app.bot.live.task is None
    asyncio.run(scenario())


@pytest.mark.parametrize('body', [None, [], {'error': {'code': 2}}])
def test_rejected_http_response_distinct_from_transport_error(body):
    from utils.api import TornResponseError

    class Response:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def json(self, **kwargs):
            if body is None:
                raise ValueError('fixture-secret')
            return body

    client = TornClient()
    client.session = SimpleNamespace(closed=False, get=lambda *a, **kw: Response())
    with pytest.raises(TornResponseError) as error:
        asyncio.run(client.get(live.cursor_for() + '&key=fixture-secret'))
    assert 'fixture-secret' not in str(error.value)
