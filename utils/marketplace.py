"""Private server-rendered marketplace. No third-party resources or script state."""
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from statistics import median

from utils import discovery as search, market_actions as actions, strategy, auction_watch as watch
from utils import opportunity_store as db
from utils.currency import convert

VIEWS='Today Find Personal Resale Immediate Early Near Combined Review Compare Saved Strategy Weapons Changes'.split()
CSS="""
.deck{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(330px,100%),1fr));gap:.7rem;align-items:start}
.deck article{margin:0;min-width:0;white-space:normal}.deck details{padding:.35rem;border:1px solid #355166}
.deck h2{margin:.2rem 0;font-size:1.15rem}.deck strong,.tone{color:#80f1d0}
.compare{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(280px,1fr);gap:.6rem;overflow:auto}
textarea,pre{width:100%;white-space:pre-wrap;overflow-wrap:anywhere;background:#102132;color:#e6eff8;padding:.7rem}
.filters select{min-height:44px}.deck p{margin:.45rem 0}button{overflow-wrap:anywhere}
"""
NAMES=dict(item='Model, item ID or UID',minimum='Min bonus %',upper='Max bonus %',second='Second bonus',
           second_min='Second min %',price='Max T$',floor='Min T$',ending='Ends within min',age='Max age min',
           eligible='Eligibility',days='Days (1–365)',committed='Reported commitment',maximum='Personal maximum',
           fifteen='15 min',five='5 min',ceiling='Ceiling alert',bid='I have bid',goal='Strategy target',
           new='New match',drop='Price cut',limit='Below limit',closing='Closing soon')
OPTIONS=dict(source=['auction','market','bazaar'],category=strategy.CATEGORIES,slot=strategy.SLOTS,
             eligible=['personal','resale','research'],sort=search.SORT)


SCRIPT="""addEventListener('click',e=>{
const id=e.target.dataset.download
if(!id)return
const a=document.createElement('a')
a.download=id+'.json'
a.href=URL.createObjectURL(new Blob([document.getElementById(id).value],{type:'application/json'}))
a.click()
setTimeout(()=>URL.revokeObjectURL(a.href),5000)
})
addEventListener('formdata',e=>{
const data=e.formData
if(!data.has('document'))return
const raw=Array.from(data.get('document'))
data.delete('document')
for(let i=0;i<raw.length;i+=280)data.set('part'+(i/280),raw.slice(i,i+280).join(''))
})
"""


async def pick(c,owner,token,x):
    current=next((w for w in await watch.watches(c,owner) if w['auction']==x['id']),None)
    settings,_=await db.profile(c,owner)
    return (f'<article>{esc(x["name"])} · #{x["id"]} · {traits(x)} · {cash(x["price"])} · {stamp(x["ends"])}'+
            registration(owner,token,x,current,settings.get('reminders',{}))+'</article>')


def esc(v):
    return escape(str(v))


def cash(n):
    return f'T${n:,}' if n is not None else '—'


def stamp(n):
    return datetime.fromtimestamp(n,timezone.utc).strftime('%d %b %Y %H:%M UTC')


def age(n):
    return f'{n//3600}h {n%3600//60}m' if n>=3600 else f'{n//60}m {n%60}s'


def hidden(k,v):
    return f'<input type=hidden name="{k}" value="{esc(v)}">'


def form(token,body,key=None):
    if 'name=intent' in body and 'name=view' not in body and 'name="view"' not in body:
        body=hidden('view','Find')+body
    return '<form method=post class=filters>'+token+(hidden('ticket',key) if key else '')+body+'</form>'


def button(k,label):
    if k in actions.MUTATIONS:
        view='Watches' if k in ('register','amend','unwatch') else 'Setup'
        return hidden('view',view)+f'<button name=action value="{k}">{esc(label)}</button>'
    return f'<button name=intent value="{k}">{esc(label)}</button>'


def select(k,values,v=''):
    return f'<label>{NAMES.get(k,k.title())}<select name="{k}">'+''.join(
        f'<option value="{esc(o)}" {"selected" if o==v else ""}>{esc(o or "Any")}</option>' for o in values)+'</select></label>'


def field(k,v=''):
    if k in OPTIONS:
        return select(k,['']+OPTIONS[k],v)
    name=NAMES.get(k,('Min ' if k in ('damage','accuracy','quality','armour') else '')+k.title())
    return f'<label>{name}<input name="{k}" maxlength=64 value="{esc(v or (0 if v==0 else ""))}"></label>'


