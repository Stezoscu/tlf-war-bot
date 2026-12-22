"""Bounded watch scheduling. A lease covers HTTP, a short transaction publishes results."""
import asyncio
import json
import time
import uuid

from utils.auction_analysis import connection
from utils.api import client, live_scan
from utils.market_source import INTERVAL, scan

MAX_WATCH = 40
LOCK = 810105
published = asyncio.Event()


def next_delay(source, stamp, delay, now, complete):
    period = max(INTERVAL[source], delay or 0)
    if not complete or not stamp or now < stamp:
        return period
    # Delayed cache stamps can be a full period behind the visible publication.
    # Aim just after the next boundary. Never retry tightly on a stalled cache.
    return min(period, max(45, period - (now-stamp) % period + 5))


def publication_delay(job, result, now):
    source=job['source']
    period=INTERVAL[source]
    stamp=result.stamp
    # One retry window when the old publication straddles the age cutoff.
    if (not result.error and stamp and job['stamp']==stamp and
            result.delay==period and 2*period<=now-stamp<2*period+60):
        return 75
    # Two bounded follow-ups for delayed hourly books. Never accelerate partial scans.
    if (source=='market' and not result.error and stamp and result.delay==period
            and 2*period<=now-stamp<2*period+1200):
        late=now-stamp-2*period
        return 300 if late<300 else 900
    return next_delay(source,stamp,result.delay,now,result.error is None)


def filtered_pause(client):
    # Keep adjacent pages close across cache rollovers only when the shared budget has room.
    used=sum(time.monotonic()-t<60 for t in client.calls)
    return 4 if used<=14 else 16


def worker_pause(job, client):
    used=sum(time.monotonic()-t<60 for t in client.calls)
    if used>=25:
        return 25
    # Drain already-due work only after startup, preserving headroom for legacy and personal calls.
    if job and job.get('overdue') and used<=14 and time.monotonic()-client.started>=60:
        return 4
    return 10 if job and job['source']=='auction' and used<=17 else 16


async def migrate(conn):
    async with conn.transaction():
        await conn.execute("SET LOCAL lock_timeout='500ms'")
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK)
        versions = await conn.fetch('SELECT version FROM market_schema_version')
        if any(r['version'] == 5 for r in versions):
            return
        if not any(r['version'] == 4 for r in versions):
            raise RuntimeError('Waiting for historical analytics')
        await conn.execute("""
            CREATE TABLE market_watch (
                item_id bigint PRIMARY KEY, priority int NOT NULL CHECK(priority BETWEEN 1 AND 5),
                bonus text, enabled boolean NOT NULL DEFAULT true
            );
            CREATE TABLE market_scan (
                item_id bigint REFERENCES market_watch, source text CHECK(source IN ('market','auction')),
                due timestamptz NOT NULL DEFAULT now(), lease uuid, attempted timestamptz,
                completed timestamptz, stamp bigint, delay bigint, pages int DEFAULT 0,
                error text DEFAULT 'awaiting scan', failures int NOT NULL DEFAULT 0,
                PRIMARY KEY(item_id,source)
            );
            CREATE TABLE market_listing (
                item_id bigint, source text, identity bigint, data jsonb NOT NULL,
                observed boolean NOT NULL, withdrawn boolean NOT NULL DEFAULT false,
                first_seen timestamptz NOT NULL DEFAULT now(),
                last_seen timestamptz NOT NULL DEFAULT now(), stamp bigint NOT NULL,
                changes jsonb NOT NULL DEFAULT '[]',
                PRIMARY KEY(item_id,source,identity),
                FOREIGN KEY(item_id,source) REFERENCES market_scan
            );
            CREATE VIEW market_status AS
                SELECT l.*, CASE
                    WHEN l.source='auction' AND EXISTS (
                        SELECT 1 FROM auction_raw a WHERE a.id=l.identity
                    ) THEN 'completed record'
                    WHEN l.source='auction' AND (data->>'ends')::bigint<=extract(epoch FROM now())
                        THEN 'expired'
                    WHEN withdrawn OR last_seen < now()-interval '30 days' THEN 'unknown'
                    WHEN observed THEN 'observed' ELSE 'no longer observed'
                END AS status
                FROM market_listing l;
            INSERT INTO market_schema_version(version) VALUES(5);
        """)


async def configure(conn, item, priority, bonus, remove=False):
    if not 1 <= item <= 2147483647 or not 1 <= priority <= 5:
        raise ValueError('Use a positive item ID and priority 1 to 5.')
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK)
        old = await conn.fetchrow('SELECT * FROM market_watch WHERE item_id=$1', item)
        if remove:
            if not old or not old['enabled']:
                raise ValueError('Item is not watched.')
            await conn.execute('UPDATE market_watch SET enabled=false WHERE item_id=$1', item)
        else:
            if not old or not old['enabled']:
                if await conn.fetchval('SELECT count(*) FROM market_watch WHERE enabled') >= MAX_WATCH:
                    raise ValueError('Watchlist full.')
            await conn.execute("""
                INSERT INTO market_watch VALUES($1,$2,$3,true)
                ON CONFLICT(item_id) DO UPDATE SET priority=$2,bonus=$3,enabled=true
            """, item, priority, bonus)
            if old and old['enabled'] and old['bonus'] == bonus:
                return
        # Invalidate in-flight responses from a different scope without inferring a sale.
        await conn.execute("""
            INSERT INTO market_scan(item_id,source) VALUES($1,'market'),($1,'auction')
            ON CONFLICT(item_id,source) DO UPDATE SET lease=NULL, due=now(), completed=NULL,
                stamp=NULL,attempted=NULL,error='scope changed',pages=0,failures=0
        """, item)
        await conn.execute('UPDATE market_listing SET withdrawn=true WHERE item_id=$1', item)


