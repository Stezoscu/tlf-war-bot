"""Bounded, private auction discovery. Search never publishes a scan or infers absence."""
import asyncio
import json
import math
import os
import secrets
import time
from collections import deque
from urllib.parse import urlencode

import discord

from constants import get_api_key
from utils import auction_watch as watches
from utils.api import client, get_json, live_scan, TornError
from utils.auction_analysis import connection, integer
from utils.auction_queries import positive_id
from utils.market_source import BASE, continuation, equipment, fetch_page, seller_name, remember_seller

HINT = 'Use the auction listing number, not the item ID or number in circulation. Try seller or equipment name instead.'
CACHE = {}
CHOICES = {}
REQUESTS = deque()
TESTED = {}
LOCK = asyncio.Lock()


def parse(fields):
    q={k:str(fields[k]).strip().casefold() for k in ('seller','item','bonus','percentage','uid','auction')
       if fields.get(k) is not None and str(fields[k]).strip()}
    if not q or any(len(v)>80 for v in q.values()):
        raise ValueError('Enter a seller, equipment name, bonus, UID or auction number.')
    if 'percentage' in q:
        try:
            v=float(q['percentage'].removesuffix('%'))
            if 'bonus' not in q or not math.isfinite(v) or v<0:
                raise ValueError
            q['percentage']=v
        except ValueError:
            raise ValueError('Enter the bonus name and exact numeric value, for example Warlord 15%.') from None
    for k in ('auction','uid'):
        if k in q:
            try:
                q[k]=positive_id(q[k].removeprefix('#'))
            except ValueError:
                raise ValueError(HINT if k=='auction' else 'Use the individual equipment UID.') from None
    return q


def matches(x,q,now):
    if x['ends']<=now or ('uid' in q and x.get('uid')!=q['uid']):
        return False
    if q.get('auction',x['id'])!=x['id'] or q.get('item','') not in x['name'].casefold():
        return False
    if 'seller' in q and (x.get('seller') or '').casefold()!=q['seller']:
        return False
    return 'bonus' not in q or any(b['title'].casefold()==q['bonus'] and
        ('percentage' not in q or b.get('value')==q['percentage']) for b in x.get('bonuses',[]))


def describe(x):
    traits=', '.join(f"{b['title']} {b.get('value','')}" for b in x.get('bonuses',[]))
    bid=f"${x['price']:,}" if x['bids'] else 'none'
    return (f"{x['name']} #{x['id']} · {x.get('seller') or 'seller unavailable'} · UID {x.get('uid') or '—'} "
            f"· {traits} · cached bid {bid} · ends <t:{x['ends']}:R>")


async def retrieve(item,cursor):
    if item:
        return await fetch_page('auction',item,cursor)
    key=os.getenv('TORN_API_KEY_AUCTIONS') or get_api_key('items')
    if not key:
        raise TornError('Unavailable')
    params=dict(key=key,limit=100,cat='ongoing',sort='ASC')
    if cursor:
        params['from']=cursor
    return await get_json(BASE+'auctionhouse?'+urlencode(params))


async def remote(item,aid):
    async with LOCK:
        start=time.monotonic()
        key=item,aid
        if key in CACHE and start-CACHE[key][0]<90:
            return CACHE[key][1]
        rows=[]
        cursor=None
        flag=live_scan.set(True)
        try:
            for _ in range(1 if aid or item else 3):
                now=time.monotonic()
                while REQUESTS and now-REQUESTS[0]>=60:
                    REQUESTS.popleft()
                if len(REQUESTS)>=5 or sum(now-t<60 for t in client.calls)>=23:
                    break
                REQUESTS.append(now)
                if aid:
                    row=await watches.lookup(aid)
                    if row:
                        rows.append((row,None))
                    break
                data=await retrieve(item,cursor)
                stamp=integer(data.get('auctionhouse_timestamp'))
                entries=data['auctionhouse']
                if not stamp or not 0<=time.time()-stamp<=1800 or not isinstance(entries,list) or len(entries)>100:
                    break
                for entry in entries:
                    try:
                        ident=integer(entry['item']['id'])
                        if ident and (not item or ident==item):
                            row=equipment('auction',ident,entry,None)
                            remember_seller(entry,stamp)
                            rows.append((row,stamp))
                    except (KeyError,ValueError,AttributeError,TypeError):
                        continue
                link=data['_metadata']['links']['next']
                if not link:
                    break
                cursor=continuation(link,'auction',item,cursor,entries,None)
        except (KeyError,ValueError,AttributeError,TypeError,TornError,TimeoutError):
            pass
        finally:
            live_scan.reset(flag)
        if rows:
            if len(CACHE)>=20:
                CACHE.pop(next(iter(CACHE)))
            CACHE[key]=start,rows
        return rows