def tick(k,on=False):
    return f'<label>{NAMES.get(k,k.title())}<input type=checkbox name="{k}" value=yes {"checked" if on else ""}></label>'


def filters(view,q):
    keys='item bonus minimum price category source sort'.split()
    more=[k for k in search.TEXT+search.NUM if k not in keys and (k!='days' or view=='Weapons')]
    return (''.join(field(k,q.get(k,'')) for k in keys)+'<button>Search</button>'+
            (button('wider','Include targeted lookups') if view=='Find' else '')+
            '<details><summary>More filters</summary><div class=filters>'+
            ''.join(field(k,q.get(k,'')) for k in more)+'</div></details>')


def registration(owner,token,x,w,prefs):
    prior={k:w[k] for k in watch.PREFS} if w else None
    key=actions.ticket(owner,'watch',(x,prior))
    data=w or dict(fifteen=True)
    if not w:
        data.update(prefs)
    label='Watched · update' if w else 'Watch this auction'
    body=(field('maximum',data.get('maximum'))+field('committed',data.get('committed'))+
          select('purpose',watch.PURPOSES,data.get('purpose','unspecified'))+
          select('reported',['','previous bid','leading when checked'])+
          ''.join(tick(k,data.get(k)) for k in ('bid','fifteen','five','ceiling'))+
          '<label><input required type=checkbox name=confirm value=yes>Confirm watch and maximum</label>'+
          button('amend' if w else 'register','Save watch'))
    return ('<details><summary>'+label+'</summary>Reported position is optional and unverified. Blank amounts clear existing values. No bid is placed.'+
            form(token,body,key)+(form(token,button('unwatch','Remove watch'),key) if w else '')+'</details>')


def traits(x):
    return ' · '.join(esc(b['title'])+(f" {esc(b['value'])}%" if b.get('value') is not None else '')
                      for b in x.get('bonuses',[])) or 'No bonus recorded'


def attributes(x):
    return ' · '.join(k.title()+' '+esc(x[k]) for k in ('damage','accuracy','armour','quality') if x.get(k) is not None)


def card(owner,token,r,watched,prefs,now,compare=False):
    x,d,e=r['x'],r['d'],r['e']
    auction=x['source']=='auction'
    status=r['label']+(' · personal' if r['personal'] else '')+(' · resale' if r['resale'] else '')
    source='Auction House' if auction else 'Item Market' if x['source']=='market' else 'Bazaar'
    link='https://www.torn.com/'+('amarket.php' if auction else 'page.php?sid=ItemMarket')
    price=x['price']
    fair=e.get('fair')
    cost='No bids' if auction and not x.get('bids') else cash(price)
    relative=f" · {price/fair:.0%} of fair" if fair and price else ''
    text=(f'<article><small>{status} · {"targeted" if x.get("targeted") else "monitored"}</small>'
          f'<h2>{esc(x["name"])} · {esc(x.get("rarity") or "—")}</h2>{traits(x)}<br>{attributes(x)}'
          f'<p><strong>{source} {"bid" if auction else "ask"} · {cost}</strong>{relative}<br>'
          f'{convert(price).packs:.2f} DP equivalent · observed {age(max(0,now-x["stamp"]))} ago</p>')
    if auction:
        text+=f'<p>#{x["id"]} · ends in {age(max(0,x["ends"]-now))} · {stamp(x["ends"])}</p>'
    text+=f'Fair {cash(fair) if fair else "unsupported"} · {esc(e.get("confidence") or "unrated")} · liquidity {esc(e.get("liquidity") or "unknown")}'
    if r['issues']:
        text+='<p>'+esc(', '.join(r['issues']))+'</p>'
    if d.get('ceiling') is not None:
        text+=f'<p>Resale ceiling {cash(d["ceiling"])}'
        if e.get('supported') and d.get('roi') is not None:
            text+=f' · potential net {cash(d["profit"])} ({d["roi"]:.1f}%)'
        text+='</p>'
    if d.get('personal'):
        text+='<p>Setup · '+(cash(d['personal_limit']) if d.get('personal_limit') else 'uncapped research')+'</p>'
    for rule,cap in r['plans'][:4]:
        text+=f'<p>{esc(rule.get("role",rule["id"]))} · {rule["mode"]} · cap {cash(cap)} · target {cash(rule.get("target"))}</p>'
    text+=(f'<details><summary>Evidence · UID {x.get("uid") or "—"}</summary>'
           f'{stamp(x["stamp"])} · {esc(x.get("category"))} · seller {esc(x.get("seller") or "unavailable")}<br>'
           f'Range {cash(e.get("lower"))} – {cash(e.get("upper"))} · conservative gross {cash(e.get("gross"))}<br>'
           f'{e.get("matches",0)} comparables · '+esc(' · '.join(d.get('reasons',[])+e.get('rationale',[])))+
           ''.join('<p>'+esc(json.dumps(rule))+'</p>' for rule,_ in r['plans'])+'</details>')
    if x['source']!='bazaar':
        text+=f'<a rel=noreferrer href="{link}">Open {source} ↗</a>'
    if auction:
        text+=registration(owner,token,x,watched.get(x['id']),prefs)
    if not compare:
        text+=form(token,button('compare','Compare'),actions.ticket(owner,'compare',x))
    return text+'</article>'