async def claim(conn):
    return await conn.fetchrow("""
        WITH candidate AS (
            SELECT item_id,source,bonus,due<=now()-interval '45 seconds' AS overdue
            FROM market_scan JOIN market_watch USING(item_id)
            WHERE enabled AND (due<=now() OR (
                source='market' AND error='terminal total mismatch'
                AND bonus NOT IN ('Any','All','Ranked')
                AND attempted<now()-interval '10 minutes'))
            ORDER BY due-priority*interval '30 seconds',source,item_id
            LIMIT 1 FOR UPDATE OF market_scan SKIP LOCKED
        )
        UPDATE market_scan s SET lease=$1,due=now()+interval '5 minutes',attempted=now(),
            error='scan pending'
        FROM candidate c WHERE s.item_id=c.item_id AND s.source=c.source
        RETURNING s.*,c.bonus,c.overdue
    """, uuid.uuid4())


SAVE = """
    INSERT INTO market_listing AS l(item_id,source,identity,data,observed,stamp)
    SELECT $1,$2,(r->>'id')::bigint,r,true,$3 FROM jsonb_array_elements($4::jsonb) r
    ON CONFLICT(item_id,source,identity) DO UPDATE SET
        observed=true, withdrawn=false, last_seen=now(), stamp=excluded.stamp,data=excluded.data,
        changes=CASE WHEN l.observed AND l.data=excluded.data THEN l.changes ELSE
            (jsonb_build_array(jsonb_build_object('at',l.stamp,'data',l.data,
                'seen',extract(epoch FROM l.last_seen)::bigint)) ||
             l.changes) - 10 END
"""


async def publish(conn, job, result):
    item, source = job['item_id'], job['source']
    async with conn.transaction():
        if not await conn.fetchval("""
            SELECT true FROM market_scan WHERE item_id=$1 AND source=$2 AND lease=$3 FOR UPDATE
        """, item, source, job['lease']):
            return False
        stamp = result.stamp
        if stamp and stamp < (job['stamp'] or 0):
            result.error = 'older publication'
            stamp = None
        if stamp:
            rows = list(result.rows.values())
            bonus = job['bonus']
            if bonus == 'Ranked' or (source == 'auction' and bonus):
                if bonus in ('Any', 'Ranked'):
                    rows = [r for r in rows if r['bonuses'] or r['rarity']]
                else:
                    rows = [r for r in rows if any(b['title'].casefold() == bonus.casefold()
                                                   for b in r['bonuses'])]
            await conn.execute(SAVE, item, source, stamp, json.dumps(rows))
            if result.error is None:
                await conn.execute("""
                    UPDATE market_listing SET observed=false,
                        changes=(jsonb_build_array(jsonb_build_object('at',$4::bigint,
                            'missing_uid',(data->>'uid')::bigint,
                            'seen',extract(epoch FROM now())::bigint)) || changes) - 10
                    WHERE item_id=$1 AND source=$2 AND observed AND NOT withdrawn
                      AND identity<>ALL($3::bigint[])
                """, item, source, [r['id'] for r in rows], stamp)
        interval = publication_delay(job,result,int(time.time()))
        await conn.execute("""
            UPDATE market_scan SET lease=NULL, error=$3::text, pages=$4,
                stamp=coalesce($5,stamp),delay=coalesce($6,delay),
                due=now()+$7::int*interval '1 second',
                completed=CASE WHEN $3 IS NULL THEN now() ELSE completed END,
                failures=CASE WHEN $3 IS NULL THEN 0 ELSE failures+1 END
            WHERE item_id=$1 AND source=$2
        """, item, source, result.error, result.pages, stamp, result.delay, interval)
        return True


async def prune(conn):
    # Stale data ages out as unknown, never as evidence of a sale.
    await conn.execute("""
        DELETE FROM market_listing WHERE ctid IN (
            SELECT ctid FROM market_listing
            WHERE last_seen < now()-interval '30 days' LIMIT 5000
        )
    """)


async def run(pool):
    ready = False
    cleanup = 0
    report = time.monotonic()+60
    while True:
        job=None
        try:
            async with connection(pool) as conn:
                if not ready:
                    await migrate(conn)
                    ready = True
                if time.monotonic() >= cleanup:
                    await prune(conn)
                    cleanup = time.monotonic() + 3600
                job = await claim(conn)
            if job:
                bonus = None if job['bonus']=='Ranked' else job['bonus']
                token = live_scan.set(True)
                try:
                    if job['source']=='market' and bonus not in (None,'Any','All'):
                        result=await scan('market',job['item_id'],'Any',local_bonus=bonus,pause=filtered_pause(client))
                        if result.error=='terminal total mismatch':
                            result.error='ranked total mismatch'
                    else:
                        result = await scan(job['source'], job['item_id'], bonus)
                finally:
                    live_scan.reset(token)
                async with connection(pool) as conn:
                    if await publish(conn, job, result):
                        published.set()
        except Exception as exc:
            print(f'Market scan paused ({type(exc).__name__})')
        if time.monotonic() >= report:
            print(client.usage(), flush=True)
            report = time.monotonic()+60
        await asyncio.sleep(worker_pause(job,client))
