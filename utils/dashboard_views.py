"""Bounded server-rendered views. Every private query uses the session owner."""
import re
import hashlib
import base64
import time
from datetime import datetime, timezone
from html import escape

from commands import auction_watch, ledger, valuation, opportunities
from utils import auction_queries as history, auction_watch as watches, trading_ledger as trades
from utils import opportunity_store as db, planning, portfolio, auction_outcomes, opportunity_alerts
from utils.opportunity import policy, resale_ceiling, issues
from utils.valuation_queries import resolve
from utils import bazaar, marketplace
from utils.market_queries import coverage, feed_health

VIEWS = 'Overview Value History Market Personal Resale Immediate Early Near Combined Review Watches Portfolio Ledger Performance Capital Vanguard Monitoring Outcomes Preferences Decisions Health Setup Today Armour Find Compare Saved Strategy Weapons Changes'.split()
GROUPS={
    'Marketplace':'Find Compare Saved Strategy Weapons Changes',
    'Day and auctions':'Today Watches Early Near Outcomes',
    'Research':'Value History Market Overview',
    'Acquisition':'Armour Vanguard Personal Setup',
    'Trading':'Portfolio Ledger Performance Capital',
    'Opportunities':'Immediate Resale Combined Review',
    'Monitoring':'Monitoring Decisions Preferences Health',
}
LABELS={'Find':'Find equipment','Weapons':'Weapon prices','Saved':'Saved searches','Watches':'Find & watch','Armour':'Armour prices','Vanguard':'My goals','Review':'Manual review',
        'Personal':'Upgrades','Health':'Feed health','Near':'Ending soon','Immediate':'Available asks'}
HELP={
    'Value':'Choose UID for an individual piece. Manual mode uses the item ID and exact bonus stats. Confidence describes the valuation evidence. Liquidity reflects comparable sales activity.',
    'Portfolio':'Costs include acquisition expenses. Unrealised results and potential net proceeds do not increase your recorded cash.',
    'Ledger':'Use UID for the individual piece. A position is the ledger number assigned after purchase. Confirm only transactions you made.',
    'Early':'An early bid is not a purchase price. Check remaining time and your limit before bidding.',
    'Setup':'Target is your preferred price. Maximum is a personal cap. Required bonuses filter matches. Preferred bonuses only add context.',
    'Armour':'Choose a slot to compare three sets. The lower quartile is the 25th percentile of recorded prices. DP means Donator Packs. Use Setup for a new rule or edit an existing target below.',
    'Vanguard':'Current armour comes from Setup. A manual allocation uses positive realised resale profits only.',
    'Personal':'An uncapped rule can match expensive pieces. Add a personal budget in Setup before acting.',
}
SCRIPT = marketplace.SCRIPT+"""addEventListener('submit',e=>{
if(e.submitter?.value!=='export')document.querySelector('progress').hidden=false
});addEventListener('pageshow',()=>document.querySelector('progress').hidden=true)"""
SCRIPT_HASH=base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
CSS = """
*{box-sizing:border-box}body{background:#0b1520;color:#e6eff8;font:16px/1.55 system-ui;margin:auto;max-width:1220px;padding:1rem}
header,nav,.filters{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center}
header{justify-content:space-between;color:#70e6bf;letter-spacing:.08em;margin-bottom:1em}
article,details{background:#152536;padding:1rem;margin:.7rem 0;border-radius:.65rem;border-left:3px solid #477490;white-space:pre-line;overflow-wrap:anywhere}
button,input,select{font:inherit;border-radius:.4rem;border:1px solid #38546c;padding:.5rem;color:inherit;background:#102132;max-width:100%}
button,summary{cursor:pointer}button:hover,.active,button:focus{background:#80f1d0;color:#082130}
small,a{color:#98c8de}input{width:12rem}label{display:grid;font-size:.9rem}
h1{font-size:1.6rem;margin-bottom:0}nav button{font-size:.9rem}a{margin-right:1em}
.groups{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:1rem}section{min-width:0}
progress{width:100%;accent-color:#80f1d0}progress[hidden]{display:none}
label{max-width:100%;min-width:0}input{min-width:0}input[type=checkbox]{width:24px;height:24px}
header,form{min-width:0}summary{padding:.35rem}button{min-height:44px}header a{font-size:.8rem}
nav{padding:.4rem 0}nav button{flex:auto}
@media(max-width:600px){nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}body{padding:.6rem}label,input{width:100%}}
"""


