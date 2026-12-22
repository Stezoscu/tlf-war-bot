import time
from typing import Literal
from utils import planning, trading_ledger, opportunity_store as db
from utils.opportunity import policy
import discord
from discord import app_commands as app

from commands.market import respond
from utils.portfolio import inventory


@app.command(description="Private holdings and exposure. Save marks to track later changes.")
async def portfolio(interaction:discord.Interaction, page:app.Range[int,1,250]=1, save:bool=False):
    async def render(c):
        async with c.transaction():
            lines = await inventory(c,interaction.user.id,int(time.time()),page,save)
        return '\n'.join(lines)
    await respond(interaction,render)


@app.command(description="Confirmed resale performance or personal armour goals. Allocation is notional.")
async def tradeplan(interaction:discord.Interaction, view:Literal['results','goals'],
                    slot:Literal['body','head','hands','legs','feet']=None,
                    allocation_pct:app.Range[int,0,100]=None,page:app.Range[int,1,500]=1):
    owner=interaction.user.id

    async def render(c):
        now=int(time.time())
        if view=='results':
            settings,_=await db.profile(c,owner)
            capital=policy(settings.get('policy',{}))['capital']
            _,lines=planning.results(await trading_ledger.positions(c,owner),now,capital)
        else:
            if allocation_pct is not None:
                await db.edit(c,owner,lambda s:planning.allocate(s,allocation_pct))
            lines=await planning.plan(c,owner,now,slot)
        return '\n'.join(lines[10*(page-1):10*page]) or 'No more results.'
    await respond(interaction,render)
