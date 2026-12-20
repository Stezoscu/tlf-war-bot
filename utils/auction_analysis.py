"""Additive, locally derived auction observations. No Torn requests."""
import asyncio
import json
import math
import time
from contextlib import asynccontextmanager

EARLIEST = 1357916218
BATCH = 400
LOCK = 810104
# The collector owns one session. Leave another available for bot health.
_slot = asyncio.Semaphore(1)


@asynccontextmanager
async def connection(pool):
    if pool is None:
        raise RuntimeError('database unavailable')
    await asyncio.wait_for(_slot.acquire(), 5)
    try:
        async with pool.acquire(timeout=3) as conn:
            yield conn
    finally:
        _slot.release()


async def migrate_analysis(conn):
    """Run off the startup path. Only a short trigger installation touches raw."""
    async with conn.transaction():
        await conn.execute("SET LOCAL lock_timeout='500ms'")
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK)
        if await conn.fetchval('SELECT EXISTS(SELECT 1 FROM market_schema_version WHERE version=4)'):
            return
        await conn.execute("""
            CREATE TABLE auction_index_state (
                id int PRIMARY KEY CHECK(id=1), upper_id bigint NOT NULL, cursor_id bigint NOT NULL DEFAULT 0,
                original_count bigint, dequeued bigint NOT NULL DEFAULT 0,
                processed bigint NOT NULL DEFAULT 0, sales bigint NOT NULL DEFAULT 0,
                latest bigint, updated_at timestamptz
            );
            CREATE TABLE auction_pending (id bigint PRIMARY KEY);
            CREATE TABLE auction_facts (
                id bigint PRIMARY KEY, ended bigint, item_id bigint, name text,
                category text, subtype text, uid bigint, rarity text,
                price bigint, bids bigint, damage float8, accuracy float8, armour float8,
                quality float8, sold boolean NOT NULL
            );
            CREATE TABLE auction_bonus (
                auction_id bigint REFERENCES auction_facts(id), slot int,
                title text NOT NULL, value float8, PRIMARY KEY(auction_id,slot)
            );
            CREATE TABLE auction_terms (
                kind text, label text, PRIMARY KEY(kind,label)
            );
            CREATE INDEX auction_recent ON auction_facts(ended DESC,id DESC) WHERE sold;
            CREATE INDEX auction_by_item ON auction_facts(item_id,ended DESC,id DESC) WHERE sold;
            CREATE INDEX auction_by_uid ON auction_facts(uid,ended DESC,id DESC)
                WHERE sold AND uid IS NOT NULL;
            CREATE INDEX auction_by_bonus ON auction_bonus(lower(title),value,auction_id);

            CREATE FUNCTION enqueue_auction_ids() RETURNS trigger
            LANGUAGE plpgsql SET search_path FROM CURRENT AS $fn$
            BEGIN
                INSERT INTO auction_pending SELECT id FROM incoming ON CONFLICT DO NOTHING;
                RETURN NULL;
            END $fn$;
            CREATE TRIGGER auction_analysis_insert AFTER INSERT ON auction_raw
                REFERENCING NEW TABLE AS incoming FOR EACH STATEMENT
                EXECUTE FUNCTION enqueue_auction_ids();
            INSERT INTO auction_index_state(id,upper_id)
                SELECT 1, coalesce(max(id),0) FROM auction_raw;
            INSERT INTO market_schema_version(version) VALUES(4);
        """)


def integer(value):
    if type(value) is int and 0 <= value <= 2**63-1:
        return value


def number(value):
    if type(value) in (int, float) and abs(value) <= 1e15 and math.isfinite(value):
        return value


def label(value):
    if isinstance(value, str):
        return ' '.join(value.split())[:180] or None


def mapping(value):
    return value if isinstance(value, dict) else {}


def normalise(aid, raw, now):
    data = mapping(raw)
    item = mapping(data.get('item'))
    stats = mapping(item.get('stats'))
    ended = integer(data.get('timestamp'))
    if not ended or not EARLIEST <= ended <= now + 60:
        ended = None
    price, bids = integer(data.get('price')), integer(data.get('bids'))
    buyer = integer(mapping(data.get('buyer')).get('id'))
    item_id = integer(item.get('id')) or None
    name = label(item.get('name'))
    sold = bool(data.get('sold', True) is True and data.get('status') not in ('unsold', 'cancelled')
                and integer(data.get('id')) == aid and ended and price and bids and buyer
                and (item_id or name))
    bonuses = []
    if isinstance(item.get('bonuses'), list):
        for bonus in item['bonuses']:
            entry = mapping(bonus)
            title = label(entry.get('title')) or label(entry.get('name'))
            if title:
                bonuses.append(dict(title=title, value=number(entry.get('value', entry.get('percentage')))))
    return dict(id=aid, ended=ended, item_id=item_id, name=name,
                category=label(item.get('type')), subtype=label(item.get('sub_type')),
                uid=integer(item.get('uid')) or None, rarity=label(item.get('rarity')),
                price=price, bids=bids, damage=number(stats.get('damage')),
                accuracy=number(stats.get('accuracy')), armour=number(stats.get('armor', stats.get('armour'))),
                quality=number(stats.get('quality')), sold=sold, bonuses=bonuses)


