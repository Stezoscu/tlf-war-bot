"""Silent review and private preferences. No activation command."""
import time
import json
from typing import Literal

import discord
from discord import app_commands as app

from commands.market import respond
from commands.opportunities import describe
from utils import opportunity_store as db
from utils.opportunity_alerts import preferences, report, weekly
from utils.auction_outcomes import review, summary, examples, stage


def sender(bot):
    async def send(owner,alerts):
        user=bot.get_user(owner) or await bot.fetch_user(owner)
        text='\n\n'.join(describe(a) for a in alerts)
        await user.send(text[:1950],allowed_mentions=discord.AllowedMentions.none())
    return send


async def example(c,rows):
    hit=next((r for r in rows if r['outcome']=='would send' and stage(json.loads(r['result']),r['decided']) in ('near close','immediate ask')),None)
    if not hit:
        return 'No would-send example yet.'
    d=json.loads(hit['result'])
    x=d['item']
    text='Historical preview only · availability unknown\n'+describe(d)
    if x['source']=='auction':
        return text+'\nSee outcomes for verified auction closes.'
    if x.get('uid'):
        sale=await c.fetchrow("""
            SELECT price,ended FROM auction_facts WHERE sold AND uid=$1 AND item_id=$2 AND ended>$3
            ORDER BY ended,id LIMIT 1
        """,x['uid'],x['item_id'],hit['decided'],timeout=2)
        text+=f"\nSubsequent UID sale ${sale['price']:,} · ownership unknown." if sale else '\nNo later UID sale observed.'
    return text


@app.command(description='Review silent alert decisions and configure private preferences. Delivery is disabled.')
async def opportunityalerts(interaction:discord.Interaction,
        action:Literal['report','week','example','outcomes','validation','settings','update','reset']='report',
        personal:bool=None,resale:bool=None,both:bool=None,profit:int=None,roi:int=None,
        maximum:int=None,matches:int=None,minutes:int=None,quiet_start:int=None,
        quiet_end:int=None,digest:bool=None,equipment:str=None,destination:Literal['private','off']=None, page:app.Range[int,1,1667]=1):
    owner=interaction.user.id
    args=locals().copy()
    def change(s):
        old=s.get('alerts',{})
        if equipment and len(equipment)>80:
            raise ValueError('Use an exact item name up to 80 characters.')
        changes={k:args[k] for k in preferences({}) if args[k] is not None}
        s['alerts']=preferences({} if action=='reset' else {**old,**changes})
    async def render(c):
        if action in ('update','reset'):
            await db.edit(c,owner,change)
        s,rev=await db.profile(c,owner)
        if action in ('update','reset','settings'):
            return 'Silent only · UTC hours · DM only if approved\n'+ ' · '.join(
                f'{k}={v}' for k,v in preferences(s.get('alerts',{})).items())
        prefix='Private profile\n' if rev else 'Public baseline without a profile\n'
        if action=='week':
            return prefix+await weekly(c,owner if rev else 0,int(time.time()))
        if action=='validation':
            return prefix+await review(c,owner if rev else 0,int(time.time()),forward=True)
        if action!='example':
            outcomes=await review(c,owner if rev else 0,int(time.time()))
            if action=='outcomes':
                return prefix+examples(outcomes,page)
        rows=await c.fetch("""
            SELECT a.outcome,a.result,a.decided,(o.result->>'rechecks')::bigint AS rechecks
            FROM opportunity_alert a LEFT JOIN opportunity o ON o.id=a.evaluation
            WHERE a.owner_id=$1 AND a.decided>=$2 ORDER BY a.decided DESC LIMIT 5000
        """,owner if rev else 0,int(time.time())-604800,timeout=4)
        return prefix+(await example(c,rows) if action=='example' else summary(outcomes)+'\n'+report(rows))
    await respond(interaction,render)