def clean(text):
    def date(m):
        return datetime.fromtimestamp(int(m[1]),timezone.utc).strftime('%d %b %Y %H:%M UTC')
    content=escape(re.sub(r'<t:(\d{1,10})(?::\w)?>',date,str(text)))
    return re.sub(r'\*\*([A-Za-z ]+)\*\*',r'<strong>\1</strong>',content)


def field(name,value=''):
    return f'<label>{name.replace("_"," ").title()}<input name="{name}" value="{escape(str(value))}" maxlength=120></label>'


def filters(view,f):
    if view=='Armour':
        options=''.join(f'<option value="{slot}" {"selected" if f.get("slot")==slot else ""}>{slot.title()}</option>'
                        for slot in ('head','body','hands','legs','feet'))
        selected='selected' if f.get('group')=='alternatives' else ''
        return (f'<label>Armour slot<select name=slot>{options}</select></label>'
                '<label>Sets<select name=group><option value=targets>Vanguard, Delta, Marauder</option>'
                f'<option value=alternatives {selected}>Assault, Dune, Riot</option></select></label><button>Compare</button>')
    names = {'History':'item uid bonus rarity days','Value':'identifier rarity bonus value second second_value damage accuracy armour quality',
             'Vanguard':'slot','Market':'item','Ledger':'item','Health':'item'}
    if view not in names and view not in VIEWS[4:11]:
        return ''
    fields = ''
    if view=='Value':
        fields = '<select name=source>'+''.join(f'<option {"selected" if x==f.get("source") else ""}>{x}</option>'
                  for x in ('uid','historical','market','auction','manual'))+'</select>'
    fields += ''.join(field(k,f.get(k,'')) for k in names.get(view,'item').split())
    return fields+'<button>Apply</button>'