def prepare(rows):
    now = int(time.time())
    # A new ID may also lie on this historical keyset page. Expand its bonuses once.
    unique = {r['id']: r['payload'] for r in rows}
    return json.dumps([normalise(aid, json.loads(payload), now) for aid, payload in unique.items()])


WRITE_BATCH = """
    WITH batch AS MATERIALIZED (
        SELECT * FROM jsonb_to_recordset($1::jsonb) AS f(
            id bigint, ended bigint, item_id bigint, name text, category text, subtype text,
            uid bigint, rarity text, price bigint, bids bigint, damage float8, accuracy float8,
            armour float8, quality float8, sold boolean, bonuses jsonb)
    ), added AS (
        INSERT INTO auction_facts
        SELECT id,ended,item_id,name,category,subtype,uid,rarity,price,bids,damage,
               accuracy,armour,quality,sold FROM batch
        ON CONFLICT DO NOTHING RETURNING id,ended,sold
    ), extras AS (
        INSERT INTO auction_bonus
        SELECT b.id, x.ordinality, x.val->>'title', (x.val->>'value')::float8
        FROM batch b JOIN added USING(id)
        CROSS JOIN LATERAL jsonb_array_elements(b.bonuses) WITH ORDINALITY x(val,ordinality)
        RETURNING title
    ), terms AS (
        INSERT INTO auction_terms
        SELECT DISTINCT kind,label FROM (
            SELECT 'item' AS kind, name AS label FROM batch
            UNION ALL SELECT 'category',category FROM batch
            UNION ALL SELECT 'category',subtype FROM batch
            UNION ALL SELECT 'rarity',rarity FROM batch
            UNION ALL SELECT 'bonus',title FROM extras
        ) t WHERE label IS NOT NULL ON CONFLICT DO NOTHING
    )
    UPDATE auction_index_state SET cursor_id=$2, dequeued=dequeued+$3,
        processed=processed+(SELECT count(*) FROM added),
        sales=sales+(SELECT count(*) FROM added WHERE sold),
        latest=greatest(latest,(SELECT max(ended) FROM added)), updated_at=now()
    WHERE id=1
"""


async def process_batch(conn, size=BATCH):
    """Consume new IDs first, then one historical keyset page. Atomic with progress."""
    if not 1 <= size <= BATCH:
        raise ValueError('batch size')
    async with conn.transaction():
        if not await conn.fetchval('SELECT pg_try_advisory_xact_lock($1)', LOCK):
            return False
        state = await conn.fetchrow('SELECT * FROM auction_index_state WHERE id=1')
        if state['original_count'] is None:
            # One snapshot count after trigger installation, before the first dequeue.
            await conn.execute("""
                UPDATE auction_index_state SET original_count=
                    (SELECT count(*) FROM auction_raw)-(SELECT count(*) FROM auction_pending)
                WHERE id=1
            """)
            return True
        pending = await conn.fetch("""
            WITH taken AS (
                DELETE FROM auction_pending WHERE id IN
                (SELECT id FROM auction_pending ORDER BY id LIMIT $1) RETURNING id
            )
            SELECT id,payload FROM taken JOIN auction_raw USING(id)
        """, min(size, 100))
        cursor, upper = state['cursor_id'], state['upper_id']
        history = []
        if cursor < upper:
            history = await conn.fetch("""
                SELECT id,payload FROM auction_raw WHERE id>$1 AND id<=$2 ORDER BY id LIMIT $3
            """, cursor, upper, size)
            cursor = history[-1]['id'] if len(history) == size else upper
        if not pending and not history and cursor == state['cursor_id']:
            return False
        payload = await asyncio.to_thread(prepare, pending + history)
        await conn.execute(WRITE_BATCH, payload, cursor, len(pending))
        return True


async def run(pool):
    ready = False
    while True:
        try:
            async with connection(pool) as conn:
                if not ready:
                    await migrate_analysis(conn)
                    ready = True
                busy = await process_batch(conn)
            await asyncio.sleep(0.25 if busy else 5)
        except Exception as exc:
            print(f'Auction normalisation paused ({type(exc).__name__})')
            await asyncio.sleep(15)
