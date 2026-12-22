"""Private auction reminders. All times are UTC epoch seconds."""
import asyncio
import json
import os
import re
import time
import uuid
from urllib.parse import urlencode

from constants import get_api_key
from utils.api import TornError, get_json
from utils.auction_analysis import connection, integer
from utils.auction_queries import positive_id
from utils.market_source import BASE, equipment

LOCK = 810106
LIMIT = 30
PURPOSES = ('personal', 'resale', 'both', 'unspecified')
PREFS = ('maximum', 'purpose', 'bid', 'committed', 'notes', 'fifteen', 'five', 'ceiling')


async def migrate(conn):
    async with conn.transaction():
        await conn.execute("SET LOCAL lock_timeout='500ms'")
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK)
        versions = await conn.fetch('SELECT version FROM market_schema_version')
        if not any(r['version'] == 5 for r in versions):
            raise RuntimeError('Waiting for market schema')
        if any(r['version'] == 6 for r in versions):
            return
        await conn.execute("""
            CREATE TABLE personal_auction (
                owner_id bigint NOT NULL, auction bigint NOT NULL,
                ends bigint NOT NULL, data jsonb NOT NULL, stamp bigint,
                fetched bigint, missing boolean NOT NULL DEFAULT false,
                maximum bigint, purpose text NOT NULL DEFAULT 'unspecified',
                bid boolean NOT NULL DEFAULT false, committed bigint, notes text,
                fifteen boolean NOT NULL DEFAULT true, five boolean NOT NULL DEFAULT false,
                ceiling boolean NOT NULL DEFAULT false,
                sent15 boolean NOT NULL DEFAULT false, sent5 boolean NOT NULL DEFAULT false,
                warned boolean NOT NULL DEFAULT false, pending uuid, failed boolean DEFAULT false,
                delivered bigint, due bigint, refresh bigint,
                PRIMARY KEY(owner_id,auction)
            );
            CREATE INDEX personal_due ON personal_auction(due) WHERE due IS NOT NULL;
            CREATE INDEX personal_refresh ON personal_auction(refresh) WHERE refresh IS NOT NULL;
            CREATE INDEX personal_identity ON personal_auction(auction);
            INSERT INTO market_schema_version(version) VALUES(6);
        """)


def identifier(text):
    # Accept a public, credential-free API resource reference. Never fetch submitted URLs.
    prefix = re.escape(BASE)
    match = re.fullmatch(prefix + r'([0-9]+)/auctionhouselisting', text)
    return positive_id(match[1] if match else text)


async def lookup(aid):
    if not integer(aid):
        raise ValueError('Invalid auction ID.')
    key = os.getenv('TORN_API_KEY_AUCTIONS') or get_api_key('items')
    if not key:
        return None
    try:
        url = f'{BASE}{aid}/auctionhouselisting?' + urlencode({'key': key})
        payload = await asyncio.wait_for(get_json(url), 12)
        raw = payload['auctionhouselisting']
        if integer(raw['id']) != aid or not integer(raw['item']['id']):
            return None
        return equipment('auction', raw['item']['id'], raw, None)
    except (TornError, TimeoutError, KeyError, TypeError, ValueError, AttributeError):
        return None


async def shared(conn, aid):
    # Probe the existing composite primary key once per watched equipment type.
    row = await conn.fetchrow("""
        SELECT l.data,l.stamp FROM market_watch w JOIN market_listing l USING(item_id)
        WHERE w.enabled AND l.source='auction' AND l.identity=$1 AND l.observed
          AND NOT l.withdrawn ORDER BY l.stamp DESC LIMIT 1
    """, aid, timeout=2)
    if row:
        return json.loads(row['data']), row['stamp']
    return None, None


def unpack(row):
    r = dict(row)
    r['data'] = json.loads(r['data'])
    return r


def options(old, changes):
    prefs = dict(maximum=None, purpose='unspecified', bid=False, committed=None, notes=None,
                 fifteen=True, five=False, ceiling=False)
    if old:
        prefs.update({k:old[k] for k in PREFS})
    for k, v in changes.items():
        if k not in PREFS:
            raise ValueError('Unknown preference.')
        if v is not None:
            prefs[k] = v
    for k in ('maximum', 'committed'):
        if prefs[k] is not None and (integer(prefs[k]) is None or prefs[k] > 10**15):
            raise ValueError('Use whole Torn dollars from 0 to 1 quadrillion.')
        prefs[k] = prefs[k] or None
    if prefs['purpose'] not in PURPOSES or len(prefs['notes'] or '') > 300:
        raise ValueError('Invalid purpose or notes longer than 300 characters.')
    if prefs['notes'] == '-':
        prefs['notes'] = None
    if changes.get('bid') is False and not changes.get('committed'):
        prefs['committed'] = None
    if prefs['committed'] and not prefs['bid']:
        raise ValueError('Set bid to true to record a self-reported commitment.')
    if prefs['ceiling'] and not prefs['maximum']:
        raise ValueError('Price notifications require a maximum.')
    return prefs


