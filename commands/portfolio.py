import time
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