async def report(c,owner,view,f,now):
    item = f.get('item','').strip()
    def matches(x):
        return not item or item.casefold() in x['name'].casefold() or item in (str(x.get('item_id')),str(x.get('uid')))
    if view=='Today':
        from utils.daily import brief
        return await brief(c,owner,now)
    if view in ('Overview','Health'):
        state = await c.fetchrow("""SELECT (SELECT max(version) FROM market_schema_version) AS version,
            (SELECT processed FROM auction_index_state LIMIT 1) AS processed,
            (SELECT failures FROM auction_live_state WHERE stream='primary') AS failures""")
        rows = await c.fetch("""SELECT item_id,source,stamp,pages,error FROM market_scan JOIN market_watch USING(item_id)
                         WHERE enabled ORDER BY item_id,source LIMIT 100""")
        lines = [f"Schema {state['version']} · indexed {state['processed']} · primary failures {state['failures']}",
                 f"{len(rows)//2} watches · {sum(not r['error'] for r in rows)}/{len(rows)} scans complete · silent monitoring"]
        for source in ('market','auction'):
            lines.append(feed_health(await coverage(c,source)))
        if view=='Overview':
            return lines+['Configure private preferences in Setup. Start with Market for observed listings or History for sold prices. Personal and Resale show current matches. All trades are manual.']
        return lines+[f"Item {r['item_id']} {r['source']} · {r['pages']} pages · {now-r['stamp'] if r['stamp'] else '?'}s old · {r['error'] or 'complete'}"
                      for r in rows if not item or str(r['item_id'])==item]
    if view=='History':
        filters = history.Filters(item=item or None,uid=f.get('uid') or None,bonus=f.get('bonus') or None,
                                  rarity=f.get('rarity') or None,days=int(f.get('days') or 90))
        rows = await history.find_sales(c,filters,100)
        return [f"#{r['id']} {r['name']} · UID {r['uid']} · ${r['price']:,} · <t:{r['ended']}:f> · {', '.join(r['bonuses'])}" for r in rows]
    if view=='Value':
        if not f.get('identifier'):
            return ['Choose the source and identifier. Manual mode uses the item ID, rarity, bonus and value plus applicable stats.']
        source = f.get('source','uid')
        manual = None
        if source=='manual':
            def number(k):
                return float(f[k]) if f.get(k) else None
            manual = valuation.manual_input(f.get('rarity'),f.get('bonus'),number('value'),f.get('second') or None,
                     *[number(k) for k in ('second_value','damage','accuracy','armour','quality')])
        v = await resolve(c,source,f['identifier'],manual)
        settings,_ = await db.profile(c,owner)
        await db.apply_balance(c,owner,settings)
        if v.target.get('source')=='auction' and v.target.get('ends',0)>now:
            f['live_pick']=v.target
        assessment = v.assess()
        ceiling = 'No supported purchase ceiling'
        if assessment.eligible and not v.unreliable_source and source!='historical':
            ceiling = f"Recorded resale ceiling ${resale_ceiling(settings['policy'],assessment.net):,} · verify actual cash"
        return [valuation.render(v,True,True),ceiling]
    if view=='Market':
        official = await db.observations(c)
        extra = await bazaar.report(c,owner,now,official,matches)
        return extra+[f"{x['name']} · UID {x.get('uid')} · {x['source']} #{x['identity']} · cached {'ask' if x['source']=='market' else 'bid'} ${x['price']:,} · {now-x['stamp']}s old · {', '.join(issues(x,now)) or 'fresh'}"
                      for x in official.values() if matches(x)]
    if view in VIEWS[4:11]:
        decisions,_ = await db.current(c,owner,now)
        def selected(d):
            return {'Personal':d['personal'],'Resale':d['resale'],'Review':d['manual'],
                    'Combined':d['kind']=='both'}.get(view,auction_outcomes.stage(d,now)==
                     {'Immediate':'immediate ask','Early':'early watch','Near':'near close'}.get(view))
        return [opportunities.describe(d,now) for d in decisions if selected(d) and matches(d['item'])]
    if view=='Watches':
        return [auction_watch.line(w,now) for w in await watches.watches(c,owner)]
    if view=='Portfolio':
        return await portfolio.inventory(c,owner,now,int(f.get('page',1)))
    if view=='Armour':
        from utils.armour_evidence import evidence
        return await evidence(c,owner,f.get('slot') or 'head',now,f.get('group')=='alternatives')
    if view=='Vanguard':
        return await planning.plan(c,owner,now,f.get('slot') or None)
    settings,rev = await db.profile(c,owner)
    scope = owner if rev else 0
    if view=='Setup':
        from utils.onboarding import checklist
        return checklist(settings)
    if view=='Monitoring':
        from utils.daily import shortlist
        current,_=await db.current(c,owner,now)
        return [shortlist(current,now),await opportunity_alerts.weekly(c,scope,now)]
    if view=='Outcomes':
        results = await auction_outcomes.review(c,scope,now)
        return [auction_outcomes.summary(results),await auction_outcomes.review(c,scope,now,forward=True),
                *(auction_outcomes.examples(results,i) for i in range(1,1+(len(results)+2)//3))]
    if view=='Preferences':
        return [f'{k} · {v}' for k,v in opportunity_alerts.preferences(settings.get('alerts',{})).items()]
    if view=='Decisions':
        rows = await c.fetch("""SELECT evaluation,decided,outcome,delivery FROM opportunity_alert
                            WHERE owner_id=$1 ORDER BY decided DESC LIMIT 100""",scope)
        return [f"#{r['evaluation']} <t:{r['decided']}:f> · {r['outcome']} · {r['delivery']}" for r in rows]
    capital = policy(settings.get('policy',{}))['capital']
    if view=='Capital':
        return [ledger.summary(await trades.balance(c,owner,capital,now),True)]
    rows = await trades.positions(c,owner)
    if view=='Performance':
        return planning.results(rows,now,capital)[1]
    return [ledger.position_line(r,now,True) for r in rows if matches(r['buy'])]


async def page(c,owner,csrf,f,message=''):
    from utils.dashboard_actions import forms
    if f.get('intent') in ('rerun','preview','convert','compare','clear'):
        try:
            f,message=await marketplace.actions.run(c,owner,dict(f,action=f['intent']),int(time.time()))
        except ValueError as exc:
            message='No change. '+str(exc)
            f={'view':'Strategy' if f['intent'] in ('preview','convert') else 'Find'}
    view = f.get('view','Overview')
    n = int(f.get('page','1'))
    if view not in VIEWS or not 1<=n<=500:
        raise ValueError('Invalid page')
    token = f'<input type=hidden name=csrf value="{escape(csrf)}">'
    selected = f'<input type=hidden name=view value="{view}">'
    def button(x):
        return f'<button name=view value="{x}" class="{"active" if x==view else ""}">{escape(LABELS.get(x,x))}</button>'
    nav=''.join(f'<section><strong>{name}</strong><nav>'+''.join(button(x) for x in names.split())+'</nav></section>'
                for name,names in GROUPS.items())
    quick=''.join(button(x) for x in ('Today','Find','Compare','Saved','Strategy','Watches','Value','Armour','Portfolio','Ledger','Immediate','Setup'))
    help_text=f'<p>{escape(HELP[view])}</p>' if view in HELP else ''
    try:
        lines = [] if view in marketplace.VIEWS and view!='Today' else await report(c,owner,view,f,int(time.time()))
    except ValueError:
        lines = ['Check the item, positive ID and numeric filters. For manual valuations include rarity and a bonus with its value. Some IDs lack retained evidence.']
    if view=='Market' and lines and lines[0]==bazaar.PENDING:
        # Keep all ten slots and the empty-search hint for official listings.
        help_text += '<p>'+escape(lines.pop(0))+'</p>'
    if not lines:
        lines = [{'Watches':'Search above and tap Watch this auction. Maximum is optional and never places a bid.',
                  'Ledger':'Record a purchase first. Use the resulting position number when recording a sale.',
                  'History':'No confirmed sales found. Try fewer filters or more days.',
                  'Market':'No observations match. Search by name, item ID or UID.',
                  'Personal':'No current matches. Check your profile and publication freshness.'}.get(view,
                  'No matching records. Review Health for gaps or try broader filters.')]
    more = len(lines)>n*10
    if view=='Portfolio':
        more = any(l.startswith('Open ') and int(l.split()[1])>n*4 for l in lines)
    else:
        lines = lines[(n-1)*10:n*10]
    if not lines:
        lines = ['Nothing matched. Try a different filter or check Health for source coverage.']
    cards = ''.join(f'<article>{clean(line)}</article>' for line in lines)
    controls = filters(view,f)
    if view=='History':
        controls += '<button name=action value=save>Save filters</button><button name=action value=load>Load saved</button>'
    tools = forms(view,token,field)
    if view=='Watches':
        finder=(f'<form class=filters method=post>{token}{selected}<input type=hidden name=action value=find>'
                +''.join(field(k) for k in ('seller','item','bonus','percentage','uid','auction'))+
                '<button>Search active auctions</button></form>')
        tips=('<p>Enter any one filter. Use an exact seller name, item name or equipment UID. '
              'Percentage needs a bonus name. For extra coverage use the exact equipment name. '
              'Circulation is an item count. It cannot identify an auction. Use /remindertest in Discord to check DMs.</p>')
        results=f.get('results')
        if isinstance(results,tuple):
            finder+='<p>'+clean(results[0])+'</p>'
            for x,s in results[1].values():
                finder+=await marketplace.pick(c,owner,token,dict(x,stamp=s))
        tools=tips+finder+tools
    notice = '<article>'+clean(message)+'</article>' if message else ''
    paging = ''.join(f'<button name=page value={num}>{label}</button>' for num,label in
                      [(n-1,'Previous'),(n+1,'Next')] if num>=1 and (num<n or more))
    if view in marketplace.VIEWS:
        controls=paging=tools=''
        diagnostics='<details><summary>Daily brief and system health</summary>'+cards+'</details>' if view=='Today' else ''
        try:
            cards=await marketplace.render(c,owner,token,f,int(time.time()))+diagnostics
        except ValueError as exc:
            cards='<article>'+escape(str(exc))+'</article>'+diagnostics
    if view=='Value' and isinstance(f.get('live_pick'),dict):
        cards+=await marketplace.pick(c,owner,token,f['live_pick'])
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
    <title>{view} · Torn Market Intelligence</title><style>{CSS}{marketplace.CSS}</style>
    <header>TORN / MARKET INTELLIGENCE <a rel=noreferrer href="https://www.torn.com/amarket.php">Auction House ↗</a><a rel=noreferrer href="https://www.torn.com/page.php?sid=ItemMarket">Item Market ↗</a><form method=post>{token}<button name=view value=logout>Sign out</button></form></header>
    <details><summary>Browse sections · {view}</summary><form method=post>{token}<div class=groups>{nav}</div></form></details>
    <form method=post class=filters>{token}{quick}</form>
    <progress hidden aria-label="Loading private report"></progress><script>{SCRIPT}</script>
    <main><h1>{escape(LABELS.get(view,view))} · {n}</h1>{help_text}<small>History and decisions show up to 100 rows. Private · cached prices may change · verify availability manually · silent alerts</small>
    <form method=post>{token}{selected}<div class=filters>{controls} {paging}</div></form>
    {notice}{tools}{cards}</main><a rel=noreferrer href="https://www.torn.com/amarket.php">Auction House</a>
    <a rel=noreferrer href="https://www.torn.com/page.php?sid=ItemMarket">Item Market</a></html>"""
