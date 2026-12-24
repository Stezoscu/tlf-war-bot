"""Ephemeral discovery with dashboard filter parity via optional key=value refinements."""
import shlex
import time

import discord
from discord import app_commands as app

from commands.market import respond
from utils import discovery
from utils.marketplace import cash


@app.command(description='Find equipment across monitored sources by bonus, model or attributes.')
@app.describe(filters='Space-separated filters e.g. category=primary damage=45 accuracy=50 source=auction sort=ending')
async def findequipment(interaction:discord.Interaction,bonus:str=None,minimum:float=None,second:str=None,
                        item:str=None,price:int=None,filters:str=None,page:int=1):
    async def render(c):
        fields=dict(bonus=bonus or '',minimum=minimum if minimum is not None else '',second=second or '',
                    item=item or '',price=price if price is not None else '')
        for token in shlex.split(filters or ''):
            k,sep,v=token.partition('=')
            if not sep or k not in discovery.TEXT+discovery.NUM:
                raise ValueError('Use key=value from '+', '.join(discovery.TEXT+discovery.NUM))
            fields[k]=v
        q=discovery.parse(fields)
        if not 1<=page<=300:
            raise ValueError('Page must be 1–300.')
        now=int(time.time())
        rows=await discovery.population(c,interaction.user.id,now)
        hits=sorted((r for r in rows if discovery.accepts(r,q,now)),key=lambda r:discovery.order(r,q))
        lines=[f'{len(hits)} monitored matches · page {page} · partial · bazaar off · /dashboard for watches and more coverage']
        for r in hits[(page-1)*5:page*5]:
            x=r['x']
            traits=', '.join(f"{b['title']} {b.get('value')}%" for b in x['bonuses'])
            ending=f"bid #{x['id']} <t:{x['ends']}:R>" if x['source']=='auction' else 'ask'
            lines.append(f"{x['name']} · {traits} · {x['source']} {ending} {cash(x['price'])} · "
                         f"fair {cash(r['e'].get('fair'))} · {r['label']} · observed <t:{x['stamp']}:R>")
        return '\n'.join(lines)
    await respond(interaction,render)
