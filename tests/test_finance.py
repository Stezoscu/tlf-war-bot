import json
import pytest
from test_auction_database import cluster, isolated
from utils import finance as f


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(f.bank,'BANK_FILE',str(tmp_path/'bank.json'))
    p = tmp_path/'insurance.json'
    monkeypatch.setattr(f.happy_insurance,'HAPPY_INSURANCE_LOG_FILE',str(p))
    f.bank.save_bank_data({'1':20,'2':-1})
    return p


def test_interruption(files,monkeypatch):
    def fail(*a):
        raise OSError()
    monkeypatch.setattr(f.bank,'update_balance',fail)
    with pytest.raises(OSError):
        f.apply(10,5,1,'withdraw',-30)
    assert not f.apply(11,5,1,'withdraw',-30)
    assert f.bank.get_balance(1)==20


@isolated
async def test_mirror(c,another):
    from pathlib import Path
    files=Path(f.happy_insurance.HAPPY_INSURANCE_LOG_FILE)
    await c.execute('CREATE TABLE IF NOT EXISTS market_schema_version(version integer PRIMARY KEY)')
    files.write_text(json.dumps([dict(sender_id=10,timestamp=1,coverage_end='2026-01-01T00:00:00Z')]*2))
    assert f.apply(10,5,1,'withdraw',-30)
    assert not f.apply(10,5,1,'withdraw',-30)
    assert f.apply(11,5,1,'adjust',1)
    for _ in range(2):
        await f.migrate(c)
        assert await f.compare(c)==(0,0)
        await f.insurance(c)
    assert f.bank.get_balance(1)==-9
    assert len(await f.history(c,1))==2 and not await f.history(c,2)
    assert await c.fetchval('SELECT count(*) FROM xanax_evidence')==2
    f.bank.update_balance(2,1)
    assert await f.compare(c)==(1,0)
