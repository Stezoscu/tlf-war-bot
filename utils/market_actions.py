"""Owner-bound selections and explicit mutations. Never accept observed data from a form."""
import json
import secrets
import time
from collections import OrderedDict

from utils import auction_watch as watch, discovery, strategy, opportunity_store as db
from utils.strategy import check

CHOICES=OrderedDict()
COMPARE=OrderedDict()
BATCHES=OrderedDict()
MUTATIONS='register amend unwatch apply remember forget acknowledge'.split()


def ticket(owner,kind,data):
    key=secrets.token_urlsafe(18)
    pool=BATCHES if kind=='batch' else CHOICES
    while len(pool)>=(12 if kind=='batch' else 1200):
        pool.popitem(last=False)
    pool[key]=(owner,kind,time.monotonic()+300,data)
    return key


def read(owner,kind,key):
    record=(BATCHES if kind=='batch' else CHOICES).get(key)
    check(record and record[:2]==(owner,kind) and record[2]>time.monotonic(),'Expired selection. Refresh the view.')
    return record[3]


def compared(owner):
    expiry,rows=COMPARE.get(owner,(0,{}))
    return rows if expiry>time.monotonic() else {}


def snapshot(rows,q,now):
    # No seller or third-party data retained. First 100 monitored matches by stable key.
    found={}
    for r in rows:
        x=r['x']
        if x['source']!='bazaar' and not x.get('targeted') and not r['issues'] and discovery.accepts(r,q,now):
            found[x['source']+'-'+str(x['identity'])]=[x['price'],x.get('uid'),r['rank']==1 or
                bool(x.get('ends') and x['ends']<=now+900),x['item_id']]
    return dict(sorted(found.items())[:100]),len(found)


async def changes(c,saved,rows,now):
    old=saved.get('seen',{})
    current,count=snapshot(rows,saved['query'],now)
    events={}
    for key,(price,uid,closing,item) in current.items():
        previous=old.get(key)
        labels=[]
        if not previous:
            relist=uid and any(v[1]==uid and v[3]==item and k!=key and k.split('-')[0]==key.split('-')[0]
                               for k,v in old.items())
            labels.append('Same UID · another listing' if relist else 'New match')
        elif previous[0] and price*100<=previous[0]*95:
            labels.append('Down ≥5%')
        elif previous[0] and price*100>=previous[0]*105:
            labels.append('Up ≥5%')
        if closing and (not previous or not previous[2]):
            labels.append('Within 15m')
        if labels:
            events[key]=', '.join(labels)
    return current,count,events,len(old.keys()-current.keys())


async def persist(c,owner,saved):
    # Saved filters are independent of the evaluation revision. Caller holds the profile lock.
    check(len(saved)<=10,'Keep at most ten searches.')
    await c.execute("""INSERT INTO equipment_profile(owner_id,settings) VALUES($1,$2)
        ON CONFLICT(owner_id) DO UPDATE SET settings=equipment_profile.settings || excluded.settings""",
        owner,json.dumps(dict(searches=saved)))


