"""Only run against a fresh local initdb. Never accept a caller-supplied DSN."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

import asyncpg
import pytest

from utils import auction_live as live
from utils.auctions import cursor_for
from utils.database import migrate


@pytest.fixture(scope='session')
def cluster(disposable_postgres):
    return disposable_postgres


def start_cluster():
    if os.getenv('RUN_DISPOSABLE_PG') != '1':
        pytest.skip('Set RUN_DISPOSABLE_PG=1 to create a temporary loopback cluster')
    bindir = Path(os.getenv('TEST_PG_BIN', 'C:/Program Files/PostgreSQL/17/bin'))
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('PG', 'TORN_', 'DATABASE_', 'BOT_TOKEN'))}
    with tempfile.TemporaryDirectory(prefix='auction-pg-') as tmp:
        root = Path(tmp)
        data = root / 'data'
        password = secrets.token_hex(24)
        role = 'test_' + secrets.token_hex(8)
        pw = root / 'pw'
        pw.write_text(password, encoding='ascii')
        def run(tool, *args):
            subprocess.run([str(bindir / tool), '-D', str(data), *args],
                           env=env, check=True, cwd=tmp)
        run('initdb', '-A', 'scram-sha-256', '-U', role, '--pwfile', str(pw),
            '--no-locale', '-E', 'UTF8')
        pw.unlink()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        options = f'-h 127.0.0.1 -p {port} -c jit=off'
        if os.name != 'nt':
            options += " -c unix_socket_directories=''"
        run('pg_ctl', '-l', str(root/'log'), '-o', options, '-w', 'start')
        try:
            async def connect():
                conn = await asyncpg.connect(host='127.0.0.1', port=port, user=role,
                                             password=password, database='postgres', ssl=False)
                assert Path(await conn.fetchval('SHOW data_directory')).resolve() == data.resolve()
                return conn
            yield connect
        finally:
            run('pg_ctl', '-m', 'fast', '-w', 'stop')


def isolated(test):
    def run(cluster, monkeypatch):
        monkeypatch.setenv('TORN_API_KEY_AUCTIONS', 'fixture-secret')
        async def scenario():
            conn = await cluster()
            schema = 'scenario_' + secrets.token_hex(5)
            await conn.execute(f'CREATE SCHEMA {schema}; SET search_path TO {schema}')
            async def another():
                new = await cluster()
                await new.execute(f'SET search_path TO {schema}')
                return new
            try:
                await migrate(conn)
                await test(conn, another)
            finally:
                await conn.close()
        asyncio.run(scenario())
    return run


NOW = int(time.time())
BASE = NOW - 20000
CFG = live.Settings(earliest=NOW-500000, anchor_id=1, anchor_ts=BASE)


def page(*pairs, terminal=False):
    rows = [{'id': i, 'timestamp': ts, 'item': {'type': 'Collectible'}} for i, ts in pairs]
    link = None if terminal else cursor_for(rows[-1]['timestamp'])
    return {'auctionhouse': rows, '_metadata': {'links': {'prev': link}}}


async def ready(c):
    await c.execute("UPDATE auction_backfill SET complete=true,pages=6054")
    await live.store_rows(c, page((1, BASE))['auctionhouse'])
    assert await live.bootstrap(c, CFG) is None


async def state(c, stream='primary'):
    return await c.fetchrow('SELECT * FROM auction_live_state WHERE stream=$1', stream)


async def step(c, data, stream='primary'):
    async def fetch(url):
        assert not c.is_in_transaction()
        assert url.startswith(cursor_for((await state(c, stream))['cursor_to']) + '&key=')
        if isinstance(data, BaseException):
            raise data
        return data
    return await live.scan(c, stream, CFG, fetch)


@isolated
async def test_upgrade_and_historical_preservation(c, another):
    await c.execute("""DROP TABLE auction_live_state,auction_anomaly;
        DELETE FROM market_schema_version WHERE version=3;
        INSERT INTO auction_pages VALUES('fixture',100);
        UPDATE auction_backfill SET complete=true,pages=6054""")
    before = await c.fetchrow('SELECT * FROM auction_backfill')
    await migrate(c)
    await migrate(c)
    await ready(c)
    await step(c, page((2, NOW), (1, BASE), (3, BASE-4000)))
    assert await c.fetchrow('SELECT * FROM auction_backfill') == before
    assert await c.fetchval('SELECT row_count FROM auction_pages') == 100
    assert await c.fetchval('SELECT count(*) FROM auction_live_state') == 2
    assert await c.fetchval('SELECT count(*) FROM market_schema_version') == 3


@isolated
async def test_bootstrap(c, another):
    assert 'waiting' in await live.bootstrap(c, CFG)
    await c.execute('UPDATE auction_backfill SET complete=true')
    assert 'earliest' in await live.bootstrap(c, live.Settings())
    await live.store_rows(c, [{'id': 1, 'timestamp': 10}, {'id': 2, 'timestamp': NOW+90000}])
    assert 'mismatch' in await live.bootstrap(c, CFG)
    for i, ts in [(1, 10), (2, NOW+90000), (0, 0)]:
        assert 'anchor' in await live.bootstrap(c, live.Settings(earliest=CFG.earliest,
                                                anchor_id=i, anchor_ts=ts))
    assert (await state(c))['covered_through'] is None


@isolated
async def test_restart_ties_arrivals_and_replay(c, another):
    await ready(c)
    assert await step(c, page((5, NOW-20), (4, BASE+100))) == 30
    s = await state(c)
    assert (s['covered_through'], s['recovery_floor'], s['recovery_head'], s['cursor_to']) == (
        BASE, BASE-3600, NOW-20, BASE+100)
    db = await another()
    try:
        assert await live.bootstrap(db, CFG) is None
        await step(db, page((4, BASE+100), (1, BASE), (3, BASE-3600)))
        assert (await state(db))['covered_through'] == BASE
        assert await step(db, page((3, BASE-3600), (2, BASE-3600), (6, BASE-3601))) == 0
        assert (await state(db))['covered_through'] == NOW-20
        current = page((7, NOW), (5, NOW-20), (4, BASE+100))
        assert await step(db, current) == 60
        await step(db, current)
        s = await state(db)
        assert s['covered_through'] == NOW and s['inserted'] == 6 and s['duplicates'] == 8
        assert await db.fetchval('SELECT count(*) FROM auction_raw') == 7
    finally:
        await db.close()


@isolated
async def test_reconciliation_independent(c, another):
    await ready(c)
    await step(c, page((2, NOW), (3, BASE+100)), 'reconcile')
    assert (await state(c, 'reconcile'))['cursor_to'] == BASE+100
    assert await step(c, page((3, BASE+100), (4, NOW-180000)), 'reconcile') == 86400
    assert (await state(c, 'reconcile'))['last_completed_at']
    assert (await state(c))['covered_through'] == BASE


@isolated
async def test_conflicts_and_bad_pages(c, another):
    await ready(c)
    bad = page((1, NOW+600))
    bad['auctionhouse'][0]['key'] = 'fixture-secret'
    for _ in range(2):
        await step(c, bad)
    evidence = await c.fetchrow('SELECT * FROM auction_anomaly')
    assert evidence['observations'] == 2 and 'fixture-secret' not in evidence['evidence']
    await step(c, page((1, NOW), (4, BASE-4000)))
    assert (await state(c))['covered_through'] == BASE
    good = page((1, BASE), (4, BASE-4000))
    good['auctionhouse'][0]['price'] = 99
    await step(c, good)
    assert (await state(c))['conflicts'] == 2
    original = json.loads(await c.fetchval('SELECT payload FROM auction_raw WHERE id=1'))
    assert original['timestamp'] == BASE and 'price' not in original


@isolated
async def test_rollback_after_insert(c, another):
    await ready(c)
    await c.execute('ALTER TABLE auction_live_state ADD CHECK (cursor_to IS NULL)')
    with pytest.raises(asyncpg.CheckViolationError):
        await step(c, page((2, NOW), (3, BASE+1)))
    assert await c.fetchval('SELECT count(*) FROM auction_raw') == 1
    assert (await state(c))['pages'] == 0


@isolated
async def test_session_exclusion(c, another):
    other = await another()
    try:
        query = 'SELECT pg_try_advisory_lock($1)'
        assert await c.fetchval(query, live.LOCK_ID)
        assert not await other.fetchval(query, live.LOCK_ID)
        await c.reset()
        assert await other.fetchval(query, live.LOCK_ID)
    finally:
        await other.close()


@isolated
async def test_failures_cancel_and_stall(c, another):
    await ready(c)
    for delay in [60,120,240,300]:
        assert await step(c, live.TornError('Torn API error code 2')) == delay
    assert 'authentication' in (await state(c))['last_error']
    with pytest.raises(asyncio.CancelledError):
        await step(c, asyncio.CancelledError())
    await step(c, page((2, NOW), (1, BASE)))
    await step(c, page(*[(i, BASE) for i in range(1,101)]))
    assert (await state(c))['last_error'] == 'pagination stalled'
    for bad in [page(terminal=True), page((1, BASE), terminal=True)]:
        await step(c, bad)
        assert (await state(c))['cursor_to'] == BASE
    status = live.Worker().health([await state(c)])
    assert 'WARNING' in status and 'fixture-secret' not in status


@isolated
async def test_fourteen_old_observations(c, another):
    await ready(c)
    observations = page((2, NOW), *[(i, 100-i) for i in range(3,17)])
    await step(c, observations)
    await step(c, observations)
    assert await c.fetchval('SELECT count(*) FROM auction_anomaly WHERE observations=2') == 14
    assert (await state(c))['covered_through'] == BASE
    assert await c.fetchval('SELECT count(*) FROM auction_raw') == 1


@isolated
async def test_schedule_database_and_disconnect(c, another):
    await ready(c)
    from unittest.mock import patch, AsyncMock
    cancelled = asyncio.CancelledError()
    with patch.object(live.client, 'get', AsyncMock(return_value=page((2, NOW), (1, BASE), (4, BASE-4000)))), \
         patch.object(live.asyncio, 'sleep', AsyncMock(side_effect=[None, cancelled])):
        with pytest.raises(asyncio.CancelledError):
            await live.Worker().schedule(c)
    assert (await state(c))['last_completed_at']
    db = await another()
    async def disconnect(url):
        await db.close()
        return page((3, NOW+1), (1, BASE))
    with pytest.raises(asyncpg.InterfaceError):
        await live.scan(db, 'primary', CFG, disconnect)
    assert (await state(c))['covered_through'] == NOW


@isolated
async def test_read_only_diagnostics(c, another):
    await ready(c)
    await live.store_rows(c, [{'id': 2, 'timestamp': 'bad'}, {'id': 3, 'timestamp': -1}])
    sql = Path(__file__).resolve().parents[1] / 'docs' / 'auction_preflight.sql'
    await live.store_rows(c, [{'id': 4, 'timestamp': NOW+86400}] +
                          [{'id': i, 'timestamp': i} for i in range(5, 19)])
    script = sql.read_text(encoding='utf-8')
    await c.execute(script)
    # Inspect the same report and plan on synthetic data, never on production.
    prefix, report = script.split('WITH policy AS (', 1)
    report = 'WITH policy AS (' + report.split('COMMIT;', 1)[0]
    await c.execute(prefix)
    try:
        assert await c.fetchval('SHOW transaction_read_only') == 'on'
        plan = await c.fetch('EXPLAIN ' + report)
        assert sum(' on auction_raw' in r[0] for r in plan) == 1
        rows = await c.fetch(report)
        totals = json.loads(rows[0]['evidence'])
        assert totals['raw_rows'] == 18 and totals['malformed'] == 2
        assert totals['future_over_60s'] == 1 and totals['below_approved_minimum'] is None
        oldest = [json.loads(r['evidence']) for r in rows if r['section'] == '2_oldest']
        assert [r['id'] for r in oldest[:14]] == list(range(5, 19))
        assert oldest[13]['next_gap_s'] == BASE-18
        assert json.loads(rows[-1]['evidence'])['ts'] == 5
        bounds = await c.fetchrow(report.replace('NULL::bigint AS earliest', '100::bigint AS earliest'))
        reviewed = json.loads(bounds['evidence'])
        assert reviewed['below_approved_minimum'] == 14
        assert reviewed['earliest_candidate'] == reviewed['latest_candidate'] == BASE
    finally:
        await c.execute('ROLLBACK')
    assert await c.fetchval('SELECT count(*) FROM auction_raw') == 18


@isolated
async def test_tolerated_clock_skew_never_promotes_future(c, another):
    await ready(c)
    now = int(time.time())
    await step(c, page((2, now+50), (1, BASE), (3, BASE-4000)))
    s = await state(c)
    assert s['latest_observed'] == now+50
    assert BASE < s['covered_through'] <= int(time.time())


@isolated
async def test_missing_initial_anchor_terminal_repeat(c, another):
    await ready(c)
    old = await c.fetchrow('SELECT * FROM auction_backfill')
    # Exact REL-029 reproduction. Even a legitimate terminal null cannot prove continuity.
    response = page((2, NOW), (3, BASE-3601), terminal=True)
    for _ in range(2):
        await step(c, response)
    s = await state(c)
    assert s['covered_through'] == BASE and not s['last_completed_at']
    assert json.loads(s['expected']) == [[1, BASE]] and json.loads(s['seen']) == []
    assert s['last_response_at'] and not s['last_valid_page_at']
    assert s['last_error'] == 'missing continuity witness'
    rows = await c.fetch('SELECT auction_id, observations FROM auction_anomaly')
    assert [tuple(row) for row in rows] == [(1, 2)]
    assert await c.fetchrow('SELECT * FROM auction_backfill') == old


@isolated
async def test_missing_anchor_across_intermediate_page(c, another):
    await ready(c)
    await step(c, page((2, NOW), (3, BASE+100)))
    before = await state(c)
    await step(c, page((3, BASE+100), (4, BASE-1)))
    blocked = await state(c)
    assert blocked['cursor_to'] == BASE+100 and blocked['covered_through'] == BASE
    assert blocked['last_valid_page_at'] == before['last_valid_page_at']
    assert blocked['last_error'] == 'missing continuity witness'
    await step(c, page((3, BASE+100), (1, BASE), (4, BASE-1)))
    assert json.loads((await state(c))['seen']) == [[1, BASE]]
    await step(c, page((4, BASE-1), (5, BASE-4000)))
    assert (await state(c))['covered_through'] == NOW


@isolated
async def test_restart_after_verification_and_reconcile_isolation(c, another):
    await ready(c)
    await step(c, page((2, NOW), (1, BASE), (3, BASE-1)))
    saved = await state(c)
    assert json.loads(saved['seen']) == [[1, BASE]]
    assert saved['last_valid_page_at'] and not saved['last_completed_at']
    await step(c, page((2, NOW), (4, NOW-180000)), 'reconcile')
    assert await state(c) == saved
    db = await another()
    try:
        await migrate(db)
        assert await live.bootstrap(db, CFG) is None
        assert await state(db) == saved
        await step(db, page((3, BASE-1), (5, BASE-4000)))
        s = await state(db)
        assert s['covered_through'] == NOW and s['last_completed_at']
        assert json.loads(s['last_verified']) == [[1, BASE]]
        assert json.loads(s['expected']) == [[2, NOW]] and not json.loads(s['seen'])
    finally:
        await db.close()


@isolated
async def test_conflict_is_not_a_witness(c, another):
    await ready(c)
    await step(c, page((2, NOW), (1, BASE+1), (4, BASE-4000)))
    s = await state(c)
    assert s['last_error'] == 'conflicting auction timestamp'
    assert not s['last_valid_page_at'] and not s['last_completed_at']
    assert not json.loads(s['seen']) and s['covered_through'] == BASE
    assert s['conflicts'] == 1


@isolated
async def test_subsequent_multi_witness_cycle(c, another):
    await ready(c)
    await step(c, page((9, NOW-5), (8, NOW-5), (7, NOW-20), (1, BASE), (6, BASE-4000)))
    s = await state(c)
    witnesses = [[8, NOW-5], [9, NOW-5], [7, NOW-20]]
    assert json.loads(s['expected']) == witnesses
    # Same timestamp with a different ID must not replace the missing witness.
    await step(c, page((10, NOW), (8, NOW-5), (11, NOW-5), (7, NOW-20), (1, BASE)))
    blocked = await state(c)
    assert blocked['covered_through'] == NOW-5
    assert blocked['last_completed_at'] == s['last_completed_at']
    assert blocked['last_valid_page_at'] == s['last_valid_page_at']
    assert json.loads(blocked['expected']) == witnesses
    assert await c.fetchval('SELECT auction_id FROM auction_anomaly') == 9
    await step(c, page((10, NOW), (8, NOW-5), (9, NOW-5), (7, NOW-20), (1, BASE)))
    recovered = await state(c)
    assert recovered['covered_through'] == NOW and not recovered['last_error']
    assert json.loads(recovered['last_verified']) == witnesses


@isolated
async def test_continuity_transaction_rollback(c, another):
    await ready(c)
    await c.execute('ALTER TABLE auction_live_state ADD CHECK (last_valid_page_at IS NULL)')
    with pytest.raises(asyncpg.CheckViolationError):
        await step(c, page((2, NOW), (1, BASE), (3, BASE-100)))
    s = await state(c)
    assert not json.loads(s['seen']) and not json.loads(s['candidates'])
    assert not s['cursor_to'] and s['covered_through'] == BASE
    assert s['last_response_at'] and not s['last_valid_page_at']
    assert await c.fetchval('SELECT count(*) FROM auction_raw') == 1


@isolated
async def test_invalid_responses_do_not_mask_stale_pages(c, another):
    from utils.api import TornResponseError
    await ready(c)
    await step(c, page((2, NOW), (1, BASE), (3, BASE-4000)))
    await c.execute("""UPDATE auction_live_state SET last_valid_page_at=now()-interval '10 minutes',
                     last_completed_at=now()-interval '10 minutes' WHERE stream='primary'""")
    initial = await state(c)
    previous = initial['last_response_at']
    for response in [TornResponseError('bad JSON'), {}, page(terminal=True)]:
        await step(c, response)
        s = await state(c)
        assert s['last_response_at'] >= previous
        previous = s['last_response_at']
        assert s['last_valid_page_at'] == initial['last_valid_page_at']
        assert s['last_completed_at'] == initial['last_completed_at']
    await step(c, live.TornError('timeout'))
    s = await state(c)
    assert s['last_response_at'] == previous
    worker = live.Worker()
    worker.enabled = True
    health = worker.health([s])
    for label in ['BLOCKED', 'coverage incomplete', 'response', 'valid page', 'STALE',
                  'completed scan', 'WARNING']:
        assert label in health
    await step(c, page((2, NOW), (1, BASE)))
    valid = await state(c)
    assert valid['last_valid_page_at'] > initial['last_valid_page_at']
    assert valid['last_completed_at'] > initial['last_completed_at']
    assert 'BLOCKED' not in worker.health([valid])


@isolated
async def test_witness_at_inclusive_tie_not_skipped(c, another):
    await ready(c)
    await step(c, page((2, NOW), (3, BASE)))
    saved = await state(c)
    assert saved['cursor_to'] == BASE and not json.loads(saved['seen'])
    assert not saved['last_error']
    await step(c, page((3, BASE), (1, BASE), (4, BASE-3601)))
    assert (await state(c))['covered_through'] == NOW
