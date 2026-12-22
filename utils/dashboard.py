"""In-process sessions. Only a configured Railway HTTPS origin may serve the UI."""
import asyncio
import os
import re
import secrets
import time
from collections import deque

from aiohttp import web
from utils.auction_analysis import connection

COOKIE = '__Host-tmi'
HEADERS = {
    'Cache-Control':'private, no-store',
    'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    'Referrer-Policy':'no-referrer',
    'X-Content-Type-Options':'nosniff',
    'X-Frame-Options':'DENY',
    'Strict-Transport-Security':'max-age=31536000',
}


class Dashboard:
    def __init__(self,pool,domain):
        self.pool = pool
        self.domain = domain
        self.codes = {}
        self.sessions = {}
        self.attempts = deque()
        self.busy = asyncio.Lock()
        self.app = web.Application(client_max_size=8192)
        self.app.router.add_route('*','/',self.handle)

    def issue(self,owner,view='Overview'):
        now = time.monotonic()
        self.codes = {k:v for k,v in self.codes.items() if v[1]>now and v[0]!=owner}
        if len(self.codes)>=100:
            raise ValueError('Busy. Try again shortly.')
        code = secrets.token_urlsafe(24)
        self.codes[code] = owner,now+120,view
        return code

    async def handle(self,r):
        try:
            response = await asyncio.wait_for(self.dispatch(r),10)
        except (web.HTTPException,ValueError,UnicodeError):
            response = web.Response(status=400,text='Invalid request. Return and check the fields.')
        except Exception:
            response = web.Response(status=503,text='Unavailable. Check records before retrying.')
        response.headers.update(HEADERS)
        return response

    async def dispatch(self,r):
        from utils.dashboard_views import page
        if (r.host!=self.domain or r.headers.get('X-Forwarded-Proto')!='https' or
                r.query_string or r.method not in ('GET','POST')):
            return web.Response(status=403)
        now = time.monotonic()
        token = r.cookies.get(COOKIE,'')
        self.sessions = {k:v for k,v in self.sessions.items() if v[1]>now}
        session = self.sessions.get(token)
        fields = {}
        if r.method=='POST':
            if (r.headers.get('Origin')!='https://'+self.domain or
                    r.content_type!='application/x-www-form-urlencoded' or
                    not r.content_length or r.content_length>8192):
                return web.Response(status=403)
            fields = dict(await r.post())
            if len(fields)>32 or any(len(v)>300 or '\x00' in v for v in fields.values()):
                return web.Response(status=400)
            if 'code' in fields:
                while self.attempts and self.attempts[0]<=now-60:
                    self.attempts.popleft()
                if len(self.attempts)>=30:
                    return web.Response(status=429)
                self.attempts.append(now)
                grant = self.codes.pop(fields['code'].strip(),None)
                if not grant or grant[1]<=time.monotonic():
                    return web.Response(status=403,text='Request a fresh code from /dashboard.')
                owner = grant[0]
                for key,entry in list(self.sessions.items()):
                    if entry[0]==owner or key==token:
                        del self.sessions[key]
                if len(self.sessions)>=100:
                    return web.Response(status=429)
                key = secrets.token_urlsafe(32)
                self.sessions[key] = owner,now+1800,secrets.token_urlsafe(24),grant[2]
                out = web.Response(status=303,headers={'Location':'/'})
                out.set_cookie(COOKIE,key,max_age=1800,secure=True,httponly=True,samesite='Strict',path='/')
                return out
            if not session or not secrets.compare_digest(fields.pop('csrf','').encode(),session[2].encode()):
                return web.Response(status=403)
            if fields.get('view')=='logout':
                self.sessions.pop(token,None)
                return web.Response(status=303,headers={'Location':'/'})
        if not session:
            return web.Response(content_type='text/html',text="""<!doctype html><meta name=viewport content="width=device-width, initial-scale=1">
            <title>Torn Market Intelligence</title><h1>Private workspace</h1>
            <form method=post>Use /dashboard in Discord. Enter your two-minute code here only.
            <input name=code type=password autocomplete=off required><button>Sign in</button></form>""")
        if self.busy.locked():
            return web.Response(status=429,text='Another report is running. Try again shortly.')
        async with self.busy, connection(self.pool) as c:
            if self.sessions.get(token)!=session or session[1]<=time.monotonic():
                return web.Response(status=403)
            from utils.dashboard_actions import change
            from utils import trading_ledger as trades
            from utils.opportunity_store import profile
            owner,expires,csrf,landing = session
            if r.method=='GET':
                fields['view']=landing
            action=fields.get('action')
            message=''
            if action=='export':
                data=trades.export(await trades.positions(c,owner),int(time.time()))
                return web.Response(body=data,content_type='text/csv',
                                    headers={'Content-Disposition':'attachment; filename="ledger.csv"'})
            if action=='load':
                settings,_=await profile(c,owner)
                fields=dict(settings.get('history_filter',{}),view='History')
                message='Applied saved filters.' if len(fields)>1 else 'No filters saved yet.'
            elif action:
                if fields.get('view') not in ('Ledger','Watches','Preferences','History','Vanguard'):
                    return web.Response(status=400)
                csrf=secrets.token_urlsafe(24)
                self.sessions[token]=owner,expires,csrf,landing
                try:
                    async with c.transaction():
                        message=await change(c,owner,fields,int(time.time()))
                except ValueError as exc:
                    message='No change. '+str(exc)
                fields={'view':fields['view']}
            body = await page(c,owner,csrf,fields,message)
            return web.Response(text=body,content_type='text/html')


async def start(pool):
    domain = os.getenv('RAILWAY_PUBLIC_DOMAIN','')
    if not domain or domain!=os.getenv('DASHBOARD_HOST'):
        return None
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,61}\.up\.railway\.app',domain) or not os.getenv('PORT'):
        return None
    dashboard = Dashboard(pool,domain)
    runner = dashboard.runner = web.AppRunner(dashboard.app,access_log=None)
    try:
        await runner.setup()
        await web.TCPSite(runner,'0.0.0.0',int(os.environ['PORT'])).start()
        return dashboard
    except Exception:
        await runner.cleanup()
        print('Dashboard unavailable')
        return None
