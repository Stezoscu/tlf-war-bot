"""Read-only UID evidence. Source times order events, ingestion times describe coverage."""
import csv
import io
import json
import time
from collections import Counter
from dataclasses import dataclass

from utils.auction_queries import CSV_MAX, positive_id, utc
from utils.market_source import INTERVAL


async def sale_summaries(conn, uids):
    """One batch for the displayed equipment, using the partial sold UID index."""
    ids = sorted({uid for uid in uids if uid})
    if not ids:
        return {}
    rows = await conn.fetch("""
        WITH sales AS (
            SELECT uid,price,ended,item_id, count(*) OVER (PARTITION BY uid) AS n,
                   dense_rank() OVER (PARTITION BY uid ORDER BY ended DESC) AS position
            FROM auction_facts WHERE sold AND uid=ANY($1::bigint[])
                AND ended<=extract(epoch FROM now())
        )
        SELECT uid,n,ended,CASE WHEN count(*)=1 THEN min(price) END AS price,
               min(item_id) AS item_id
        FROM sales WHERE position=1 GROUP BY uid,n,ended
    """, ids, timeout=4)
    return {r['uid']:dict(r) for r in rows}


def difference(row, sale, stamp):
    if not sale or sale['price'] is None or stamp <= sale['ended']:
        return None
    if sale['item_id'] and row['item_id'] != sale['item_id']:
        return None
    return row['price'] - sale['price']


@dataclass
class History:
    uid: int
    sale: dict | None
    events: list
    listings: list
    notes: list

    @property
    def conflict(self):
        return any(note.startswith(('Conflicting ', 'UID changed')) for note in self.notes)


def event(source, identity, kind, at, seen, data, linked=False):
    return dict(source=source, identity=identity, kind=kind, at=at, seen=seen,
                data=data, linked=linked, delta=None)


def timeline(uid, facts, listings, now):
    events, notes = [], set()
    for fact in facts:
        events.append(event('completed', fact['id'], 'sale' if fact['sold'] else 'unknown outcome',
                            fact['ended'], fact['seen'], fact))
    completed = {e['identity']:e for e in events}
    for row in listings:
        source, identity = row['source'], row['identity']
        data = row['data']
        linked = (source=='auction' and row['completed_uid']==uid
                  and row['completed_item'] in (None,row['item_id']))
        if linked:
            if identity in completed:
                completed[identity]['linked'] = True
        elif row['completed_uid'] is not None:
            notes.add('Conflicting completion identity. Association withheld.')
        versions = list(reversed(row['changes']))
        if len(versions)==10:
            notes.add('Earlier changes may have rolled off.')
        versions.append(dict(at=row['stamp'],seen=row['last_seen'],data=data))
        for version in versions:
            if version.get('missing_uid')==uid:
                events.append(event(source,identity,'disappeared',version['at'],
                                    version['seen'],{},linked))
            elif version.get('data',{}).get('uid')==uid:
                events.append(event(source,identity,'ask' if source=='market' else 'bid',
                                    version['at'],version.get('seen'),version['data'],linked))
        if data.get('uid')!=uid:
            notes.add('UID changed on an auction. Other UID observations excluded.')
            continue
        if row['error']:
            notes.add(f'{source} scan incomplete.')
        if now-row['stamp'] > 2*max(INTERVAL[source],row['delay'] or 0):
            notes.add(f'{source} publication stale.')
        if row['status']=='completed record' and not linked:
            row['status']='completion unverified'
        if row['status']=='no longer observed' and not any(v.get('missing_uid')==uid for v in versions):
            notes.add('Earlier disappearance time unavailable.')
    events.sort(key=lambda e:(e['at'],e['source'],e['identity']))
    # Never pick a predecessor from tied prices or compare across a disappearance.
    def series(e):
        return 'sales' if e['kind']=='sale' else (e['source'],e['identity'])

    stamps = Counter((series(e),e['at']) for e in events)
    previous = {}
    attributes = {}
    for e in events:
        data = e['data']
        for field in ('item_id','name','rarity','damage','accuracy','armour','quality','bonuses'):
            value = data.get(field)
            if value is None or value==[]:
                continue
            if field=='bonuses':
                value = sorted(json.dumps(b,sort_keys=True) for b in value)
            if attributes.setdefault(field,value)!=value:
                notes.add('Conflicting equipment details. Check individual source records.')
        key = series(e)
        if e['kind']=='disappeared' or stamps[key,e['at']]>1:
            previous.pop(key,None)
        elif e['kind'] in ('sale','ask','bid'):
            prior = previous.get(key)
            if prior and prior['at'] < e['at'] and prior['data']['item_id']==data['item_id']:
                e['delta'] = data['price']-prior['data']['price']
            previous[key] = e
    return events, notes


