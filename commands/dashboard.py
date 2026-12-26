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


@app.command(description="Connect or revoke your private Market Intelligence userscript")
async def marketoverlay(interaction:discord.Interaction,action:Literal['connect','revoke']):
    service = getattr(interaction.client,'dashboard',None)
    if not service or not service.ready:
        message = 'Overlay unavailable. Retry after HTTPS verification.'
    elif action=='revoke':
        service.overlay.revoke(interaction.user.id)
        message = 'Overlay access revoked. Close the Torn tab to clear displayed information.'
    else:
        try:
            token = service.overlay.issue(interaction.user.id)
            message = (f'Install <https://{service.domain}/market-intelligence.user.js> then choose Connect. '
                       f'Private 30-minute key for assessments and watch edits: `{token}` '
                       'Only use the official script on a trusted device. Never share. /marketoverlay revoke ends access.')
        except ValueError:
            message = 'Busy. Try again shortly.'
    await interaction.response.send_message(message,ephemeral=True,delete_after=120)
