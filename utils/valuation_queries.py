"""Bounded read queries over schema 5. No networking or startup work."""
import json
import time

from utils.auction_analysis import EARLIEST
from utils.auction_queries import Filters, positive_id
from utils.equipment_history import equipment_history
from utils.market_queries import search
from utils.market_source import INTERVAL
from utils.valuation import MAX_ROWS, DAY, Policy, estimate

BONUSES = """coalesce((SELECT jsonb_agg(jsonb_build_object('title',b.title,'value',b.value)
                         ORDER BY b.slot) FROM auction_bonus b WHERE b.auction_id=f.id),'[]')"""


def decode(record):
    row = dict(record)
    if isinstance(row.get('bonuses'),str):
        row['bonuses'] = json.loads(row['bonuses'])
    return row


async def candidates(conn,target,cutoff,policy,exclude=None,known=False):
    if not target.get('item_id') or not target.get('rarity'):
        return []
    # Index on sold (item_id,ended,id). Expand bonuses only after limiting the facts.
    rows = await conn.fetch(f"""
        SELECT f.*,{BONUSES} AS bonuses FROM (
            SELECT f.* FROM auction_facts f WHERE sold AND item_id=$1 AND ended>=$2
              AND ended<$3 AND lower(rarity)=lower($4) AND id IS DISTINCT FROM $5::bigint
              AND (NOT $6::boolean OR EXISTS(SELECT 1 FROM auction_raw a
                   WHERE a.id=f.id AND a.collected_at<to_timestamp($3::bigint)))
            ORDER BY ended DESC,id DESC LIMIT $7
        ) f
    """,target['item_id'],max(EARLIEST,cutoff-policy.days*DAY),cutoff,
        target['rarity'],exclude,known,MAX_ROWS if known else MAX_ROWS+1,timeout=4)
    return [decode(r) for r in rows]


async def value_target(conn,target,*,cutoff=None,exclude=None,policy=None):
    target = decode(target)
    p = policy or Policy.configured()
    cutoff = cutoff if cutoff is not None else int(time.time())
    rows = await candidates(conn,target,cutoff,p,exclude)
    prior = []
    if target.get('uid'):
        prior = await conn.fetch("""
            SELECT id,uid,price,bids,ended,sold,item_id FROM auction_facts
            WHERE sold AND uid=$1 AND ended>=$2 AND ended<$3 AND id IS DISTINCT FROM $4::bigint
            ORDER BY ended DESC,id DESC LIMIT 5
        """,target['uid'],EARLIEST,cutoff,exclude,timeout=3)
    result = estimate(target,rows,cutoff,policy=p,exclude=exclude,uid_sales=[dict(s) for s in prior])
    if target.get('source') in INTERVAL:
        result.observation = target
        if target.get('error'):
            result.unreliable_source = True
            result.notes.append('Incomplete live scan.')
        if not target.get('stamp') or not 0 <= cutoff-target['stamp'] <= 2*max(
                INTERVAL[target['source']],target.get('delay') or 0):
            result.unreliable_source = True
            result.notes.append('Stale observation.')
    return result


async def resolve(conn,source,identifier,manual=None):
    key = positive_id(identifier)
    if source=='manual':
        return await value_target(conn,dict(manual,item_id=key))
    if source=='historical':
        fact = await conn.fetchrow(f"""SELECT f.*,{BONUSES} AS bonuses
            FROM auction_facts f WHERE id=$1 AND ended>=$2 AND ended<=$3""",
            key,EARLIEST,int(time.time()),timeout=3)
        if not fact:
            raise ValueError('No dated indexed auction with this ID.')
        result = await value_target(conn,fact,cutoff=fact['ended'],exclude=key)
        result.notes.append('Replay by completion time. Backfilled sales may have arrived later.')
        return result
    if source=='uid':
        history = await equipment_history(conn,key)
        if not history.events:
            raise ValueError('No retained equipment with this UID.')
        active = [r for r in history.listings if r['status']=='observed']
        if len(active)>1:
            raise ValueError('Multiple live observations. Choose market or auction and its identifier.')
        if active:
            listing = active[0]
            target = dict(listing['data'],**{k:listing[k] for k in ('source','stamp','delay','error')})
        else:
            target = next((e['data'] for e in reversed(history.events) if e['data']),None)
            if not target:
                raise ValueError('No retained equipment attributes.')
        result = await value_target(conn,target,exclude=target['id'] if target.get('source')=='auction' else None)
        result.notes.extend(n for n in history.notes if n not in result.notes)
        if history.conflict:
            result.unreliable_source = True
        return result
    if source not in ('market','auction'):
        raise ValueError('Unknown equipment source.')
    rows = await search(conn,source,Filters(),identity=key)
    if len(rows)!=1:
        raise ValueError('No unique current listing. Use market UID or active auction ID.')
    return await value_target(conn,rows[0],exclude=key if source=='auction' else None)
