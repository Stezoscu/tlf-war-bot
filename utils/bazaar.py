"""Local, read-only TornW3B preview. No alert, ledger or observation writes."""
from collections import defaultdict, deque

from utils import opportunity_store as db, tornw3b
from utils.opportunity import assess, evidence
from utils.valuation import dimensions, signature
from utils.valuation_queries import value_target

SOURCE = 'TornW3B · weav3r.dev'
PENDING = SOURCE+' · Bazaar collection disabled · awaiting permission'


class Cache:
    """One item snapshot per route. Optional prior versions are RAM only."""
    def __init__(self, history_seconds=0):
        if type(history_seconds) is not int or not 0 <= history_seconds <= 30*86400:
            raise ValueError('Invalid retention')
        self.ttl = history_seconds
        self.history = deque(maxlen=500)
        self.books = {}
        self.partial = set()

    def expire(self, now):
        self.history = deque((x for x in self.history if now-x['collected'] < self.ttl),maxlen=500)
        for key,rows in list(self.books.items()):
            fresh = [x for x in rows if 0 <= now-x['stamp'] <= 180]
            if fresh:
                self.books[key] = fresh
            else:
                del self.books[key]

    async def refresh(self, client, item, name, ranked, clock):
        key = item, ranked
        self.expire(int(clock()))
        if key not in self.books and key not in self.partial and len(self.books.keys() | self.partial)>=20:
            raise ValueError('Local preview capacity reached')
        self.partial.add(key)
        rows = await tornw3b.scan(client,item,name,ranked,clock)
        old = {x['uid']:x for x in self.books.get(key,[])}
        now = int(clock())
        for row in rows:
            prev = old.get(row['uid'])
            if now-row['stamp']>180 or (prev and (row['stamp']<prev['stamp'] or
                    (row['stamp']==prev['stamp'] and row['price']!=prev['price']))):
                raise ValueError('Stale or conflicting snapshot')
        if self.ttl:
            for row in rows:
                prev = old.get(row['uid'])
                if prev and prev['price']!=row['price']:
                    self.history.append(prev)
        self.books[key] = rows
        self.partial.discard(key)
        self.expire(now)

    def unique(self, official, now):
        self.expire(now)
        seen = {x['uid'] for x in official if x.get('uid')}
        groups = defaultdict(list)
        for rows in self.books.values():
            for x in rows:
                groups[x['uid']].append(x)
        for uid,rows in groups.items():
            if uid in seen or any((x['item_id'],flag) in self.partial for x in rows for flag in (True,False)):
                continue
            if len({(x['item_id'],x['name'],x['price']) for x in rows})!=1:
                continue
            ranked = next((x for x in rows if x['route']=='ranked'),rows[0])
            yield dict(ranked,stamp=min(x['stamp'] for x in rows),
                       routes=sorted(x['route'] for x in rows))


preview = Cache()


async def report(c, owner, now, official=None, matches=lambda x: True):
    preview.expire(now)
    if not preview.books:
        return [SOURCE+' · incomplete preview' if preview.partial else PENDING]
    if official is None:
        official = await db.observations(c)
    rows = [x for x in preview.unique(official.values(),now) if matches(x)]
    lines = [f'{SOURCE} · local preview · {len(rows)} distinct asks after exclusions · first 3 · no alerts']
    if not rows:
        return lines
    settings,_ = await db.profile(c,owner)
    await db.apply_balance(c,owner,settings)
    for x in sorted(rows,key=lambda x:x['price'])[:3]:
        label = (f"TornW3B {x['name']} UID {x['uid']} · ask ${x['price']:,} · "
                 f"{now-x['stamp']}s old · {'+'.join(x['routes'])}")
        if not signature(x) or not dimensions(x):
            lines.append(label+' · insufficient attributes')
            continue
        v = await value_target(c,x,cutoff=now)
        ev = evidence(v)
        decision = assess(x,ev,settings,now)
        if ev['conflict'] or v.unreliable_source:
            lines.append(label+' · conflicting evidence')
            continue
        fair = f"${v.value:,}" if v.value is not None else 'unsupported'
        lines.append(f"{label} · estimate {fair} · {ev['confidence']} · simulated {decision['kind']}")
    return lines
