import json, asyncio
from pathlib import Path
import pytest
from utils.auctions import parse_page, cursor_for, validate_progress
from utils.api import TornClient, TornError

def fixture(name):
    return json.loads((Path(__file__).parent/'fixtures'/name).read_text(encoding='utf-8'))

def test_real_100():
    data=fixture('auction_100.json'); rows,nxt=parse_page(data)
    assert len(rows)==100 and len({i for i,_ in rows})==100
    assert nxt==cursor_for(1796563780)
    assert any(json.loads(raw)['item']['type']=='Collectible' for _,raw in rows)
    assert [json.loads(raw) for _,raw in rows]==data['auctionhouse']

def test_real_older():
    rows,nxt=parse_page(fixture('auction_older.json'))
    assert len(rows)==20 and rows[0][0]==599614
    assert nxt==cursor_for(1796573235)
    validate_progress(cursor_for(1796578926),rows,nxt)
    assert set(i for i,_ in rows)<=set(i for i,_ in parse_page(fixture('auction_100.json'))[0])

def test_stalled():
    with pytest.raises(TornError,match='stalled'): validate_progress(cursor_for(100),[(1,'{"timestamp":100}')],cursor_for(100))

def test_outside_boundary():
    with pytest.raises(TornError,match='exceeds'): validate_progress(cursor_for(100),[(1,'{"timestamp":101}')],None)

def test_full_page_without_cursor():
    d=fixture('auction_100.json'); d['_metadata']['links']['prev']=None
    with pytest.raises(TornError): parse_page(d)

def test_invalid_key_suspension():
    class Response:
        status=200
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def json(self,**kwargs): return {'error':{'code':2}}
    class Session:
        closed=False
        calls=0
        def get(self,*args,**kwargs): self.calls+=1; return Response()
    async def run():
        c=TornClient(); c.session=Session(); url='https://api.torn.com/user/?key=example'
        with pytest.raises(TornError,match='code 2'): await c.get(url)
        with pytest.raises(TornError,match='suspended'): await c.get(url)
        assert c.session.calls==1
    asyncio.run(run())
