"""In-process sessions. Only a configured Railway HTTPS origin may serve the UI."""
import asyncio
import os
import re
import secrets
import time
from collections import deque

from aiohttp import web
from utils.auction_analysis import connection
from utils.dashboard_views import SCRIPT_HASH

COOKIE = '__Host-tmi'
HEADERS = {
    'Cache-Control':'private, no-store',
    'Content-Security-Policy':f"default-src 'none'; script-src 'sha256-{SCRIPT_HASH}'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    'Referrer-Policy':'no-referrer',
    'X-Content-Type-Options':'nosniff',
    'X-Frame-Options':'DENY',
    'Strict-Transport-Security':'max-age=31536000',
}


def login_page():
    return web.Response(content_type='text/html',text="""<!doctype html><meta name=viewport content="width=device-width, initial-scale=1">
            <title>Torn Market Intelligence</title><h1>Private workspace</h1>
            <form method=post action="/">Use /dashboard in Discord. Enter your two-minute code here only.
            <input name=code type=password autocomplete=off required><label>Session minutes
            <select name=minutes><option>30</option><option>20</option><option>10</option></select></label><button>Sign in</button></form>""")


class Dashboard:
    def __init__(self,pool,domain):
        self.ready = False
        self.check = None
        self.pool = pool
        self.domain = domain
        self.codes = {}
        self.sessions = {}
        self.attempts = deque()
        self.busy = asyncio.Lock()
        self.app = web.Application(client_max_size=8192)
        self.app.router.add_route('*','/',self.handle)
        self.app.router.add_get('/login',self.handle)
        from utils.coach_api import Integration, PATH
        self.integration = Integration(self)
        self.app.router.add_route('*',PATH+'{op}',self.integration.handle)
        from utils.overlay import Overlay
        self.overlay = Overlay(self)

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
        # Native form POSTs need a non-null Origin. Only clean HTML pages can
        # refer to this same origin. Nothing is sent to another origin.
        if response.status==200 and response.content_type=='text/html':
            response.headers['Referrer-Policy']='same-origin'
        if response.status==403 and not response.body:
            response.text='Market dashboard request rejected. Open the clean HTTPS /login link from Discord in a new tab.'
        return response

    async def dispatch(self,r):
        from utils.dashboard_views import page
        if (r.headers.getall('Host',[])!=[self.domain] or
                r.headers.getall('X-Forwarded-Proto',[])!=['https'] or
                'Content-Encoding' in r.headers or 'Transfer-Encoding' in r.headers or
                (r.method in ('GET','HEAD') and r.content_length) or
                r.query_string or r.method not in ('GET','HEAD','POST')):
            return web.Response(status=403)
        now = time.monotonic()
        # No session lookup, code redemption, DB read or service grant here.
        if r.path=='/login' or r.method=='HEAD':
            if r.method not in ('GET','HEAD'):
                return web.Response(status=403)
            if not self.ready:
                return web.Response(status=503,text='Sign-in temporarily unavailable.')
            return login_page()
        token = r.cookies.get(COOKIE,'')
        self.sessions = {k:v for k,v in self.sessions.items() if v[1]>now}
        session = self.sessions.get(token)
        fields = {}
        if r.method=='POST':
            if (r.headers.getall('Origin',[])!=['https://'+self.domain] or
                    r.content_type!='application/x-www-form-urlencoded' or
                    not r.content_length or r.content_length>8192):
                return web.Response(status=403)
            data = await r.post()
            fields = dict(data)
            if len(fields)!=len(data):
                return web.Response(status=400)
            if len(fields)>32 or any(len(v)>300 or '\x00' in v for v in fields.values()):
                return web.Response(status=400)
            if 'code' in fields:
                minutes=fields.get('minutes','30')
                if minutes not in ('10','20','30'):
                    return web.Response(status=400)
                ttl=int(minutes)*60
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
                self.sessions[key] = owner,now+ttl,secrets.token_urlsafe(24),grant[2]
                out = web.Response(status=303,headers={'Location':'/'})
                out.set_cookie(COOKIE,key,max_age=ttl,secure=True,httponly=True,samesite='Strict',path='/')
                return out
            if not session or not secrets.compare_digest(fields.pop('csrf','').encode(),session[2].encode()):
                return web.Response(status=403)
            if self.sessions.get(token)!=session or session[1]<=time.monotonic():
                return web.Response(status=403)
            if fields.get('view')=='logout':
                self.sessions.pop(token,None)
                out=web.Response(status=303,headers={'Location':'/'})
                out.set_cookie(COOKIE,'',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
                return out
        if session and session[0]<0:
            return web.Response(text=f'check {session[0]}')
        if not self.ready:
            return web.Response(status=503,text='Sign-in temporarily unavailable.')
        if not session:
            return login_page()
        if self.busy.locked():
            return web.Response(status=429,text='Another report is running. Try again shortly.')
        if fields.get('intent')=='wider' and fields.get('view')=='Find' and 'action' not in fields:
            from utils import discovery
            fields['extra']=await discovery.extend(self.pool,discovery.parse(fields))
        if fields.get('action')=='find' and fields.get('view')=='Watches':
            from utils.auction_search import search
            try:
                fields={'view':'Watches','results':await search(self.pool,session[0],fields)}
            except ValueError as exc:
                fields={'view':'Watches','results':(str(exc),{})}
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
                if fields.get('view') not in ('Ledger','Watches','Preferences','History','Vanguard','Setup','Armour'):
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
    import logging
    logger=logging.Logger('dashboard')
    logger.disabled=True
    runner = dashboard.runner = web.AppRunner(dashboard.app,access_log=None,logger=logger,
            auto_decompress=False,keepalive_timeout=10,max_line_size=4096,max_field_size=4096)
    try:
        await runner.setup()
        await web.TCPSite(runner,'0.0.0.0',int(os.environ['PORT'])).start()
        dashboard.check=asyncio.create_task(verify_edge(dashboard))
        return dashboard
    except Exception:
        await runner.cleanup()
        print('Dashboard unavailable')
        return None


async def verify_edge(service):
    """Exercise the actual TLS route before allowing guild sign-in on each boot."""
    import aiohttp
    origin = 'https://'+service.domain
    url = origin+'/'
    for pause in (2, 6, 15, 30, 60, 120):
        await asyncio.sleep(pause)
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as client:
                async def request(status,fields=None,site=origin):
                    async with client.request('GET' if fields is None else 'POST',url,
                            data=fields,headers={'Origin':site},allow_redirects=False) as response:
                        if response.status!=status or 'no-store' not in response.headers.get('Cache-Control',''):
                            raise ValueError('routing')
                        return response.cookies,await response.text()

                await request(403,dict(action='export'))
                for identity in (-1,-2):
                    code = service.issue(identity)
                    cookies,_ = await request(303,dict(code=code))
                    cookie = cookies[COOKIE]
                    key = cookie.value
                    if not (cookie['secure'] and cookie['httponly'] and cookie['samesite']=='Strict'
                            and cookie['path']=='/' and not cookie['domain']):
                        raise ValueError('cookie')
                    await request(403,dict(code=code))
                    csrf = service.sessions[key][2]
                    await request(403,dict(view='Ledger'))
                    await request(403,dict(view='Ledger',csrf=csrf),'https://invalid.example')
                    _,body = await request(200,dict(view='Ledger',owner='123',csrf=csrf))
                    if body!=f'check {identity}':
                        raise ValueError('isolation')
                    if identity==-1:
                        await request(303,dict(view='logout',csrf=csrf))
                    else:
                        service.sessions[key]=(identity,0,csrf,'Overview')
                    await request(403,dict(view='Ledger',csrf=csrf))
            service.ready=True
            print('Dashboard HTTPS verified')
            return
        except Exception as exc:
            print('Dashboard still closed',type(exc).__name__)
        finally:
            for table in (service.sessions,service.codes):
                for k,row in list(table.items()):
                    if row[0]<0:
                        table.pop(k,None)
