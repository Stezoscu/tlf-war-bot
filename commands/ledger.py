"""Private self-reported ledger commands. No automatic acquisitions or sales."""
import io
import json
import time

import discord
from discord import app_commands as app
from typing import Literal

from commands.auction_watch import funding, safe
from utils import trading_ledger as ledger
from utils.auction_analysis import connection
from utils.auction_queries import positive_id
from utils.equipment_history import equipment_history
from utils.opportunity import policy
from utils.opportunity_store import profile
from utils.valuation_queries import resolve


def dollars(amount,gbp):
    return ('−' if amount<0 else '')+funding(abs(amount),gbp)


def summary(t,gbp,target=None):
    fmt=lambda n:dollars(n,gbp)
    if target:
        earned=max(0,t['realised'])
        return (f"Vanguard goal {fmt(target)} · realised resale gains after losses {fmt(earned)} "
                f"({earned*100/target:.2f}%). No unrealised value. Funds may already be spent.")
    lines=[f"Recorded trading capital {fmt(t['capital'])} · actual Torn balance unknown",
           f"Open resale {fmt(t['stock'])} · personal holdings {fmt(t['personal'])} separate",
           f"Reported unlinked auction commitments {fmt(t['committed'])} · {t['unknown']} amounts unknown",
           f"Recorded headroom {fmt(t['available'])} · gains excluded, losses deducted",
           f"Closed resale positions {t['closed']} · gains {fmt(t['gains'])} · losses {fmt(t['losses'])}",
           f"Realised net {fmt(t['realised'])} · cumulative purchases / capital {t['turnover']:.2f}×"]
    if t['median_days'] is not None:
        lines.append(f"Median closed hold {t['median_days']:.1f}d")
    lines+= [f"{safe(k)[:60]} · {fmt(v)} ({v*100/t['stock']:.1f}%)" for k,v in t['opened'].most_common(8)]
    lines.append('Clear expired bid reports after checking the outcome. Personal positions excluded from returns.')
    return '\n'.join(lines)


def position_line(r,now,gbp):
    b=r['buy']
    t=ledger.totals(r,now)
    state='void' if r.get('void') else 'sold' if 'sale' in r else 'open'
    line=(f"#{r['id']} {safe(b['name'])[:80]} UID {b['uid']} · {state} {b['purpose']} · "
          f"{t['held_days']:.1f}d · cost {funding(t['cost'],gbp)}")
    if state=='sold':
        line+=f" · net proceeds ${t['net']:,} · realised {dollars(t['realised'],gbp)} ({t['return_pct']:+.2f}%)"
    return line


async def detail(c,r,now,gbp):
    b=r['buy']
    lines=[position_line(r,now,gbp),f"Bought <t:{b['at']}:f> · {safe(b['source'])} · acquisition costs ${b.get('costs',0):,}",
           f"Recorded rate ${b['dollars_per_dp']:,}/DP · £{b['gbp_per_25']}/25. Display conversions use current rates.",
           safe(b.get('bonuses',''))[:120]+' '+safe(b.get('attributes',''))[:120]]
    if r['listings']:
        lines.append('Latest asks · '+' / '.join(f"${x['price']:,} <t:{x['at']}:d> {safe(x['source'])[:30]}"
                                                for x in r['listings'][-4:]))
    if 'sale' in r:
        s=r['sale']
        lines.append(f"Sold ${s['price']:,} <t:{s['at']}:f> · fees ${s.get('fees',0):,} · costs ${s.get('costs',0):,}")
    else:
        try:
            h=await equipment_history(c,b['uid'])
            lines.append(f'{len(h.events)} retained observations · /weaponhistory for timeline')
            sale=next((e for e in reversed(h.events) if e['kind']=='sale' and e['at']>b['at']
                       and b.get('item_id') and e['data']['item_id']==b['item_id']),None)
            if sale and not h.conflict:
                lines.append(f"Later UID auction #{sale['identity']} ${sale['data']['price']:,} · verify manually, no sale recorded.")
            v=await resolve(c,'uid',str(b['uid']))
            if v.value and not h.conflict and (v.target.get('item_id')==b.get('item_id') if b.get('item_id')
                    else (v.target.get('name') or '').casefold()==b['name'].casefold()):
                a=v.assess()
                lines.append(f"Unrealised fair {funding(v.value,gbp)} · gross resale {a.gross} · net {a.net} T$")
            else:
                lines.append('Current valuation unsupported or identity uncertain.')
        except Exception:
            lines.append('Market evidence unavailable.')
    lines.append(safe(b.get('notes','')))
    return '\n'.join(lines)


