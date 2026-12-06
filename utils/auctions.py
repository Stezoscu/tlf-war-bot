"""Opt-in historical raw-page collector. No inferred sale prices or automated bids."""
import asyncio, json, os, hashlib
from urllib.parse import urlsplit, parse_qsl, urlencode
from constants import get_api_key
from utils.api import get_json, TornError
BASE = 'https://api.torn.com/v2/market/auctionhouse'

def clean_cursor(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.netloc != 'api.torn.com' or p.path.rstrip('/') != '/v2/market/auctionhouse':
        raise TornError('Unexpected auction pagination endpoint')
    return BASE + '?' + urlencode([(k,v) for k,v in parse_qsl(p.query) if k.lower() != 'key'])

def parse_page(data):
    rows = data.get('auctionhouse')
    if not isinstance(rows, list): raise TornError('Unexpected auction list schema')
    result = []
    for row in rows:
        if not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] <= 0:
            raise TornError('Unexpected auction identifier')
        result.append((row['id'], json.dumps(row, sort_keys=True)))
    links = data.get('_metadata', {}).get('links')
    if not isinstance(links, dict) or 'next' not in links: raise TornError('Missing auction pagination metadata')
    nxt = links['next']
    return result, clean_cursor(nxt) if nxt else None

async def collect(pool):
    while True:
        try:
            async with pool.acquire() as conn:
                state = await conn.fetchrow('SELECT cursor, complete FROM auction_backfill WHERE id=1')
            if state['complete']: return
            cursor = state['cursor']
            if cursor == BASE + '?':
                initial = os.getenv('AUCTION_HISTORY_QUERY', '')
                if not initial:
                    raise TornError('Historical filter not configured')
                request_cursor = clean_cursor(BASE + '?' + initial)
            else:
                request_cursor = cursor
            key = os.getenv('TORN_API_KEY_AUCTIONS') or get_api_key('items')
            url = clean_cursor(request_cursor) + '&' + urlencode({'key': key or ''})
            data = await get_json(url)
            rows, nxt = parse_page(data)
            if nxt == clean_cursor(request_cursor): raise TornError('Repeated auction cursor')
            async with pool.acquire() as conn, conn.transaction():
                current = await conn.fetchrow('SELECT cursor, complete FROM auction_backfill WHERE id=1 FOR UPDATE')
                if current['complete'] or current['cursor'] != cursor: continue
                fingerprint = hashlib.sha256(cursor.encode()).hexdigest()
                inserted = await conn.fetchval('INSERT INTO auction_pages(cursor_hash, row_count) VALUES($1,$2) ON CONFLICT DO NOTHING RETURNING cursor_hash',fingerprint,len(rows))
                if not inserted: raise TornError('Auction pagination cycle')
                await conn.executemany('INSERT INTO auction_raw(id,payload) VALUES($1,$2::jsonb) ON CONFLICT(id) DO NOTHING',rows)
                await conn.execute('UPDATE auction_backfill SET cursor=$1, complete=$2, pages=pages+1, updated_at=now(), last_error=NULL WHERE id=1',nxt or cursor,nxt is None)
            print(f'Auction backfill: page stored ({len(rows)} rows)')
            await asyncio.sleep(30)
        except asyncio.CancelledError: raise
        except Exception as exc:
            msg = str(exc) if isinstance(exc,TornError) else type(exc).__name__
            print('Auction backfill paused: '+msg)
            try:
                async with pool.acquire() as conn:
                    await conn.execute('UPDATE auction_backfill SET last_error=$1 WHERE id=1',msg)
            except Exception: pass
            await asyncio.sleep(300)