def strategy_page(owner,token,s,f):
    plan=s.get('strategy',strategy.EMPTY)
    out='<p>Strategy and Setup are independent. Merge updates whole records by ID. Replace clears omitted entries and budget in Strategy only.</p>'
    if isinstance(f.get('preview'),dict):
        after=f['preview']
        out+=('<article>Preview · '+esc(f['mode'])+'<pre>'+esc(json.dumps(after,indent=2,ensure_ascii=False))+'</pre>'+
              form(token,'<label><input required type=checkbox name=confirm value=yes>Confirm this plan</label>'+
                   button('apply','Apply strategy'),actions.ticket(owner,'plan',(plan,after)))+'</article>')
    doc=esc(json.dumps(plan,ensure_ascii=False))
    legacy=esc(json.dumps({k:s[k] for k in ('owned','rules','budget','reminders','goal_pct') if k in s}))
    out+=(f'<textarea hidden id=strategy>{doc}</textarea><textarea hidden id=preferences>{legacy}</textarea>'+
        '<button data-download=strategy>Export strategy JSON</button><button data-download=preferences>Export Setup preferences</button>'+
        '<p>Paste version 1 JSON. Merge larger plans in small batches (up to 4,000 characters per preview, 8 KB encoded). Use separate IDs for specialist roles. No implied ownership or automatic bids.</p>'+
        form(token,f'<textarea name=document rows=12 maxlength=4000 required>{doc if len(doc)<=4000 else ''}</textarea>'+
             select('mode',['merge','replace'])+button('preview','Preview plan')))
    return out