async def search(pool,owner,fields):
    q=parse(fields)
    now=int(time.time())
    async with connection(pool) as c:
        data=await c.fetch("""SELECT l.data,l.stamp FROM market_status l JOIN market_scan s USING(item_id,source)
            JOIN market_watch w USING(item_id) WHERE l.source='auction' AND w.enabled AND l.status='observed'
            AND s.error IS NULL AND s.stamp=l.stamp AND l.stamp BETWEEN $1 AND $2 LIMIT 1500""",now-1800,now,timeout=2)
        local=[(json.loads(r['data']),r['stamp']) for r in data]
        item=None
        if q.get('item') and not q.get('auction'):
            item=await c.fetchval("""SELECT item_id FROM (SELECT item_id,name FROM auction_facts
                WHERE sold ORDER BY ended DESC,id DESC LIMIT 25000) a WHERE lower(name)=$1 LIMIT 1""",
                q['item'],timeout=2)
    try:
        extra=await asyncio.wait_for(remote(item,q.get('auction')),5)
    except TimeoutError:
        extra=[]
    candidates={}
    for x,stamp in local+extra:
        if stamp and not 0<=now-stamp<=1800:
            continue
        x=dict(x,seller=seller_name(x['id'],stamp))
        old=candidates.get(x['id'])
        if not old or (stamp or now)>=(old[1] or now):
            candidates[x['id']]=(x,stamp)
    hits=sorted([(x,s) for x,s in candidates.values() if matches(x,q,now)],key=lambda pair:pair[0]['ends'])
    choices={secrets.token_urlsafe(16):(x,s) for x,s in hits[:20]}
    if len(CHOICES)>=100:
        CHOICES.pop(next(iter(CHOICES)))
    CHOICES[owner]=(time.monotonic()+120,choices)
    message=f"{len(hits)} matches · first 20 by end time · partial coverage. Cached bids may change."
    if not extra:
        message+=' No additional live results. Try an exact item name or retry in a minute.'
    if not hits and 'auction' in q:
        message+=' '+HINT
    return message,choices


async def register(c,owner,choice,maximum=None):
    until,options=CHOICES.get(owner,(0,{}))
    if time.monotonic()>=until or choice not in options:
        raise ValueError('Expired selection. Search again.')
    x,stamp=options[choice]
    now=int(time.time())
    if stamp and not 0<=now-stamp<=1800:
        raise ValueError('Publication expired. Search again.')
    clean={k:v for k,v in x.items() if k!='seller'}
    await watches.save(c,owner,x['id'],now,add=True,data=clean,stamp=stamp,maximum=maximum)
    return x['id']


async def test_dm(user):
    now=time.monotonic()
    if now-TESTED.get(user.id,-61)<60:
        return 'Wait one minute before testing again.'
    if len(TESTED)>=500:
        TESTED.pop(next(iter(TESTED)))
    TESTED[user.id]=now
    try:
        await asyncio.wait_for(user.send('Private auction reminder test. No auction, bid or watch changed.',
                              allowed_mentions=discord.AllowedMentions.none()),5)
    except (discord.HTTPException,TimeoutError):
        return 'Delivery unconfirmed. Allow direct messages from this server and retry in a minute.'
    return 'Test DM accepted by Discord. Check your private messages.'