async def completed(conn, aid):
    return await conn.fetchval('SELECT EXISTS(SELECT 1 FROM auction_raw WHERE id=$1)', aid)


async def save(conn, owner, aid, now, *, add=False, data=None, stamp=None, **changes):
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock($1)', owner)
        old = await conn.fetchrow("""
            SELECT * FROM personal_auction WHERE owner_id=$1 AND auction=$2 FOR UPDATE
        """, owner, aid)
        if bool(old) == add:
            raise ValueError('Already watching. Use update.' if add else 'Watch not found.')
        if add and await conn.fetchval('SELECT EXISTS(SELECT 1 FROM market_schema_version WHERE version=7)'):
            prefs=await conn.fetchval('SELECT settings FROM equipment_profile WHERE owner_id=$1',owner)
            for k,v in json.loads(prefs or '{}').get('reminders',{}).items():
                if k in ('five','fifteen') and changes.get(k) is None:
                    changes[k]=v
        values = list(options(old, changes).values())
        if add:
            if not data or data['id'] != aid or data['ends'] <= now or await completed(conn, aid):
                raise ValueError('No active auction found. Check the ID or retry after cache refresh.')
            if await conn.fetchval('SELECT count(*) FROM personal_auction WHERE owner_id=$1', owner) >= LIMIT:
                raise ValueError('Remove a watch first (30 saved auctions maximum).')
            await conn.execute("""
                INSERT INTO personal_auction(owner_id,auction,maximum,purpose,bid,committed,
                    notes,fifteen,five,ceiling,data,ends,stamp,fetched,due,refresh)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$14,$15)
            """, owner, aid, *values, json.dumps(data), data['ends'], stamp, now, now+900)
        else:
            await conn.execute("""
                UPDATE personal_auction SET maximum=$3,purpose=$4,bid=$5,committed=$6,
                    notes=$7,fifteen=$8,five=$9,ceiling=$10,due=$11,
                    warned=CASE WHEN maximum IS DISTINCT FROM $3 THEN false ELSE warned END
                WHERE owner_id=$1 AND auction=$2
            """, owner, aid, *values, now)
        if values[2] and await conn.fetchval('SELECT EXISTS(SELECT 1 FROM market_schema_version WHERE version=9)'):
            await conn.execute("""
                INSERT INTO equipment_profile(owner_id,settings) VALUES($1,'{}')
                ON CONFLICT DO NOTHING
            """,owner)


async def remove(conn, owner, aid):
    if not await conn.fetchval("""
        DELETE FROM personal_auction WHERE owner_id=$1 AND auction=$2 RETURNING true
    """, owner, aid):
        raise ValueError('Watch not found.')


async def watches(conn, owner):
    rows = await conn.fetch("""
        SELECT w.*, EXISTS(SELECT 1 FROM auction_raw WHERE id=w.auction) AS complete
        FROM personal_auction w WHERE owner_id=$1 ORDER BY ends,auction LIMIT 30
    """, owner)
    return [unpack(r) for r in rows]


def events(w, now):
    remaining = w['ends'] - now
    if remaining <= 0:
        return []
    reasons = []
    if w['fifteen'] and not w['sent15'] and remaining <= 900:
        reasons.append('15 min')
    if w['five'] and not w['sent5'] and remaining <= 300:
        reasons.append('5 min')
    if (w['ceiling'] and not w['warned'] and w['maximum'] and not w['missing']
            and (w['data'].get('price') or 0) > w['maximum']):
        reasons.append('observed bid above maximum')
    return reasons


async def observe(conn, w, data, stamp, now):
    # The single-listing endpoint need not supply a publication clock.
    old = w['data']
    if (not data or data['id'] != w['auction'] or (old.get('item_id') and data['item_id'] != old['item_id'])
            or (old.get('uid') and data.get('uid') != old['uid'])
            or (data.get('bids') or 0) < (old.get('bids') or 0)
            or (data.get('price') or 0) < (old.get('price') or 0)
            or (stamp and (stamp > now or stamp <= (w['stamp'] or 0)))
            or (old.get('item_id') and data['ends'] < w['ends'])):
        return False
    await conn.execute("""
        UPDATE personal_auction SET data=$3,stamp=$4,fetched=$5,missing=false,
            ends=$6, due=$5, sent15=sent15 AND NOT ($6>ends AND $6-$5>900),
            sent5=sent5 AND NOT ($6>ends AND $6-$5>300)
        WHERE owner_id=$1 AND auction=$2
    """, w['owner_id'], w['auction'], json.dumps(data), stamp, now, data['ends'])
    return True


