import discord
from discord import app_commands as app

from commands.auction_watch import safe
from utils import auction_search as search
from utils.auction_analysis import connection


class Pick(discord.ui.View):
    def __init__(self,owner,choices,maximum):
        super().__init__(timeout=120)
        self.owner=owner
        self.maximum=maximum
        self.menu=discord.ui.Select(placeholder='Choose one auction to watch',options=[
            discord.SelectOption(label=f"{x['name']} #{x['id']} · {x.get('seller') or 'unknown'}"[:100],
                                 value=key,description=search.describe(x).split(' · UID ')[-1].split(' · ends')[0][:100])
            for key,(x,_) in choices.items()])
        self.menu.callback=self.selected
        self.add_item(self.menu)

    async def selected(self,interaction):
        if interaction.user.id!=self.owner:
            return await interaction.response.send_message('Run your own search.',ephemeral=True)
        key=interaction.data['values'][0]
        await interaction.response.defer(ephemeral=True)
        try:
            async with connection(interaction.client.pool) as c:
                aid=await search.register(c,self.owner,key,self.maximum)
            text=f'Watching #{aid}. Check /auctionwatch list for deadlines and reminders.'
            self.stop()
        except ValueError as exc:
            text=str(exc)
        except Exception:
            text='Check /auctionwatch list before retrying.'
        await interaction.followup.send(text,ephemeral=True)


@app.command(description='Find active auctions and choose one to watch. Searches are bounded and prices cached.')
async def auctionsearch(interaction:discord.Interaction,seller:str=None,item:str=None,bonus:str=None,
                        percentage:str=None,uid:str=None,auction:str=None,maximum:app.Range[int,1,10**15]=None):
    fields=locals().copy()
    await interaction.response.defer(ephemeral=True)
    options={}
    try:
        owner=interaction.user.id
        text,choices=await search.search(interaction.client.pool,owner,fields)
        if choices:
            options['view']=Pick(owner,choices,maximum)
            for x,_ in list(choices.values())[:8]:
                text+='\n'+safe(search.describe(x).split(' · ends')[0])[:158]+f" · <t:{x['ends']}:R>"
    except ValueError as exc:
        text=str(exc)
    except Exception:
        text='Search busy. Retry in a minute. Your watches are unchanged.'
    await interaction.followup.send(text[:1950],ephemeral=True,allowed_mentions=discord.AllowedMentions.none(),**options)


@app.command(description='Send yourself one private test auction reminder without registering or bidding.')
async def remindertest(interaction:discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    await interaction.followup.send(await search.test_dm(interaction.user),ephemeral=True)