async def equipment_history(conn, identifier):
    uid = positive_id(str(identifier))
    sale = (await sale_summaries(conn,[uid])).get(uid)
    facts = await conn.fetch("""
        SELECT f.*,extract(epoch FROM a.collected_at)::bigint AS seen,
            coalesce((SELECT jsonb_agg(jsonb_build_object('title',title,'value',value)
                ORDER BY slot) FROM auction_bonus WHERE auction_id=f.id),'[]') AS bonuses
        FROM (SELECT * FROM auction_facts WHERE uid=$1 AND ended<=extract(epoch FROM now())
              ORDER BY ended DESC,id DESC LIMIT 501) f
        JOIN auction_raw a USING(id)
    """, uid, timeout=4)
    facts = [dict(r,bonuses=json.loads(r['bonuses'])) for r in facts]
    live = []
    if await conn.fetchval('SELECT EXISTS(SELECT 1 FROM market_schema_version WHERE version=5)'):
        rows = await conn.fetch("""
            SELECT l.item_id,l.source,l.identity,l.status,l.data,l.changes,l.stamp,
                extract(epoch FROM l.first_seen)::bigint AS first_seen,
                extract(epoch FROM l.last_seen)::bigint AS last_seen,
                s.error,s.delay,f.uid AS completed_uid,f.item_id AS completed_item
            FROM market_status l JOIN market_scan s USING(item_id,source)
            LEFT JOIN auction_facts f ON l.source='auction' AND f.id=l.identity
            WHERE l.data->>'uid'=$1 OR l.changes @> $2::jsonb
            ORDER BY l.stamp DESC,l.identity DESC LIMIT 501
        """, str(uid),json.dumps([{'data':{'uid':uid}}]), timeout=4)
        live = [dict(r,data=json.loads(r['data']),changes=json.loads(r['changes'])) for r in rows]
    events, notes = timeline(uid,facts,live,int(time.time()))
    if len(events)>CSV_MAX:
        notes.add('Only the newest 500 events retained in this result.')
    return History(uid,sale,events[-CSV_MAX:],[r for r in live if r['data'].get('uid')==uid],sorted(notes))


def history_csv(history, limit=CSV_MAX):
    if not 1<=limit<=CSV_MAX:
        raise ValueError('Choose 1 to 500 events.')
    out = io.StringIO(newline='')
    writer = csv.writer(out)
    fields = ('item_id','name','rarity','damage','accuracy','armour','quality','price','bids','ends')
    writer.writerow(['uid','source','identity','event','source_utc','observed_utc','linked_completion',
                     *fields,'change_same_source','bonuses'])
    for e in history.events[-limit:]:
        d = e['data']
        values = [history.uid,e['source'],e['identity'],e['kind'],utc(e['at']).isoformat(),
                  utc(e['seen']).isoformat() if e['seen'] else None,e['linked'],
                  *(d.get(k) for k in fields),e['delta'],json.dumps(d.get('bonuses',[]))]
        writer.writerow("'" + x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@'))
                        else x for x in values)
    result = out.getvalue().encode('utf-8-sig')
    if len(result)>1500000:
        raise ValueError('Export too large. Reduce the limit.')
    return result