async def run(c,owner,f,now):
    action=f['action']
    key=f.get('ticket')
    if action=='rerun':
        return dict(read(owner,'query',key),view='Find'),'Reran against monitored observations.'
    if action in ('compare','clear'):
        rows=compared(owner) if action=='compare' else {}
        if action=='compare':
            x=read(owner,'compare',key)
            check(len(rows)<4,'Clear comparison before adding more.')
            rows[x['source'],x['identity']]=x
        if len(COMPARE)>=100:
            COMPARE.popitem(last=False)
        COMPARE[owner]=time.monotonic()+900,rows
        return dict(view='Compare'),'Comparison updated. Use Find equipment to add more.'
    if action in MUTATIONS:
        await c.execute('SELECT pg_advisory_xact_lock($1)',owner)
    if action in ('register','amend','unwatch'):
        x,prior=read(owner,'watch',key)
        aid=x['id']
        current=next((w for w in await watch.watches(c,owner) if w['auction']==aid),None)
        check(prior==({k:current[k] for k in watch.PREFS} if current else None),'Watch changed. Refresh first.')
        if action=='unwatch':
            await watch.remove(c,owner,aid)
            return dict(view='Watches'),'Watch removed.'
        check(f.get('confirm')=='yes','Confirm the watch and any maximum.')
        check(x['ends']>now and (current or x.get('stamp') is None or 0<=now-x['stamp']<=1800),'Refresh this auction first.')
        check((action=='register')==(current is None),'Refresh the watch.')
        amounts={}
        for k in ('maximum','committed'):
            raw=f.get(k) or '0'
            check(raw.isascii() and raw.isdigit(),'Use whole dollars.')
            amounts[k]=int(raw)
        options={k:f.get(k)=='yes' for k in ('fifteen','five','ceiling','bid')}
        if f.get('reported'):
            check(f['reported'] in ('previous bid','leading when checked') and options['bid'],
                  'Tick I have bid when reporting a position.')
            marker='[Bid report] '
            notes=((current or {}).get('notes') or '').split(marker)[0].rstrip()
            options['notes']=(notes+' '+marker+f['reported']+' · '+time.strftime('%d %b %H:%M UTC',time.gmtime(now))).strip()
        clean={k:x.get(k) for k in ('id','item_id','name','category','subtype','uid','rarity','price',
                'damage','accuracy','armour','quality','bonuses','bids','ends','amount')}
        await watch.save(c,owner,aid,now,add=current is None,data=clean,stamp=x.get('stamp'),
                         purpose=f.get('purpose','unspecified'),**amounts,**options)
        return dict(view='Watches'),'Personal watch saved. No bid placed.'
    settings,_=await db.profile(c,owner)
    old=settings.get('strategy',strategy.EMPTY)
    saved=settings.get('searches',{})
    if action=='apply':
        before,after=read(owner,'plan',key)
        check(old==before and f.get('confirm')=='yes','Plan changed or confirmation missing. Preview again.')
        await db.edit(c,owner,lambda data:data.update(strategy=after))
        CHOICES.pop(key,None)
        return dict(view='Strategy'),'Strategy confirmed. Existing Setup rules preserved.'
    if action in ('preview','convert'):
        if action=='convert':
            name=read(owner,'saved',key)
            check(name in saved,'Search unavailable.')
            q=saved[name]['query']
            check(q.get('category'),'Select a category before converting a search.')
            target={k:v for k,v in q.items() if k in strategy.FIELDS}
            target.update(id='goal-'+secrets.token_hex(4),mode='additional',role=name)
            if q.get('item'):
                target['model']=q['item']
            if q.get('price'):
                target['maximum']=q['price']
            raw=json.dumps(dict(strategy.EMPTY,targets=[target]))
            mode='merge'
        else:
            raw=f.get('document') or ''.join(f.get('part'+str(i),'') for i in range(16))
            mode=f.get('mode')
        after=strategy.proposed(old,raw,mode)
        return dict(view='Strategy',preview=after,mode=mode),'Review the full resulting plan. Matching IDs replace entire entries.'
    if action=='remember':
        name=f.get('title','').strip()
        check(0<len(name)<=48 and name.isprintable() and name not in saved,'Use a unique search name (1–48 characters).')
        q=read(owner,'query',key)
        link=f.get('goal','')
        check(not link or any(r['id']==link for r in old['targets']),'Unknown strategy target.')
        purpose=f.get('purpose','')
        check(purpose in ('','personal','resale','both'),'Check purpose.')
        saved[name]=dict(query=q,goal=link,purpose=purpose,signals=[k for k in
                         ('new','limit','closing','drop') if f.get(k)=='yes'])
    elif action in ('forget','acknowledge'):
        name=read(owner,'saved',key)
        check(name in saved,'Search unavailable.')
        if action=='forget':
            del saved[name]
        else:
            rows=await discovery.population(c,owner,now)
            seen,total=snapshot(rows,saved[name]['query'],now)
            check(total<=100,'Narrow to 100 matches before acknowledging.')
            saved[name]['seen']=seen
    else:
        raise ValueError('Unknown action.')
    await persist(c,owner,saved)
    return dict(view='Saved'),'Saved searches updated. Notifications remain off.'
