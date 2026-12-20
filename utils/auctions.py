"""Historical collector with inclusive, backwards timestamp pagination."""
import asyncio, json, os, hashlib
from urllib.parse import urlsplit, parse_qsl, urlencode
from constants import get_api_key
from utils.api import get_json, TornError
BASE = 'https://api.torn.com/v2/market/auctionhouse'
PAGE_SIZE = 100

def cursor_for(to=None):
    params = {'cat':'complete','limit':PAGE_SIZE,'sort':'DESC'}
    if to is not None: params['to'] = to
    return BASE + '?' + urlencode(params)

def clean_cursor(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.netloc != 'api.torn.com' or p.path != '/v2/market/auctionhouse':
        raise TornError('Unexpected auction pagination endpoint')
    pairs = parse_qsl(p.query, keep_blank_values=True)
    params = dict(pairs)
    if len(params) != len(pairs):
        raise TornError('Duplicate pagination parameter')
    if params.get('cat','complete') != 'complete' or params.get('sort','desc').lower() != 'desc' or set(params)-{'cat','limit','sort','to','key'}:
        raise TornError('Unexpected historical cursor parameters')
    try:
        to = int(params['to']) if 'to' in params else None
        if to is not None and to <= 0: raise ValueError()
    except ValueError: raise TornError('Invalid auction timestamp cursor') from None
    return cursor_for(to)

def parse_page(data):
    rows = data.get('auctionhouse')
    if not isinstance(rows,list): raise TornError('Unexpected auction list schema')
    result = []
    timestamps = []
    ids = set()
    for row in rows:
        if not isinstance(row,dict) or type(row.get('id')) is not int or row['id'] <= 0 or type(row.get('timestamp')) is not int or row['timestamp'] <= 0:
            raise TornError('Invalid auction identifier or timestamp')
        if row['id'] in ids: raise TornError('Duplicate ID within auction page')
        ids.add(row['id']); timestamps.append(row['timestamp'])
        result.append((row['id'],json.dumps(row,sort_keys=True)))
    if timestamps != sorted(timestamps,reverse=True): raise TornError('Auction page not descending')
    metadata = data.get('_metadata')
    links = metadata.get('links') if isinstance(metadata, dict) else None
    if not isinstance(links,dict) or 'prev' not in links: raise TornError('Missing backwards pagination metadata')
    prev = links['prev']
    if prev is not None and (not isinstance(prev, str) or not prev.strip()):
        raise TornError('Invalid backwards pagination metadata')
    nxt = clean_cursor(prev) if prev else None
    if nxt and (not timestamps or nxt != cursor_for(min(timestamps))): raise TornError('Unexpected backwards pagination boundary')
    if len(rows) > PAGE_SIZE or (len(rows) == PAGE_SIZE and not nxt): raise TornError('Ambiguous auction page size or termination')
    return result,nxt

def validate_progress(request_cursor,rows,nxt):
    params = dict(parse_qsl(urlsplit(request_cursor).query))
    if 'to' in params and any(json.loads(raw)['timestamp'] > int(params['to']) for _,raw in rows):
        raise TornError('Auction response exceeds requested boundary')
    if nxt == request_cursor:
        raise TornError('Auction timestamp boundary stalled; manual investigation required')

async def collect(pool):
    while True:
        try:
            async with pool.acquire() as conn:
                state = await conn.fetchrow('SELECT cursor, complete FROM auction_backfill WHERE id=1')
            if state['complete']: return
            cursor = state['cursor']
            request_cursor = clean_cursor(cursor)
            key = os.getenv('TORN_API_KEY_AUCTIONS') or get_api_key('items')
            data = await get_json(request_cursor + '&' + urlencode({'key':key or ''}))
            rows,nxt = parse_page(data)
            validate_progress(request_cursor,rows,nxt)
            async with pool.acquire() as conn, conn.transaction():
                current = await conn.fetchrow('SELECT cursor, complete FROM auction_backfill WHERE id=1 FOR UPDATE')
                if current['complete'] or current['cursor'] != cursor: continue
                fingerprint = hashlib.sha256(request_cursor.encode()).hexdigest()
                inserted = await conn.fetchval('INSERT INTO auction_pages(cursor_hash, row_count) VALUES($1,$2) ON CONFLICT DO NOTHING RETURNING cursor_hash',fingerprint,len(rows))
                if not inserted: raise TornError('Auction pagination cycle')
                await conn.executemany('INSERT INTO auction_raw(id,payload) VALUES($1,$2::jsonb) ON CONFLICT(id) DO NOTHING',rows)
                await conn.execute('UPDATE auction_backfill SET cursor=$1, complete=$2, pages=pages+1, updated_at=now(), last_error=NULL WHERE id=1',nxt or request_cursor,nxt is None)
            print(f'Auction backfill: page stored ({len(rows)} returned rows)')
            if nxt is None: return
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
