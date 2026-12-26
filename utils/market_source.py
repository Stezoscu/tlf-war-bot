"""Public equipment feeds. Never follow a supplied URL or persist metadata links."""
import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
import os
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from constants import get_api_key
from utils.api import TornError, client, get_json, live_scan
from utils.auction_analysis import integer, label, normalise

INTERVAL = {'market': 3600, 'auction': 900}
PAGE_LIMIT = 3
# WeaponBonusEnum from Torn OpenAPI 6.28.6. Armour uses the unfiltered feed.
BONUS_NAMES = {name.casefold(): name for name in (
    'Any|Achilles|Assassinate|Backstab|Berserk|Bleed|Blindfire|Blindside|Bloodlust|Burn|'
    'Comeback|Conserve|Cripple|Crusher|Cupid|Deadeye|Deadly|Demoralize|Disarm|Double-edged|'
    'Double Tap|Emasculate|Empower|Eviscerate|Execute|Expose|Finale|Focus|Freeze|Frenzy|'
    'Fury|Grace|Hazardous|Home run|Irradiate|Lacerate|Motivation|Paralyze|Parry|Penetrate|'
    'Plunder|Poison|Powerful|Proficience|Puncture|Quicken|Rage|Revitalize|Roshambo|'
    'Shock|Sleep|Slow|Smash|Smurf|Specialist|Spray|Storage|Stricken|Stun|Suppress|Sure Shot|'
    'Throttle|Toxin|Warlord|Weaken|Wind-up|Wither|All|Ranked'
).split('|')}
BASE = 'https://api.torn.com/v2/market/'
_heads = OrderedDict()
# Public names are transient and only valid for the exact observed publication.
_sellers = OrderedDict()


def remember_seller(entry,stamp):
    seller=entry.get('seller')
    name=label(seller.get('name')) if isinstance(seller,dict) else None
    if name:
        _sellers[(entry['id'],stamp)]=(name,integer(seller.get('id')))
    while len(_sellers)>6400:
        _sellers.popitem(last=False)


def seller_name(aid,stamp):
    return seller_info(aid,stamp)[0]


def seller_info(aid,stamp):
    if stamp and 0<=time.time()-stamp<=1800:
        return _sellers.get((aid,stamp),(None,None))
    return None,None
_locks = [asyncio.Lock() for _ in range(32)]


def require(condition):
    if not condition:
        raise ValueError('Unverified market page')


def background_expiry(now, stamp, delay, repeated):
    # Delay is a publication clock, not a guarantee about the next update.
    # Require identical observations and leave the boundary unextended.
    if repeated and delay==3600 and delay<=now-stamp<2*delay-120:
        return min(now+110,stamp+2*delay-120)
    return now


async def fetch_page(source, item, cursor=None, bonus=None, *, scheduled=False):
    key = get_api_key('items')
    if source == 'auction':
        key = os.getenv('TORN_API_KEY_AUCTIONS') or key
    if not key:
        raise TornError('Missing market credential')
    params = dict(limit=100, key=key)
    if source == 'auction':
        params.update(cat='ongoing', sort='ASC')
        if cursor is not None:
            params['from'] = cursor
        return await get_json(f'{BASE}{item}/auctionhouse?' + urlencode(params))
    if bonus:
        params['bonus'] = bonus
    if cursor is not None or bonus:
        if cursor is not None:
            params['offset'] = cursor
        return await get_json(f'{BASE}{item}/itemmarket?' + urlencode(params))
    # Share only the unfiltered first page with existing threshold and price tasks.
    async with _locks[item % len(_locks)]:
        now = time.time()
        previous=_heads.get(item)
        if previous and (previous[0]>now or
                         (scheduled and len(previous)>2 and previous[2]>now)):
            client.hits += 1
            return _heads[item][1]
        data = await get_json(f'{BASE}{item}/itemmarket?' + urlencode(params))
        meta = data.get('itemmarket') or {}
        stamp = integer(meta.get('cache_timestamp'))
        delay = integer(meta.get('cache_delay')) or 3600
        if stamp and stamp <= now:
            if not live_scan.get():
                client.lagged += int(now-stamp>=delay)
                if previous and previous[1].get('itemmarket',{}).get('cache_timestamp')==stamp:
                    client.repeats += 1
            same=(scheduled and previous and meta.get('cache_delay')==3600
                  and meta.get('listings') and previous[1].get('itemmarket')==meta)
            _heads[item] = (max(now + 30, min(stamp + delay, now + 3600)), data,
                            background_expiry(now,stamp,delay,same))
            if len(_heads) > 128:
                _heads.popitem(last=False)
        return data


@dataclass
class Scan:
    rows: dict = field(default_factory=dict)
    stamp: int = None
    delay: int = None
    pages: int = 0
    error: str = 'incomplete'


