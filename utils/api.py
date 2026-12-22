"""Shared asynchronous Torn transport. Conservative process-wide budget."""
import asyncio
import time
from collections import Counter, deque
from contextvars import ContextVar
from urllib.parse import urlsplit, parse_qsl
import aiohttp

live_scan = ContextVar('live_scan', default=False)


def workload(path):
    # Only fixed labels leave the transport. Never retain paths, queries or credentials.
    if path.endswith('/auctionhouselisting'):
        return 'personal'
    if path.endswith('/auctionhouse'):
        return 'active' if live_scan.get() else 'completed'
    if path.endswith('/itemmarket'):
        return 'market' if live_scan.get() else 'legacy_items'
    return 'legacy'

class TornError(RuntimeError):
    pass

class TornResponseError(TornError):
    """A response arrived, but its status or body was unusable."""


class TornClient:
    def __init__(self, limit=30):
        self.limit = limit
        self.calls = deque()
        self.lock = asyncio.Lock()
        self.session = None
        self.last_success = None
        self.rejected_keys = set()
        self.started = time.monotonic()
        self.attempts = Counter()
        self.peak = 0
        self.hits = self.lagged = self.repeats = 0
        self.waits = 0

    def usage(self):
        now = time.monotonic()
        used = sum(now-t<60 for t in self.calls)
        totals = ' '.join(f'{k}={self.attempts[k]}' for k in
                          ('completed','active','market','personal','legacy_items','legacy'))
        return (f'API roll={used}/{self.limit} free={self.limit-used} peak={self.peak} '
                f'elapsed_s={int(now-self.started)} attempts={self.attempts.total()} '
                f'{totals} shared_hits={self.hits} waits={self.waits} lagged={self.lagged} repeats={self.repeats}')

    async def reserve(self):
        while True:
            async with self.lock:
                now = time.monotonic()
                while self.calls and now - self.calls[0] >= 60:
                    self.calls.popleft()
                if len(self.calls) < self.limit:
                    self.calls.append(now)
                    self.peak = max(self.peak,len(self.calls))
                    return
                delay = 60 - (now - self.calls[0])
                self.waits += 1
            await asyncio.sleep(max(delay, .01))

    async def get(self, url):
        parts = urlsplit(url)
        if parts.scheme != 'https' or parts.netloc != 'api.torn.com':
            raise TornError('Invalid Torn endpoint')
        params = dict(parse_qsl(parts.query))
        if not params.get('key') or params['key'] == 'None':
            raise TornError('Missing Torn API credential')
        if params['key'] in self.rejected_keys:
            raise TornError('Torn credential suspended until restart')
        await self.reserve()
        if params['key'] in self.rejected_keys:
            raise TornError('Torn credential suspended until restart')
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15, connect=5))
        try:
            self.attempts[workload(parts.path)] += 1
            async with self.session.get('https://api.torn.com'+parts.path, params=params, allow_redirects=False) as response:
                if response.status != 200:
                    raise TornResponseError(f'Torn HTTP status {response.status}')
                try:
                    data = await response.json(content_type=None)
                except (ValueError, aiohttp.ClientPayloadError):
                    raise TornResponseError('Invalid Torn response body') from None
                if not isinstance(data, dict):
                    raise TornResponseError('Unexpected Torn response')
                if 'error' in data:
                    error = data['error']
                    code = error.get('code') if isinstance(error, dict) else None
                    if code == 2:
                        self.rejected_keys.add(params['key'])
                    raise TornResponseError(f'Torn API error code {code}' if type(code) is int else 'Torn API error (unknown code)')
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise TornError('Torn request failed or timed out') from None
        self.last_success = time.time()
        return data

    async def close(self):
        if self.session is not None:
            await self.session.close()

client = TornClient()
get_json = client.get
