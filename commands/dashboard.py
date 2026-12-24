from typing import Literal
import discord
from discord import app_commands as app


@app.command(description="Private browser session for Market Intelligence")
async def dashboard(interaction:discord.Interaction,
                    view:Literal['Overview','Portfolio','Ledger','Vanguard','Watches','Value','History',
                                 'Early','Near','Market','Resale','Personal','Health','Performance','Setup','Today','Armour','Find',
                                 'Compare','Saved','Strategy','Weapons','Changes']='Today'):
    service = getattr(interaction.client,'dashboard',None)
    if not service or not service.ready:
        message = 'Sign-in unavailable. Retry after HTTPS checks finish. Discord commands remain available.'
    else:
        try:
            code = service.issue(interaction.user.id,view)
            message = (f'Open {view} at <https://{service.domain}/login> and enter `{code}` within two minutes. '
                       'Single use. Never share this code. Choose a session of 10, 20 or 30 minutes.')
        except ValueError:
            message = 'Busy. Try again shortly.'
    await interaction.response.send_message(message,ephemeral=True,delete_after=120)
