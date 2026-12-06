"""Additive PostgreSQL foundation; never imports or deletes legacy files."""
import os

async def initialise():
    url = os.getenv('DATABASE_URL')
    if not url:
        return None
    import asyncpg
    pool = await asyncpg.create_pool(url, min_size=1, max_size=3, timeout=10, command_timeout=15)
    try:
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute('SELECT pg_advisory_xact_lock(810101)')
            await conn.execute('CREATE TABLE IF NOT EXISTS market_schema_version (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())')
            await conn.execute('INSERT INTO market_schema_version(version) VALUES(1) ON CONFLICT DO NOTHING')
            await conn.execute("CREATE TABLE IF NOT EXISTS auction_raw (id bigint PRIMARY KEY, payload jsonb NOT NULL, collected_at timestamptz NOT NULL DEFAULT now())")
            await conn.execute("CREATE TABLE IF NOT EXISTS auction_pages (cursor_hash text PRIMARY KEY, row_count integer NOT NULL)")
            await conn.execute("CREATE TABLE IF NOT EXISTS auction_backfill (id integer PRIMARY KEY CHECK(id=1), cursor text NOT NULL, complete boolean NOT NULL DEFAULT false, pages bigint NOT NULL DEFAULT 0, updated_at timestamptz, last_error text)")
            await conn.execute("INSERT INTO auction_backfill(id,cursor) VALUES(1,$1) ON CONFLICT DO NOTHING", 'https://api.torn.com/v2/market/auctionhouse?')
            await conn.execute('INSERT INTO market_schema_version(version) VALUES(2) ON CONFLICT DO NOTHING')
    except BaseException:
        await pool.close()
        raise
    return pool
