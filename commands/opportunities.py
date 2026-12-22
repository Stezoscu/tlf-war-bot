"""Private configuration and review. No automatic delivery."""
import time
from typing import Literal

import discord
from discord import app_commands as app

from commands.auction_watch import funding, safe
from commands.market import respond
from utils import opportunity_store as db
from utils.auction_queries import positive_id
from utils.auction_outcomes import stage
from utils.opportunity import DEFAULT, SLOTS, policy, preset


def configure(settings, action, name, slot, options):
    if action=='preset':
        for group, rows in preset().items():
            for key,row in rows.items():
                settings.setdefault(group,{}).setdefault(key,row)
        return
    if not name or not name.strip() or len(name)>80:
        raise ValueError('Use an exact equipment name up to 80 characters.')
    key=name.strip().casefold()
    group=settings.setdefault('rules' if action in ('rule','forget_rule') else 'owned',{})
    if action.startswith('forget'):
        if key not in group:
            raise ValueError('No such profile entry.')
        del group[key]
        return
    if slot not in SLOTS:
        raise ValueError('Choose a slot.')
    row=dict(name=name.strip(),slot=slot,priority=1)
    row.update({k:v for k,v in options.items() if v is not None})
    for k,v in row.items():
        if isinstance(v,str) and len(v)>80 or type(v) in (int,float) and v<0:
            raise ValueError('Use non-negative values and short names.')
    if 'uid' in row:
        row['uid']=positive_id(row['uid'])
    if action=='owned' and row.get('equipped'):
        for old in group.values():
            if old['slot']==slot:
                old['equipped']=False
    group[key]=row


@app.command(description='Private manual equipment profile. Rules replace previous entries by exact name.')
async def equipmentprofile(interaction:discord.Interaction,
        action:Literal['list','preset','owned','rule','forget_rule','forget_owned'],
        name:str=None,slot:Literal['body','head','hands','legs','feet','primary','secondary','melee']=None,
        uid:str=None,equipped:bool=None,priority:app.Range[int,1,100]=1,
        required:str=None,minimum:float=None,preferred:str=None,preferred_value:float=None,
        damage:float=None,accuracy:float=None,armour:float=None,quality:float=None,
        target:int=None,maximum:int=None,exception:bool=None,set_name:str=None,
        independent_head:bool=None,page:app.Range[int,1,80]=1):
    owner=interaction.user.id
    options=dict(uid=uid,equipped=equipped,priority=priority,required=required,minimum=minimum,
                 preferred=preferred,preferred_value=preferred_value,damage=damage,accuracy=accuracy,
                 armour=armour,quality=quality,target=target,maximum=maximum,exception=exception,
                 set_name=set_name,independent_head=independent_head)
    async def render(c):
        if action!='list':
            await db.edit(c,owner,lambda s:configure(s,action,name,slot,options))
            return 'Profile updated. Results refresh on the next scan.'
        settings,_=await db.profile(c,owner)
        lines=[k+' · '+safe(' · '.join(f'{a}={b}' for a,b in r.items()))
               for k in ('owned','rules') for r in settings.get(k,{}).values()]
        return '\n'.join(lines[2*page-2:2*page]) or 'No entries here. Use preset or add a rule.'
    await respond(interaction,render)


@app.command(description='Review or tighten private resale assumptions. Available is a manual limit.')
async def tradingpolicy(interaction:discord.Interaction, capital:int=None, exposure:int=None,
                        limit:int=None, profit:int=None, roi:int=None, cost:int=None,
                        available:int=None, reset:bool=False):
    owner=interaction.user.id
    args=locals().copy()
    def change(s):
        values={} if reset else s.get('policy',{})
        values.update({k:v for k,v in args.items() if k in DEFAULT and v is not None})
        s['policy']=policy(values)
    async def render(c):
        if reset or any(args.get(k) is not None for k in DEFAULT):
            await db.edit(c,owner,change)
        s,_=await db.profile(c,owner)
        return 'Private T$ limits · ROI and exposure in % · None means unknown\n'+' · '.join(
            f'{k}={v}' for k,v in policy(s.get('policy',{})).items())
    await respond(interaction,render)


def describe(d,now=None):
    x,e=d['item'],d['evidence']
    auction=x['source']=='auction'
    traits=', '.join(f"{safe(b['title'])} {b.get('value')}" for b in x.get('bonuses') or [])
    stats=' '.join(f'{k} {x[k]}' for k in ('damage','accuracy','armour','quality') if x.get(k) is not None)
    lines=[f"#{d.get('id','-')} {d['kind']} · {safe(x['name'])} · UID {x.get('uid')} · {x.get('rarity')}",
           traits[:200]+' '+stats,
           f"{x['source']} #{x['identity']} · published <t:{x['stamp']}:R> · cached " +
           ('bid ' if auction else 'ask ')+funding(x['price']),
           f"Fair {e['fair']} · {e['confidence']} / {e['liquidity']} · {e['matches']} sales",
           f"Capital {funding(d['capital'])} · {d['exposure']:.2f}% exposure"]
    lines.insert(1,stage(d,now if now is not None else d['evaluated'])+(f" · recorded end <t:{x['ends']}:R> · personal cap {d.get('personal_limit')}" if auction else ''))
    if d['profit'] is not None:
        lines += [f"Gross {e['gross']:,} · fee {d['fees']:,} · net {e['net']:,} T$",
                  f"Conditional at observed price {d['profit']:+,} T$ · {d['roi'] or 0:+.2f}% · resale ceiling {d['ceiling']}"]
    lines.append(' · '.join(d['reasons']))
    if d['policy']['available'] is None:
        lines.append('Actual available funds unknown.')
    else:
        lines.append(f"Recorded/manual cap ${d['policy']['available']:,} · actual funds unknown.")
    lines.append('Winning price may rise. <https://www.torn.com/amarket.php>' if auction
                 else 'Availability unconfirmed. <https://www.torn.com/page.php?sid=ItemMarket>')
    return '\n'.join(lines)


@app.command(description='Review recently observed equipment and private opportunity reasons.')
async def opportunities(interaction:discord.Interaction,
        strategy:Literal['eligible','personal','resale','both','manual','ineligible','all','coverage','early','actionable']='eligible',
        page:app.Range[int,1,1500]=1, evaluation:str=None):
    async def render(c):
        rows,n=await db.current(c,interaction.user.id,int(time.time()))
        if strategy=='coverage':
            return (f'{len(rows)} current evaluations / {n} observations (1500 population limit). '
                    'Limited to shared watches. See /marketstatus for scans and incomplete feeds.')
        if evaluation:
            key=positive_id(evaluation)
            return next((describe(r,int(time.time())) for r in rows if r['id']==key),'No current evaluation with that ID.')
        now=int(time.time())
        matches=[r for r in rows if (strategy=='early' and stage(r,now)=='early watch') or
                 (strategy=='actionable' and stage(r,now) in ('immediate ask','near close')) or strategy=='all' or r['kind']==strategy or
                 (strategy=='eligible' and stage(r,now) in ('immediate ask','near close')) or
                 (strategy in ('personal','resale','manual') and r[strategy])]
        if page>len(matches):
            return 'No current result here. Check coverage or try again after the next scan.'
        return f'{page}/{len(matches)} · cached evidence\n'+describe(matches[page-1],now)
    await respond(interaction,render)


COMMANDS=(equipmentprofile,tradingpolicy,opportunities)
