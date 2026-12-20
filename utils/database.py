"""Additive PostgreSQL foundation; never imports or deletes legacy files."""
import os

async def initialise():
    url = os.getenv('DATABASE_URL')
    if not url:
        return None
    import asyncpg
    pool = await asyncpg.create_pool(url, min_size=1, max_size=3, timeout=10, command_timeout=15)
    try:
        async with pool.acquire() as conn:
            await migrate(conn)
    except BaseException:
        await pool.close()
        raise
    return pool


async def migrate(conn):
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock(810101)')
        await conn.execute('CREATE TABLE IF NOT EXISTS market_schema_version (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())')
        await conn.execute('INSERT INTO market_schema_version(version) VALUES(1) ON CONFLICT DO NOTHING')
        await conn.execute("CREATE TABLE IF NOT EXISTS auction_raw (id bigint PRIMARY KEY, payload jsonb NOT NULL, collected_at timestamptz NOT NULL DEFAULT now())")
        await conn.execute("CREATE TABLE IF NOT EXISTS auction_pages (cursor_hash text PRIMARY KEY, row_count integer NOT NULL)")
        await conn.execute("CREATE TABLE IF NOT EXISTS auction_backfill (id integer PRIMARY KEY CHECK(id=1), cursor text NOT NULL, complete boolean NOT NULL DEFAULT false, pages bigint NOT NULL DEFAULT 0, updated_at timestamptz, last_error text)")
        await conn.execute("INSERT INTO auction_backfill(id,cursor) VALUES(1,$1) ON CONFLICT DO NOTHING", 'https://api.torn.com/v2/market/auctionhouse?')
        await conn.execute('INSERT INTO market_schema_version(version) VALUES(2) ON CONFLICT DO NOTHING')
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS auction_live_state (
                stream text PRIMARY KEY CHECK (stream IN ('primary','reconcile')),
                anchor_id bigint, anchor_ts bigint, follow_up boolean NOT NULL DEFAULT false,
                covered_through bigint, recovery_floor bigint, recovery_head bigint,
                cursor_to bigint, last_attempt_at timestamptz,
                last_response_at timestamptz, last_valid_page_at timestamptz,
                expected jsonb NOT NULL DEFAULT '[]', seen jsonb NOT NULL DEFAULT '[]',
                candidates jsonb NOT NULL DEFAULT '[]', last_verified jsonb NOT NULL DEFAULT '[]',
                last_completed_at timestamptz, latest_observed bigint,
                pages bigint NOT NULL DEFAULT 0, inserted bigint NOT NULL DEFAULT 0,
                duplicates bigint NOT NULL DEFAULT 0, anomalies bigint NOT NULL DEFAULT 0,
                conflicts bigint NOT NULL DEFAULT 0, failures integer NOT NULL DEFAULT 0,
                last_error text,
                CHECK ((cursor_to IS NULL AND recovery_floor IS NULL AND recovery_head IS NULL)
                    OR (cursor_to IS NOT NULL AND recovery_head IS NOT NULL
                        AND recovery_floor IS NOT NULL AND recovery_head >= cursor_to
                        AND cursor_to >= recovery_floor))
            );
            INSERT INTO auction_live_state(stream) VALUES ('primary'),('reconcile')
                ON CONFLICT DO NOTHING;
            CREATE TABLE IF NOT EXISTS auction_anomaly (
                fingerprint text PRIMARY KEY, auction_id bigint, category text NOT NULL,
                reason text NOT NULL, evidence jsonb NOT NULL,
                first_seen timestamptz NOT NULL DEFAULT now(),
                last_seen timestamptz NOT NULL DEFAULT now(),
                observations bigint NOT NULL DEFAULT 1,
                status text NOT NULL DEFAULT 'open'
            );
            INSERT INTO market_schema_version(version) VALUES(3) ON CONFLICT DO NOTHING;
        """)
