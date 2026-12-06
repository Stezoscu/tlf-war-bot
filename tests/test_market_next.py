import os, json
import pytest
from utils.points_market import lowest_price
from utils.auctions import parse_page, clean_cursor
from utils.api import TornError

def test_points():
    assert lowest_price({'pointsmarket':[{'cost': 45},{'cost': 40}]}) == 40
    assert lowest_price({'pointsmarket':{'1':{'cost':40}}}) == 40
@pytest.mark.parametrize('data',[{}, {'pointsmarket':[]},{'pointsmarket':[{'cost':0}]}])
def test_invalid_points(data):
    with pytest.raises(TornError): lowest_price(data)
def test_auction_page():
    rows,nxt = parse_page({'auctionhouse':[{'id':1,'timestamp':100,'item':{'id':2}}], '_metadata':{'links':{'prev':'https://api.torn.com/v2/market/auctionhouse?to=100&key=secret'}}})
    assert rows[0][0]==1 and json.loads(rows[0][1])['item']['id']==2
    assert nxt.endswith('&to=100') and 'secret' not in nxt
def test_last_page():
    assert parse_page({'auctionhouse':[], '_metadata':{'links':{'prev':None}}}) == ([],None)
@pytest.mark.parametrize('data',[{}, {'auctionhouse':[{'id':0}], '_metadata':{'links':{'prev':None}}}, {'auctionhouse':[]}])
def test_invalid_page(data):
    with pytest.raises(TornError): parse_page(data)
def test_bad_cursor():
    with pytest.raises(TornError): clean_cursor('https://example.com/v2/market/auctionhouse')
def test_perk_lookup(tmp_path, monkeypatch):
    from utils.perks import lookup_perk
    assert lookup_perk({'Candle Shop':'x'}, ' candle  SHOP ') == 'x'