def equipment(source, item, entry, header):
    market = source == 'market'
    details = entry['item_details'] if market else entry['item']
    require(isinstance(details, dict))
    data = {**details, **{k:header[k] for k in ('id','name','type')}} if market else details
    require(integer(data['id']) == item and label(data['name']))
    uid = integer(data.get('uid'))
    identity = uid if market else integer(entry['id'])
    require(identity and integer(entry['price']) is not None)
    bonuses = details.get('bonuses')
    if bonuses is not None:
        require(isinstance(bonuses,list) and all(label(b['title']) for b in bonuses))
    if market:
        require(entry['price'] and integer(entry['amount']))
    else:
        require(integer(entry['timestamp']) and integer(entry['bids']) is not None)
    row = normalise(identity, {'item': data, 'price': entry['price']}, 0)
    for key in ('ended', 'sold'):
        del row[key]
    row.update(amount=entry['amount'] if market else None,
               bids=None if market else entry['bids'],
               ends=None if market else entry['timestamp'])
    return row


def continuation(link, source, item, cursor, entries, bonus):
    parts = urlsplit(link)
    market = source == 'market'
    endpoint = 'itemmarket' if market else 'auctionhouse'
    expected=f'/v2/market/{item}/{endpoint}' if item else '/v2/market/auctionhouse'
    require(parts.scheme == 'https' and parts.netloc == 'api.torn.com'
            and parts.path == expected and not parts.fragment)
    query = parse_qs(parts.query, keep_blank_values=True)
    name = 'offset' if market else 'from'
    require(set(query) <= {name, 'limit', 'key', 'comment', 'timestamp'} |
            ({'bonus'} if market else {'sort', 'cat', 'to'}))
    require(query.get('limit', ['100']) == ['100'] and len(query[name]) == 1)
    value = query[name][0]
    require(value.isascii() and value.isdigit() and len(value) <= 10)
    value = int(value)
    require(value > (cursor or 0) and entries)
    if market:
        require(value == (cursor or 0) + len(entries) and query.get('bonus') == ([bonus] if bonus else None))
    else:
        require(query.get('to', ['4102444800']) == ['4102444800']
                and query.get('cat') == ['ongoing']
                and [v.lower() for v in query.get('sort', ['asc'])] == ['asc']
                and value == entries[-1]['timestamp'])
    return value


async def scan(source, item, bonus=None, fetch=fetch_page, pause=16, *, local_bonus=None):
    result = Scan()
    cursor = total = None
    market = source == 'market'
    try:
        if local_bonus:
            require(market and bonus=='Any' and local_bonus in BONUS_NAMES.values())
        for page in range(4 if local_bonus else PAGE_LIMIT):
            if page:
                await asyncio.sleep(pause)
            data = await fetch(source, item, cursor, bonus if market else None)
            metadata = data['_metadata']
            links = metadata['links']
            require(page or links['prev'] is None)
            if market:
                body = data['itemmarket']
                header = body['item']
                require(integer(header['id']) == item)
                entries = body['listings']
                stamp, delay = body['cache_timestamp'], body.get('cache_delay')
                require(metadata.get('total') is None or integer(metadata['total']) is not None)
                if not page:
                    total = metadata.get('total')
                require(total == metadata.get('total'))
                if local_bonus:
                    require(total is not None)
            else:
                header = {}
                entries = data['auctionhouse']
                stamp, delay = data['auctionhouse_timestamp'], data['auctionhouse_delay']
            require(integer(stamp) and stamp <= time.time() + 60 and
                    (delay is None or (integer(delay) is not None and delay <= 2147483647)))
            if page and (stamp,delay)!=(result.stamp,result.delay):
                result.error='mixed publications'
                break
            require(isinstance(entries, list) and len(entries) <= 100 and (entries or not page))
            boundary = cursor or 0
            verified = {}
            if not market and page:
                require(entries[0]['timestamp'] == cursor and entries[0]['id'] in result.rows)
            for entry in entries:
                row = equipment(source, item, entry, header)
                if local_bonus:
                    require(row['bonuses'])
                if not market:
                    require(row['ends'] >= boundary)
                    boundary = row['ends']
                require(row['id'] not in verified)
                previous = result.rows.get(row['id'])
                if previous:
                    require(not market and previous == row and row['ends'] == cursor)
                verified[row['id']] = row
            if not market:
                for entry in entries:
                    remember_seller(entry,stamp)
            result.stamp, result.delay = stamp, delay
            result.rows.update(verified)
            result.pages += 1
            if market and total is not None and links['next'] is not None and len(result.rows)>=total:
                result.error='inconsistent continuation'
                break
            if links['next'] is None:
                if total is not None and total!=len(result.rows):
                    result.error='terminal total mismatch'
                    break
                require(len(entries) < 100 or total == len(result.rows))
                result.error = None
                break
            cursor = continuation(links['next'], source, item, cursor, entries, bonus)
        else:
            result.error = 'page cap'
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        result.error = 'unverified page'
    except TornError:
        result.error = 'request failed'
    if local_bonus:
        result.rows={k:r for k,r in result.rows.items()
                     if any(b['title'].casefold()==local_bonus.casefold() for b in r['bonuses'])}
    return result
