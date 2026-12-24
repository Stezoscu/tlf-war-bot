"""Read-only server integration. No browser sessions, provider calls or writes."""
import asyncio
from collections import deque
import hashlib
import json
import math
import os
import re
import secrets
import time

from aiohttp import web

from utils.auction_analysis import connection
from utils.coach_reports import report

PATH = '/integration/v1/'
PRIVATE = {'strategy','equipment','targets','upgrades','resale','watches','capital','portfolio','vanguard'}
PAGED = {'strategy','observations','equipment','targets','upgrades','resale','watches','portfolio'}
PUBLIC = {'valuation','comparables','observations','prices','conversion','health'}


def unique(pairs):
    result = dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError
    return result


def bindings():
    # Only digests belong on this side. Invalid configuration closes the entire API.
    if os.getenv('COACH_API_ENABLED')!='1':
        return {}
    try:
        data = json.loads(os.getenv('COACH_BINDINGS','{}'),object_pairs_hook=unique)
        if not isinstance(data,dict) or len(data)>32:
            return {}
        result = {}
        for key, value in data.items():
            if not re.fullmatch('[a-f0-9]{64}',key):
                return {}
            if value=='market':
                result[key] = None
            elif (isinstance(value,str) and re.fullmatch('[1-9][0-9]{0,18}',value)
                  and int(value)<2**63 and os.getenv('COACH_PRIVATE_ENABLED')=='1'):
                result[key] = int(value)
            else:
                return {}
        return result
    except (ValueError,RecursionError):
        return {}


def require(ok):
    if not ok:
        raise ValueError


def validate(op, fields):
    require(isinstance(fields,dict))
    allowed = {'page'} if op in PAGED else set()
    if op in ('valuation','comparables'):
        if 'uid' in fields:
            allowed.add('uid')
        else:
            allowed.update('item_id rarity bonus value second second_value damage accuracy armour quality'.split())
            require({'item_id','rarity','bonus','value'} <= fields.keys())
            require(fields['rarity'] in ('yellow','orange','red'))
    if op in ('prices','observations'):
        allowed.add('item_id')
        require('item_id' in fields)
    if op=='conversion':
        allowed.update(('amount','dollars_per_pack','gbp_per_25'))
        require('amount' in fields)
    require(fields.keys()<=allowed)
    for k,v in fields.items():
        if k in ('uid','item_id','amount','dollars_per_pack','page'):
            require(type(v) is int and (0 if k=='amount' else 1)<=v<2**63)
            require(k!='page' or v<=75)
        elif k in ('bonus','second','rarity'):
            require(isinstance(v,str) and 1<=len(v)<=80 and v.isprintable())
        elif k=='gbp_per_25':
            require(isinstance(v,str) and re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,4})?',v))
        else:
            require(type(v) in (float,int) and 0<=v<=1000000 and math.isfinite(v))


class Integration:
    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.grants = bindings()
        self.calls = {k:deque() for k in self.grants}
        self.global_calls = deque()
        self.busy = asyncio.Lock()

    async def handle(self,r):
        try:
            return await asyncio.wait_for(self.dispatch(r),5)
        except (ValueError,RecursionError,web.HTTPException):
            return self.reply(400,'invalid_request')
        except Exception:
            return self.reply(503,'unavailable')

    @staticmethod
    def reply(status,data):
        headers = {'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff',
                   'Strict-Transport-Security':'max-age=31536000'}
        if status==429:
            headers['Retry-After']='60'
        if status==401:
            headers['WWW-Authenticate']='Bearer'
        return web.json_response(data if status==200 else {'error':data},status=status,headers=headers)

    async def dispatch(self,r):
        op = r.match_info['op']
        if not self.grants or op not in PRIVATE | PUBLIC or not self.dashboard.ready:
            return self.reply(404,'unavailable')
        h = r.headers
        if (r.method!='POST' or r.raw_path!=PATH+op or h.getall('Host',[])!=[self.dashboard.domain]
                or h.getall('X-Forwarded-Proto',[])!=['https']
                or any(k in h for k in ('Cookie','Origin','Transfer-Encoding','Content-Encoding','Sec-Fetch-Site'))):
            return self.reply(403,'forbidden')
        auth = h.getall('Authorization',[])
        if len(auth)!=1 or not re.fullmatch('Bearer [a-f0-9]{64}',auth[0]):
            return self.reply(401,'unauthorized')
        digest = hashlib.sha256(auth[0][7:].encode('ascii')).hexdigest()
        key = next((k for k in self.grants if secrets.compare_digest(k,digest)),None)
        if key is None:
            return self.reply(401,'unauthorized')
        owner = self.grants[key]
        if op in PRIVATE and owner is None:
            return self.reply(403,'forbidden')
        now = time.monotonic()
        for q,limit in ((self.calls[key],12),(self.global_calls,30)):
            while q and q[0]<=now-60:
                q.popleft()
            if len(q)>=limit:
                return self.reply(429,'rate_limited')
        self.calls[key].append(now)
        self.global_calls.append(now)
        require(r.content_type=='application/json' and 0<(r.content_length or 0)<=2048)
        fields = json.loads((await r.read()).decode('utf8'),object_pairs_hook=unique)
        validate(op,fields)
        if self.busy.locked():
            return self.reply(429,'busy')
        async with self.busy, connection(self.dashboard.pool) as c:
            async with c.transaction(readonly=True,isolation='repeatable_read'):
                await c.execute("SET LOCAL statement_timeout='2s'")
                stamp = int(time.time())
                data = await report(c,owner,op,fields,stamp)
        return self.reply(200,dict(version=1,as_of=stamp,data=data))
