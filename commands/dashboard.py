from typing import Literal
import discord
from discord import app_commands as app


@app.command(description="Private browser session for Market Intelligence")
async def dashboard(interaction:discord.Interaction,
                    view:Literal['Overview','Portfolio','Ledger','Vanguard','Watches','Value','History',
                                 'Early','Near','Market','Resale','Personal','Health','Performance']='Overview'):
    service = getattr(interaction.client,'dashboard',None)
    if not service:
        message = 'Dashboard offline. Secure Railway domain required. Discord commands remain available.'
    else:
        try:
            code = service.issue(interaction.user.id,view)
            message = (f'Open {view} at <https://{service.domain}/> and enter `{code}` within two minutes. '
                       'Single use. Never share this code. Session expires after 30 minutes.')
        except ValueError:
            message = 'Busy. Try again shortly.'
    await interaction.response.send_message(message,ephemeral=True,delete_after=120)