async def claim(conn, now):
    """Reserve before DM. Unfinished reservations are visible, never blindly replayed."""
    async with conn.transaction():
        rows = await conn.fetch("""
            SELECT * FROM personal_auction WHERE due <= $1
            ORDER BY due,ends LIMIT 20 FOR UPDATE SKIP LOCKED
        """, now)
        messages = []
        for row in rows:
            w = unpack(row)
            owner, aid = w['owner_id'], w['auction']
            if await completed(conn, aid) or w['ends'] <= now-3600:
                await conn.execute("""
                    UPDATE personal_auction SET due=NULL,refresh=NULL
                    WHERE owner_id=$1 AND auction=$2
                """, owner, aid)
                continue
            data, stamp = await shared(conn, aid)
            if stamp and stamp > (w['stamp'] or w['fetched']):
                if await observe(conn, w, data, stamp, now):
                    w = unpack(await conn.fetchrow("""
                        SELECT * FROM personal_auction WHERE owner_id=$1 AND auction=$2
                    """, owner, aid))
            reasons = events(w, now)
            due = min([now+45]+[w['ends']-d for d in (900,300,0) if w['ends']-d > now])
            token = uuid.uuid4() if reasons else None
            await conn.execute("""
                UPDATE personal_auction SET due=$3,sent15=sent15 OR $4,sent5=sent5 OR $5,
                    warned=warned OR $6,pending=coalesce($7,pending),
                    failed=failed OR (pending IS NOT NULL AND $7 IS NOT NULL)
                WHERE owner_id=$1 AND auction=$2
            """, owner, aid, due, '15 min' in reasons, '5 min' in reasons,
                'observed bid above maximum' in reasons, token)
            if reasons:
                messages.append((w, reasons, token))
        return messages


async def refresh_one(pool, now):
    async with connection(pool) as conn, conn.transaction():
        if not await conn.fetchval('SELECT pg_try_advisory_xact_lock($1)', LOCK):
            return
        aid = await conn.fetchval("""
            SELECT auction FROM personal_auction WHERE refresh <= $1
            ORDER BY refresh LIMIT 1
        """, now)
        if aid is None:
            return
        await conn.execute('UPDATE personal_auction SET refresh=$2 WHERE auction=$1 AND refresh IS NOT NULL',
                           aid, now+900)
        if await completed(conn, aid):
            return
        data, stamp = await shared(conn, aid)
    if not stamp or not 0 <= now-stamp < 900:
        data, stamp = await lookup(aid), None
    async with connection(pool) as conn, conn.transaction():
        rows = await conn.fetch("""
            SELECT * FROM personal_auction WHERE auction=$1 AND fetched <= $2
            ORDER BY owner_id FOR UPDATE
        """, aid, now)
        for row in rows:
            if not data:
                await conn.execute("""
                    UPDATE personal_auction SET missing=true,
                        refresh=CASE WHEN NOT missing AND ends>$3 AND refresh IS NOT NULL
                                     THEN least(refresh,$3+120) ELSE refresh END
                    WHERE owner_id=$1 AND auction=$2
                """, row['owner_id'], aid, now)
            else:
                w = unpack(row)
                if not stamp or stamp > (w['stamp'] or w['fetched']):
                    await observe(conn, w, data, stamp, now)


async def finish(conn, w, token, success, now):
    await conn.execute("""
        UPDATE personal_auction SET pending=NULL,failed=failed OR NOT $4,
            delivered=CASE WHEN $4 AND $5::bigint IS NOT NULL THEN $5 ELSE delivered END
        WHERE owner_id=$1 AND auction=$2 AND pending=$3
    """, w['owner_id'], w['auction'], token, success, now)


async def run(bot, deliver):
    await bot.wait_until_ready()
    ready = False
    refresh = None
    next_refresh = 0
    try:
        while True:
            try:
                if refresh and refresh.done():
                    try:
                        refresh.result()
                    except Exception as exc:
                        print(f'Personal refresh unavailable ({type(exc).__name__})')
                    refresh = None
                async with connection(bot.pool) as conn:
                    if not ready:
                        await migrate(conn)
                    jobs = await claim(conn, int(time.time()))
                    if not ready:
                        ready = True
                        print('Personal reminder polling ready', flush=True)
                if refresh is None and time.monotonic() >= next_refresh:
                    next_refresh = time.monotonic()+20
                    refresh = asyncio.create_task(refresh_one(bot.pool, int(time.time())))
                for job in jobs:
                    try:
                        await deliver(bot, *job)
                    except Exception as exc:
                        print(f'Personal DM status unknown ({type(exc).__name__})')
            except Exception as exc:
                if refresh and refresh.done():
                    refresh = None
                print(f'Personal reminders delayed ({type(exc).__name__})')
            await asyncio.sleep(5)
    finally:
        if refresh:
            refresh.cancel()
            await asyncio.gather(refresh, return_exceptions=True)
