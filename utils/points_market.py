from constants import get_api_key
from utils.api import get_json, TornError
from urllib.parse import urlencode

def lowest_price(data):
    rows = data.get('pointsmarket')
    if isinstance(rows, dict): rows = list(rows.values())
    if not isinstance(rows, list) or not rows:
        raise TornError('No points listings')
    prices = []
    for row in rows:
        if not isinstance(row, dict): raise TornError('Unexpected points listing')
        price = row.get('cost', row.get('price'))
        if type(price) is not int or price <= 0: raise TornError('Unexpected points price')
        prices.append(price)
    return min(prices)

async def get_points_price():
    key = get_api_key('points')
    return lowest_price(await get_json('https://api.torn.com/v2/market/pointsmarket?' + urlencode({'key': key or ''})))
