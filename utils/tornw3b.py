"""Anonymous TornW3B reads. No scheduler, credentials or persistent sink."""
import asyncio
from collections import deque
from datetime import datetime
from email.utils import parsedate_to_datetime
import json
import time

import aiohttp

BASE = 'https://weav3r.dev/api'
LIVE_APPROVED = False


class Limited(Exception):
    """Skip this poll. Never block the official Torn client."""


class Budget:
    def __init__(self, rpm=5, clock=time.monotonic):
        if type(rpm) is not int or not 1 <= rpm <= 5:
            raise ValueError('Choose 1 to 5 requests per minute.')
        self.rpm, self.clock = rpm, clock
        self.calls = deque()
        self.resume = 0

    def take(self):
        now = self.clock()
        while self.calls and self.calls[0] <= now-60:
            self.calls.popleft()
        if now < self.resume or len(self.calls) >= self.rpm:
            raise Limited
        self.calls.append(now)

    def pause(self, header):
        try:
            seconds = int(header)
        except (TypeError, ValueError):
            try:
                seconds = parsedate_to_datetime(header).timestamp()-time.time()
            except (ValueError, TypeError, OverflowError, AttributeError):
                seconds = 60
        self.resume = max(self.resume, self.clock()+max(60, seconds))


SHARED = Budget()


async def anonymous(url, params):
    if not LIVE_APPROVED:
        raise PermissionError('TornW3B live access disabled')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8),
                                     cookie_jar=aiohttp.DummyCookieJar()) as session:
        async with session.get(url, params=params, allow_redirects=False) as response:
            if response.status != 200:
                return response.status, response.headers.get('Retry-After'), None
            body = bytearray()
            async for part in response.content.iter_chunked(32768):
                body.extend(part)
                if len(body) > 1048576:
                    raise ValueError('Oversized provider response')
            return 200, None, json.loads(body)


def positive(n):
    if type(n) is not int or not 0 < n < 2**63:
        raise ValueError('Invalid integer')
    return n


class Client:
    def __init__(self, transport=anonymous, budget=SHARED):
        self.transport, self.budget = transport, budget

    async def page(self, item, name, ranked, index=0):
        if self.transport is anonymous and not LIVE_APPROVED:
            raise PermissionError('TornW3B live access disabled')
        positive(item)
        if type(index) is not int or not 0 <= index < 3 or not name.strip() or len(name)>80:
            raise ValueError('Invalid watch or page')
        route = '/ranked-weapons' if ranked else f'/marketplace/{item}'
        params = dict(weaponName=name, offset=index*100) if ranked else dict(page=index+1)
        self.budget.take()
        try:
            status, retry, data = await self.transport(BASE+route, dict(params,limit=100))
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise ValueError('Provider request failed') from None
        if status == 429:
            self.budget.pause(retry)
            raise Limited
        if status != 200 or not isinstance(data,dict):
            raise ValueError('Provider unavailable')
        return data


def stat(v):
    if v is None:
        return None
    if isinstance(v,bool) or not 0 <= float(v) <= 1e6:
        raise ValueError('Invalid stat')
    return float(v)


def normalise(r, item, name, ranked, generated, now):
    if ranked and r.get('source') in ('item_market','auction'):
        return None
    if ranked and (r.get('source') != 'bazaar' or r['itemName'].casefold()!=name.casefold()):
        raise ValueError
    uid = r['uid']
    if not isinstance(uid,str) or not uid.isascii() or not uid.isdigit():
        raise ValueError
    uid = positive(int(uid))
    if (positive(r['itemId' if ranked else 'item_id'])!=item or positive(r['quantity'])!=1
            or positive(r['price'])<=1 or r.get('sponsored')):
        raise ValueError
    x = dict(source='bazaar', name=name, item_id=item, uid=uid, identity=uid, price=r['price'],
             collected=now, generated=generated, bonuses=[], route='ranked' if ranked else 'book')
    if ranked:
        updated = datetime.fromisoformat(r['lastUpdated'])
        if updated.tzinfo is None or updated.timestamp()>now:
            raise ValueError
        if r['rarity'] not in ('Yellow','Orange','Red'):
            raise ValueError
        bonuses = r.get('bonuses')
        x.update(stamp=positive(int(updated.timestamp())), rarity=r['rarity'].lower(),
                 category=r.get('weaponType'), armour=None,
                 bonuses=[dict(title=b['bonus'].strip(),value=stat(b['value']))
                          for b in ({} if bonuses is None else bonuses).values()],
                 **{k:stat(r.get(k)) for k in ('damage','accuracy','quality')})
    else:
        checked = positive(r['last_checked'])
        changed = positive(r['content_updated'])
        if not changed <= min(generated,checked) or max(generated,checked)>now:
            raise ValueError
        x.update(provider_id=positive(r['id']), checked=checked, changed=changed,
                 stamp=min(generated,checked))
    return x


async def scan(client, item, name, ranked, clock=time.time):
    """Return one bounded snapshot or reject it atomically. Never publish absences."""
    rows, total, generated = [], None, None
    for index in range(3):
        page = await client.page(item,name,ranked,index)
        try:
            now = int(clock())
            entries = page['weapons' if ranked else 'listings']
            count = page['total_count']
            if type(count) is not int or not 0 <= count <= 300 or total not in (None,count):
                raise ValueError
            total = count
            if not isinstance(entries,list) or len(entries)!=min(100,total-index*100):
                raise ValueError
            more = total > (index+1)*100
            if not ranked:
                stamp = positive(page['generated_at'])
                if (stamp>now or generated not in (None,stamp) or page['has_more'] is not more
                        or positive(page['page'])!=index+1 or positive(page['item_id'])!=item
                        or page['item_name'].casefold()!=name.casefold()):
                    raise ValueError
                generated = stamp
            for entry in entries:
                row = normalise(entry,item,name,ranked,generated,now)
                if row:
                    rows.append(row)
            if not more:
                if len({r['uid'] for r in rows})!=len(rows):
                    raise ValueError
                return rows
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            raise ValueError('Incomplete TornW3B scan') from None
    raise ValueError('Page cap')
