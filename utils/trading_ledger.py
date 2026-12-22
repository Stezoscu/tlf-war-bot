"""Manual equipment ledger. No source observation mutates a position."""
import csv
import io
import json
from collections import Counter
from datetime import datetime, timezone
from statistics import median

from utils.auction_watch import watches
from utils.currency import convert


async def migrate(c):
    async with c.transaction():
        await c.execute('SELECT pg_advisory_xact_lock(810109)')
        if await c.fetchval('SELECT EXISTS(SELECT 1 FROM market_schema_version WHERE version=9)'):
            return
        await c.execute("""
            CREATE TABLE trade_position(
                id bigserial PRIMARY KEY, owner_id bigint NOT NULL, data jsonb NOT NULL
            );
            CREATE INDEX trade_owner ON trade_position(owner_id,id DESC);
            CREATE TABLE trade_revision(
                id bigserial PRIMARY KEY, position bigint NOT NULL REFERENCES trade_position,
                changed timestamptz NOT NULL DEFAULT now(), action text NOT NULL,
                snapshot jsonb NOT NULL
            );
            CREATE INDEX trade_changes ON trade_revision(position,id DESC);
            INSERT INTO equipment_profile(owner_id,settings)
                SELECT DISTINCT owner_id,'{}'::jsonb FROM personal_auction WHERE bid
                ON CONFLICT DO NOTHING;
            INSERT INTO market_schema_version(version) VALUES(9);
        """)


def timestamp(value, now):
    if not value:
        return now
    try:
        dt=datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt=dt.replace(tzinfo=timezone.utc)
        t=int(dt.timestamp())
        if 0<t<=now:
            return t
    except (ValueError,OverflowError,OSError):
        pass
    raise ValueError('Enter a past ISO date/time, UTC by default.')


def rates():
    c=convert(0)
    return dict(dollars_per_dp=c.dollars_per_pack,gbp_per_25=str(c.gbp_per_25),rate_at=c.calculated_at)


def totals(r,now):
    buy=r['buy']
    sale=r.get('sale')
    cost=buy['price']+buy.get('costs',0)
    net=sale['price']-sale.get('fees',0)-sale.get('costs',0) if sale else None
    return dict(cost=cost,net=net,realised=net-cost if sale else None,
                return_pct=100*(net-cost)/cost if sale else None,
                held_days=((sale['at'] if sale else now)-buy['at'])/86400)


def validate(r,others):
    b=r['buy']
    if not all(b.get(k) for k in ('uid','name','category','purpose','source','price')):
        raise ValueError('Purchase requires UID, name, category, purpose, source and price.')
    if b['purpose'] not in ('personal','resale'):
        raise ValueError('Choose personal or resale.')
    history=[b,*r['listings']]
    if 'sale' in r:
        history.append(r['sale'])
    if any(a['at']>z['at'] for a,z in zip(history,history[1:])):
        raise ValueError('Dates must follow purchase, listing and sale order.')
    for event in history:
        if not event.get('source') or not event.get('price'):
            raise ValueError('Specify source and actual price.')
        if any(type(event.get(k,0))!=int or not 0<=event.get(k,0)<=10**14 for k in ('price','fees','costs')):
            raise ValueError('Use nonnegative whole amounts up to 100 trillion.')
        if any(isinstance(v,str) and (not v.strip() or len(v)>300) for v in event.values()):
            raise ValueError('Text fields must be 1–300 characters.')
    for old in others:
        if old.get('void') or old['id']==r.get('id'):
            continue
        if b.get('watch') and b['watch']==old['buy'].get('watch'):
            raise ValueError('Auction already linked.')
        if b['uid']==old['buy']['uid'] and not (
                old.get('sale',{}).get('at',float('inf'))<b['at'] or
                r.get('sale',{}).get('at',float('inf'))<old['buy']['at']):
            raise ValueError('Overlapping position for this UID.')


async def positions(c,owner):
    rows=await c.fetch('SELECT id,data FROM trade_position WHERE owner_id=$1 ORDER BY id DESC LIMIT 1000',
                       owner,timeout=3)
    return [dict(json.loads(row['data']),id=row['id']) for row in rows]


