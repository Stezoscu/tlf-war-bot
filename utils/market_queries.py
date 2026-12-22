"""Bounded live reads with the same numeric and bonus predicates as completed sales."""
import json
from utils.auction_queries import Filters, describe_sales

CURRENT = """
    FROM market_status l JOIN market_scan s USING(item_id,source)
    JOIN market_watch w USING(item_id)
    CROSS JOIN LATERAL jsonb_to_record(l.data) f(
        id bigint,item_id bigint,name text,category text,subtype text,uid bigint,
        rarity text,price bigint,bids bigint,damage float8,accuracy float8,
        armour float8,quality float8,bonuses jsonb,ends bigint,amount bigint)
    WHERE w.enabled AND l.status='observed'
"""
ORDER = {'lowest': 'f.price', 'highest': 'f.price DESC', 'recent': 'l.stamp DESC',
         'ending': 'f.ends', 'quality': 'f.quality DESC NULLS LAST'}


async def search(conn, source, filters, sort='lowest', identity=None):
    where, args = filters.where(live=True)
    args.append(source)
    where += f' AND l.source=${len(args)}'
    if identity:
        args.append(identity)
        where += f' AND l.identity=${len(args)}'
    return await conn.fetch("""
        SELECT f.*,l.first_seen,l.last_seen,l.stamp,s.error,s.delay,l.source
    """ + CURRENT + f' AND {where} ORDER BY {ORDER[sort]},l.identity LIMIT 6',
                            *args, timeout=4)


def feed_health(row):
    return (f"{row['source']} · {row['usable']}/{row['watches']} fresh and complete"
            f" · {row['due']} due · {row['incomplete']} incomplete")


async def coverage(conn, source):
    return await conn.fetchrow("""
        SELECT $1::text AS source, count(*) AS watches, max(completed) AS latest, min(completed) AS oldest,
            count(*) FILTER(WHERE due<=now()) AS due,
            count(*) FILTER(WHERE error IS NULL AND floor(extract(epoch from now()))-stamp
                BETWEEN 0 AND CASE WHEN source='market' THEN 7200 ELSE 1800 END) AS usable,
            count(*) FILTER(WHERE error IS NOT NULL) AS incomplete,
            count(*) FILTER(WHERE failures>0) AS failures,
            count(*) FILTER(WHERE stamp IS NULL OR floor(extract(epoch from now()))-stamp
                NOT BETWEEN 0 AND CASE WHEN source='market' THEN 7200 ELSE 1800 END) AS stale,
            max(error) AS example
        FROM market_scan JOIN market_watch USING(item_id) WHERE enabled AND source=$1
    """, source, timeout=3)


async def count_current(conn, source):
    return await conn.fetchval('SELECT count(*) ' + CURRENT +
                               ' AND l.observed AND l.source=$1', source, timeout=4)


async def compare(conn, row):
    filters = Filters(item=str(row['item_id']), days=90)
    where, args = filters.where()
    bonuses = json.loads(row['bonuses'])
    if not row['rarity'] or not bonuses or any(b['value'] is None for b in bonuses):
        raise ValueError('Comparison needs recorded rarity and valued bonuses. No broader fallback.')
    signature = sorted([[b['title'].lower(), b['value']] for b in bonuses])
    args.extend([row['rarity'], json.dumps(signature), row['quality']])
    rarity, bonus, quality = ('$'+str(i) for i in range(len(args)-2,len(args)+1))
    rows = await conn.fetch(f"""
        SELECT f.id,f.price,f.ended FROM auction_facts f WHERE {where}
            AND lower(f.rarity)=lower({rarity})
            AND ({quality}::float8 IS NULL OR abs(f.quality-{quality})<=5)
            AND (SELECT jsonb_agg(jsonb_build_array(lower(title),value)
                 ORDER BY lower(title) COLLATE "C",value)
                 FROM auction_bonus WHERE auction_id=f.id)={bonus}::jsonb
        ORDER BY f.ended DESC,f.id DESC LIMIT 1001
    """, *args, timeout=4)
    return describe_sales(rows[:1000], filters.end), rows[:3], len(rows)>1000