async def history(c,owner,key,page):
    rows=await c.fetch("""
        SELECT r.changed,r.action,r.snapshot FROM trade_revision r
        JOIN trade_position p ON p.id=r.position WHERE p.owner_id=$1 AND p.id=$2
        ORDER BY r.id DESC LIMIT 3 OFFSET $3
    """,owner,key,(page-1)*3)
    lines=[]
    for r in rows:
        x=json.loads(r['snapshot'])
        lines.append(f"{r['changed']:%Y-%m-%d %H:%M} UTC · {r['action']} · buy ${x['buy']['price']:,} "
                     f"· costs {x['buy'].get('costs',0)} · sale {x.get('sale',{}).get('price','—')} "
                     f"· listings {len(x['listings'])} · last ask {x['listings'][-1]['price'] if x['listings'] else '—'}")
    return '\n'.join(lines) or 'No matching history.'


@app.command(name='ledger',description='Private manual trading ledger. No automatic trades or balance access.')
@app.describe(date='ISO date or date and time. UTC unless offset provided. Defaults to now.',
              position='Ledger entry ID', price='Actual price in whole Torn dollars',
              costs='Additional transaction costs excluding selling fees', fees='Actual selling fees in T$',
              watch='Your auction watch ID', evaluation='Matching opportunity ID',
              confirm='Required for sales, sale corrections, reopening or voiding',
              goal='Optional Vanguard goal in Torn dollars for the progress report')
async def ledger_command(interaction:discord.Interaction,
        action:Literal['buy','listing','sell','correct_buy','correct_listing','correct_sale','reopen','void',
                       'inventory','open','show','history','performance','capital','export','vanguard'],
        position:str=None,uid:str=None,name:str=None,item_id:str=None,category:str=None,
        purpose:Literal['personal','resale']=None,source:str=None,date:str=None,price:int=None,
        costs:int=None,fees:int=None,bonuses:str=None,attributes:str=None,notes:str=None,
        watch:str=None,evaluation:str=None,confirm:bool=False,gbp:bool=False,
        page:app.Range[int,1,1000]=1,goal:int=None):
    await interaction.response.defer(ephemeral=True)
    owner=interaction.user.id
    now=int(time.time())
    files=[]
    try:
        key=positive_id(position) if position else None
        async with connection(interaction.client.pool) as c:
            if action in ('buy','listing','sell','correct_buy','correct_listing','correct_sale','reopen','void'):
                values=dict(name=name,category=category,purpose=purpose,source=source,price=price,
                            costs=costs,fees=fees,bonuses=bonuses,attributes=attributes,notes=notes)
                for k,v in [('uid',uid),('item_id',item_id),('watch',watch),('evaluation',evaluation)]:
                    if v is not None:
                        values[k]=positive_id(v)
                if date:
                    values['at']=ledger.timestamp(date,now)
                key=await ledger.change(c,owner,action,key,values,now,confirm)
                text=f'Manual {action} recorded for position #{key}. Use show or history to review.'
            elif action in ('performance','capital','vanguard'):
                settings,_=await profile(c,owner)
                capital=policy(settings.get('policy',{}))['capital']
                t=await ledger.balance(c,owner,capital,now)
                if action=='vanguard' and (not goal or goal<1):
                    raise ValueError('Provide your positive Vanguard goal in T$.')
                text=summary(t,gbp,goal if action=='vanguard' else None)
            elif action=='history':
                text=await history(c,owner,key,page)
            else:
                rows=await ledger.positions(c,owner)
                if action=='export':
                    chunk=rows[(page-1)*500:page*500]
                    files.append(discord.File(io.BytesIO(ledger.export(chunk,now)),'ledger.csv'))
                    text=f'{len(chunk)} private records · UTC seconds · recorded conversion rates.'
                elif action=='show':
                    r=next((r for r in rows if r['id']==key),None)
                    if not r:
                        raise ValueError('Position not found.')
                    text=await detail(c,r,now,gbp)
                else:
                    rows=[r for r in rows if not r.get('void') and 'sale' not in r and
                          (action=='inventory' or r['buy']['purpose']=='resale')]
                    text='\n'.join(position_line(r,now,gbp) for r in rows[4*page-4:4*page]) or 'No open positions here.'
    except ValueError as exc:
        text=str(exc)
    except Exception:
        text='Ledger unavailable. Review history before retrying.'
    await interaction.followup.send(text[:1950],ephemeral=True,files=files,allowed_mentions=discord.AllowedMentions.none())