def research(rows,days):
    models=defaultdict(list)
    bands=defaultdict(lambda:defaultdict(list))
    for x in rows:
        models[x['name']].append(x)
        if len(x['bonuses'])==1 and x['bonuses'][0].get('value') is not None and x.get('rarity') and all(
                x.get(k) is not None for k in ('damage','accuracy','quality')):
            b=x['bonuses'][0]
            key=(x['name'],x['rarity'],b['title'],*(int(x[k]//5)*5 for k in ('damage','accuracy','quality')))
            bands[key][int(b['value']//5)*5].append(x['price'])
    out=f'<h2>Completed sales · {len(rows)} in sampled {days} days</h2><small>Latest 25,000 sold records, up to 3,000 candidates. Descriptive ranges only. Live price and eligibility filters apply below.</small>'
    for name,sales in sorted(models.items(),key=lambda pair:-len(pair[1]))[:20]:
        prices=sorted(x['price'] for x in sales)
        mid=int(median(prices))
        values=defaultdict(list)
        for x in sales:
            for b in x['bonuses']:
                if b.get('value') is not None:
                    values[b['title']].append(b['value'])
        out+=f'<article><b>{esc(name)}</b> · {len(sales)} sales · {len(sales)/days:.2f}/day in sample<br>'
        out+=' · '.join(f'{esc(k)} {min(v)}–{max(v)}% (n={len(v)})' for k,v in list(values.items())[:12])
        out+=f'<br>Q1 to median {cash(prices[(len(prices)-1)//4])} – {cash(mid)} · {convert(mid).packs:.2f} DP · '+('thin sample' if len(sales)<5 else 'mixed comparables')+'<details><summary>Recent sales</summary>'
        out+=''.join(f'<p>{stamp(x["ended"])} · {cash(x["price"])} · {esc(x["rarity"])} · {traits(x)} · {attributes(x)}</p>' for x in sales[:5])+'</details></article>'
    out+='<h3>Matched bands</h3>Same model, rarity, single bonus and five-point stat bands. Differences do not establish a causal premium.'
    shown=0
    for key,groups in bands.items():
        supported=[f'{k}–&lt;{k+5}% · {cash(int(median(v)))} (n={len(v)})' for k,v in sorted(groups.items()) if len(v)>=5]
        if len(supported)>=2:
            out+='<p>'+esc(' · '.join(map(str,key)))+' · '+' / '.join(supported)+'</p>'
            shown+=1
            if shown==10:
                break
    return out+('' if shown else '<p>No two matched bands with five sales each.</p>')


async def movement(c):
    rows=await c.fetch("""SELECT l.status,l.data,l.first_seen,l.source,l.identity,l.changes,
        s.error FROM market_status l JOIN market_watch w USING(item_id)
        JOIN market_scan s USING(item_id,source) WHERE w.enabled AND l.status IN ('observed','no longer observed')
        ORDER BY last_seen DESC LIMIT 500""",timeout=2)
    out='<p>Up to 500 recent records · first seen is local. Disappearance or price movement cannot confirm a sale.</p>'
    for row in rows:
        x=json.loads(row['data'])
        history=json.loads(row['changes'])
        prev=next((h['data']['price'] for h in history if h.get('data') and h['data']['price']!=x['price']),None)
        note=row['status']
        if note=='observed' and prev and x['price']*100<=prev*95:
            note='Down ≥5% from '+cash(prev)
        elif note=='observed' and any('missing_uid' in h for h in history):
            note='Observed again'
        elif note=='observed' and not history:
            note='First observation'
        elif note=='observed':
            continue
        out+=f'<article>{esc(x["name"])} · {row["source"]} #{row["identity"]} · {note} · {cash(x["price"])} · first seen {stamp(row["first_seen"].timestamp())}'+(' · incomplete feed' if row['error'] else '')+'</article>'
    return out


async def render(c,owner,token,f,now):
    intent=f.get('intent')
    view=f['view']
    settings,_=await db.profile(c,owner)
    plan=settings.get('strategy',strategy.EMPTY)
    if view=='Strategy':
        return strategy_page(owner,token,settings,f)
    if view=='Changes':
        return await movement(c)
    watched={w['auction']:w for w in await watch.watches(c,owner)}
    prefs=settings.get('reminders',{})
    q=search.parse(f)
    if view=='Weapons':
        q.setdefault('category','weapon')
    extra=f.get('extra',[])
    if not isinstance(extra,list):
        extra=[]
    if f.get('batch'):
        extra=actions.read(owner,'batch',f['batch'])
    rows=await search.population(c,owner,now,extra)
    if view=='Saved':
        out='<p>Changes since last acknowledgement · up to 100 fresh monitored matches per search. Signals are drafts only. Disappearance from a filter cannot establish a sale.</p>'
        for name,s in settings.get('searches',{}).items():
            _,count,events,gone=await actions.changes(c,s,rows,now)
            key=actions.ticket(owner,'saved',name)
            out+=f'<article><b>{esc(name)}</b> · {count} matches · {len(events)} changes · {gone} outside snapshot<br>'
            out+=esc(json.dumps({k:v for k,v in s.items() if k!='seen'}))
            out+=form(token,button('rerun','Run search'),actions.ticket(owner,'query',s['query']))
            out+=form(token,button('acknowledge','Mark seen'),key)+form(token,button('convert','Preview as target'),key)+form(token,button('forget','Delete search'),key)+'</article>'
            found=[(r,events.get(r['x']['source']+'-'+str(r['x']['identity']))) for r in rows]
            out+='<div class=deck>'+''.join(card(owner,token,dict(r,label=note+' · '+r['label']),watched,prefs,now)
                for r,note in [(r,n) for r,n in found if n][:3])+'</div>'
        return out if settings.get('searches') else out+'Save a query in Find equipment.'
    if view=='Compare':
        selected=actions.compared(owner)
        out=form(token,button('clear','Clear comparison'))
        out+='<p>Up to four live selections · refreshed from monitored rows where possible. Scroll sideways for roles and owned equipment. No combat score.</p><div class=compare>'
        index={(r['x']['source'],r['x']['identity']):r for r in rows}
        for k,x in selected.items():
            if k in index and index[k]['x']['stamp']>=x['stamp']:
                out+=card(owner,token,index[k],watched,prefs,now,True)
            elif x.get('targeted') and (not x.get('ends') or x['ends']>now):
                out+=card(owner,token,search.analyse(x,{},settings,now),watched,prefs,now,True)
            else:
                out+='<article>'+esc(x['name'])+' · no longer in current sample</article>'
        for x in plan['owned']+list(settings.get('owned',{}).values()):
            out+='<article>Owned · '+esc(x.get('model',x.get('name')))+'<pre>'+esc(json.dumps(x,indent=2))+'</pre></article>'
        return out+'</div>'
    out='<p>Partial coverage · monitored Item Market asks and Auction House bids. Bazaar disabled pending permission. Bids can rise. Verify each listing manually.</p>'
    if view=='Today':
        active=[w for w in watched.values() if w['ends']>now and not w['complete']]
        out+='<details open><summary>Personal bids and watches · '+str(len(active))+'</summary>'
        for w in sorted(active,key=lambda w:not w['bid']):
            x=dict(w['data'],stamp=w['stamp'])
            out+=esc(x['name'])+(' · reported bid' if w['bid'] else ' · watching')+' · commitment '+cash(w['committed'])+' · ends '+stamp(w['ends'])
            if w['bid'] and '[Bid report] ' in (w.get('notes') or ''):
                out+=' · '+esc(w['notes'].split('[Bid report] ')[-1])
            out+=registration(owner,token,x,w,prefs)
        out+='</details>'
    out+=form(token,hidden('view',view)+filters(view,q))
    if view=='Find':
        if f.get('intent')=='wider':
            out+=f'<p>Additional sample · {len(extra)} observations before filters and duplicate removal. Empty sources may be unavailable or rate-limited.</p>'
        out+='<small>Targeted lookup samples up to two models by recent sales frequency plus a limited auction scan. No guarantee of current availability.</small>'
        out+='<details><summary>Save these results as a search</summary>'+form(token,
            field('title')+select('purpose',['','personal','resale','both'])+select('goal',['']+[x['id'] for x in plan['targets']])+
            'Future signals (off)'+''.join(tick(k) for k in ('new','limit','closing','drop'))+
            button('remember','Save search'),actions.ticket(owner,'query',q))+'</details>'
    if view=='Weapons':
        out+=research(await search.history(c,q,now),q.get('days',30))
    matches=[r for r in rows if search.accepts(r,q,now)]
    research_count=sum(r['research'] for r in matches)
    def keep(r):
        return dict(Today=not r['research'],Personal=r['personal'],Resale=r['resale'],Immediate=r['rank']==0,
                    Early=r['rank']==2,Near=r['rank']==1,Combined=r['personal'] and r['resale'],Review=r['research']).get(view,True)
    hits=sorted((r for r in matches if keep(r)),key=lambda r:search.order(r,q))
    if view=='Today':
        out+=form(token,f'{research_count} research only, including uncapped matches <button name=view value=Review>Manual review</button>')
    if view=='Today' and q.get('sort','priority')=='priority':
        first=[next((r for r in hits if r['rank']==rank),None) for rank in (0,1,2)]
        hits=[r for r in first if r]+[r for r in hits if r not in first]
    n=int(f.get('page',1))
    out+=f'<h2>{len(hits)} results · {sum(r["x"]["source"]=="auction" for r in hits)} auctions · {sum(bool(r["x"].get("targeted")) for r in hits)} targeted</h2>'
    out+='<div class=deck>'+''.join(card(owner,token,r,watched,prefs,now) for r in hits[(n-1)*9:n*9])+'</div>'
    inputs=hidden('view',view)+''.join(hidden(k,v) for k,v in q.items())
    if extra:
        inputs+=hidden('batch',f.get('batch') or actions.ticket(owner,'batch',extra))
    return out+form(token,inputs+''.join(f'<button name=page value="{i}">{label}</button>' for i,label in
                        ((n-1,'Previous'),(n+1,'Next')) if 0<(i-1)*9+1<=len(hits)))