async def change(c,owner,action,position,values,now,confirm=False):
    v={k:value for k,value in values.items() if value is not None}
    if 'at' in v and not 0<v['at']<=now:
        raise ValueError('Invalid transaction date.')
    if action in ('sell','correct_sale','void','reopen') and not confirm:
        raise ValueError('Use confirm:true for this explicit manual change.')
    async with c.transaction():
        await c.execute('SELECT pg_advisory_xact_lock($1)',owner)
        rows=await positions(c,owner)
        if action=='buy':
            if len(rows)>=1000:
                raise ValueError('Ledger capacity reached.')
            r=dict(buy=dict(rates(),at=now),listings=[])
        else:
            r=next((x for x in rows if x['id']==position and not x.get('void')),None)
            if not r:
                raise ValueError('Position not found.')
        if action in ('buy','correct_buy'):
            if 'fees' in v:
                raise ValueError('Record acquisition fees under costs.')
            if v.get('watch'):
                watch=await c.fetchval('SELECT data FROM personal_auction WHERE owner_id=$1 AND auction=$2',
                                       owner,v['watch'])
                if not watch:
                    raise ValueError('Private watch not found.')
                linked=json.loads(watch)
                if linked.get('uid') and linked['uid']!=v.get('uid',r['buy'].get('uid')):
                    raise ValueError('Watch UID mismatch.')
            if v.get('evaluation'):
                ref=await c.fetchval('SELECT result FROM opportunity WHERE id=$1 AND owner_id IN (0,$2)',
                                     v['evaluation'],owner)
                if not ref or json.loads(ref)['item'].get('uid')!=v.get('uid',r['buy'].get('uid')):
                    raise ValueError('Matching evaluation not found.')
                decision=json.loads(ref)
                v['expected_profit']=decision.get('profit')
                v['estimate_at']=decision.get('evaluated')
            if v.get('uid') and r['buy'].get('uid',v['uid'])!=v['uid']:
                for k in ('evaluation','expected_profit','estimate_at'):
                    r['buy'].pop(k,None)
                r['buy'].pop('watch',None)
            if any(k in v and v[k]!=r['buy'].get(k) for k in ('name','uid','item_id')):
                r.pop('mark',None)
            r['buy'].update(v)
            if (r['buy'].get('estimate_at') or now+1)>r['buy']['at']:
                r['buy'].pop('expected_profit',None)
        elif action=='mark':
            if 'sale' in r or v.get('uid')!=r['buy']['uid'] or not v.get('fair'):
                raise ValueError('Holding changed. Refresh your portfolio.')
            r['mark']=v
        elif action in ('listing','correct_listing'):
            if not set(v)<=set(('price','at','source','notes')):
                raise ValueError('Use price, date, source or notes for listing history.')
            if action=='listing':
                if 'sale' in r or len(r['listings'])>=100:
                    raise ValueError('Closed position or listing history full.')
                r['listings'].append({'at':now,**v})
            elif r['listings']:
                r['listings'][-1].update(v)
            else:
                raise ValueError('No listing to correct.')
        elif action in ('sell','correct_sale'):
            if ('sale' in r)!=(action=='correct_sale'):
                raise ValueError('Check whether the position has already sold.')
            if not set(v)<=set(('price','at','source','fees','costs','notes')):
                raise ValueError('Use price, date, source, fees, costs or notes for a sale.')
            if action=='sell':
                r['sale']=dict(rates(),at=now)
            r['sale'].update(v)
        elif action=='reopen' and 'sale' in r:
            del r['sale']
        elif action=='void':
            r['void']=True
        else:
            raise ValueError('Invalid position action.')
        validate(r,rows)
        payload=json.dumps({k:v for k,v in r.items() if k!='id'})
        if action=='buy':
            position=await c.fetchval('INSERT INTO trade_position(owner_id,data) VALUES($1,$2) RETURNING id',
                                      owner,payload)
        else:
            await c.execute('UPDATE trade_position SET data=$3 WHERE owner_id=$1 AND id=$2',owner,position,payload)
        await c.execute('INSERT INTO trade_revision(position,action,snapshot) VALUES($1,$2,$3)',
                        position,action,payload)
        if action=='mark':
            return position
        await c.execute("""
            INSERT INTO equipment_profile(owner_id,settings) VALUES($1,'{}')
            ON CONFLICT(owner_id) DO UPDATE SET revision=equipment_profile.revision+1
        """,owner)
        return position


def performance(rows,bids,capital,now):
    opened=Counter()
    gains=losses=turnover=closed=personal=0
    durations=[]
    linked=set()
    held=set()
    for r in rows:
        if r.get('void'):
            continue
        b=r['buy']
        t=totals(r,now)
        linked.add(b.get('watch'))
        if 'sale' not in r:
            held.add(b['uid'])
        if b['purpose']=='personal':
            if 'sale' not in r:
                personal+=t['cost']
            continue
        turnover+=t['cost']
        if 'sale' in r:
            closed+=1
            durations.append(t['held_days'])
            gains+=max(0,t['realised'])
            losses+=min(0,t['realised'])
        else:
            opened[b['category']]+=t['cost']
    committed=unknown=0
    for w in bids:
        if (not w['bid'] or w['purpose']=='personal' or w['auction'] in linked
                or w['data'].get('uid') in held):
            continue
        if w['committed']:
            committed+=w['committed']
        else:
            unknown+=1
    stock=sum(opened.values())
    return dict(opened=opened,stock=stock,personal=personal,committed=committed,unknown=unknown,
                available=capital-stock-committed+min(0,gains+losses),capital=capital,
                gains=gains,losses=losses,realised=gains+losses,closed=closed,
                median_days=median(durations) if durations else None,turnover=turnover/capital)


async def balance(c,owner,capital,now):
    return performance(await positions(c,owner),await watches(c,owner),capital,now)


def export(rows,now):
    buffer=io.StringIO(newline='')
    writer=csv.writer(buffer)
    fields='uid item_id name category bonuses attributes purpose watch evaluation source at price costs notes dollars_per_dp gbp_per_25 rate_at'.split()
    sales='source at price fees costs notes dollars_per_dp gbp_per_25 rate_at'.split()
    writer.writerow(['position','void',*fields,*['sale_'+k for k in sales],
                     'cost','net','realised','return_pct','held_days','last_ask'])
    for r in rows[:500]:
        values=[r['id'],bool(r.get('void')),*[r['buy'].get(k) for k in fields],
                *[r.get('sale',{}).get(k) for k in sales],
                *totals(r,now).values(),r['listings'][-1]['price'] if r['listings'] else None]
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in values])
    return buffer.getvalue().encode('utf-8-sig')
