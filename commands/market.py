"""Private guild commands. Searches never issue Torn requests."""
import json
import time
from typing import Literal

import discord
from discord import app_commands as app

from commands.auctions import snapshot, warning
from commands.equipment import sales_line
from commands.valuation import headline
from utils.valuation_queries import value_target
from utils.equipment_history import sale_summaries
from constants import GUILD_ID
from utils.api import client
from utils import bazaar
from utils.auction_analysis import connection
from utils.auction_queries import Filters, positive_id
from utils.live_market import configure
from utils.market_queries import compare, count_current, coverage, search
from utils.market_source import BONUS_NAMES, INTERVAL


async def respond(interaction, render):
    await interaction.response.defer(ephemeral=True)
    try:
        async with connection(interaction.client.pool) as conn:
            message = await render(conn)
    except ValueError as exc:
        message = str(exc)
    except Exception as exc:
        print(f'Market command unavailable ({type(exc).__name__})')
        message = 'Market database busy or unavailable. Try again shortly.'
    if len(message) > 1950:
        message = message[:1900] + '\nOutput shortened. Narrow the filters.'
    await interaction.followup.send(message, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def age(date):
    return f'<t:{int(date.timestamp())}:R>' if date else 'pending'


def details(r):
    bonuses = ', '.join(f"{b['title']} {b['value'] if b['value'] is not None else '?'}"
                        for b in json.loads(r['bonuses'])) or 'no bonus recorded'
    stats = ' '.join(k[0].upper() + '=' + str(r[k]) for k in ('damage','accuracy','quality')
                     if r[k] is not None)
    if r['armour'] is not None:
        stats += f" Armour={r['armour']}"
    identity = f"UID {r['uid'] or '?'}"
    price = f"ask ${r['price']:,} ×{r['amount']}"
    if r['source'] == 'auction':
        identity = f"#{r['id']} " + identity
        price = f"bid ${r['price']:,} ({r['bids']} bids) · ends <t:{r['ends']}:R>"
    stale = time.time()-r['stamp'] > 2*max(INTERVAL[r['source']], r['delay'] or 0)
    note = (' · stale' if stale else '') + (' · incomplete' if r['error'] else '')
    return (f"**{r['name']}** {identity} · {r['rarity'] or 'unrated'} · {price}\n"
            f"{stats} · {bonuses} · source <t:{r['stamp']}:R> · seen {age(r['last_seen'])}{note}")


def search_command(name, source):
    @app.command(name=name, description='Search watched equipment by name or ID, bonus range and minimum stats.')
    async def command(interaction: discord.Interaction, item: str=None, bonus: str=None,
                      bonus_min: float=None, bonus_max: float=None, secondary: str=None,
                      rarity: str=None, damage: float=None, accuracy: float=None,
                      armour: float=None, quality: float=None, min_price: int=None,
                      max_price: int=None, uid: str=None, category: str=None,
                      sort: Literal['lowest','highest','recent','ending','quality']=None):
        async def render(conn):
            filters = Filters(item=item, bonus=bonus, bonus_min=bonus_min, bonus_max=bonus_max,
                              secondary=secondary, rarity=rarity, damage=damage, accuracy=accuracy,
                              armour=armour, quality=quality, min_price=min_price, max_price=max_price,
                              uid=uid, category=category)
            rows = await search(conn, source, filters, sort or ('lowest' if source=='market' else 'ending'))
            state = await coverage(conn, source)
            heading = f"Cached {source} · {state['watches']} watched · {state['incomplete']} incomplete · {state['stale']} stale · UID history via /weaponhistory"
            if len(rows)>5:
                heading += ' · first 5 matches'
            summaries = await sale_summaries(conn,[r['uid'] for r in rows[:5]])
            lines = [details(r)+'\n'+sales_line(r['uid'],summaries.get(r['uid']),r) for r in rows[:5]]
            return heading + '\n' + ('\n'.join(lines) or 'No matching observations.')
        await respond(interaction, render)
    return command


marketsearch = search_command('marketsearch', 'market')
liveauctions = search_command('liveauctions', 'auction')


def summary(stats, recent, capped, price):
    if not stats:
        return 'No matching indexed sales.'
    delta = price-stats['median']
    sales = ', '.join(f"${r['price']:,} <t:{r['ended']}:d>" for r in recent)
    return (f"{'Newest ' if capped else ''}{stats['n']} sales · Q1 ${stats['q1']:,.0f} · "
            f"median ${stats['median']:,.0f} · Q3 ${stats['q3']:,.0f} · difference {delta:+,.0f} USD\n"
            f"Recent sales {sales}" + ('\nSmall sample (under 10).' if stats['small'] else ''))


@app.command(description='Compare a watched equipment UID or auction ID with indexed sales.')
@app.describe(identifier='Equipment UID for market, auction ID for auction')
async def marketcompare(interaction: discord.Interaction, source: Literal['market','auction'], identifier: str,
                        currency: bool=False, detailed: bool=False):
    async def render(conn):
        rows = await search(conn, source, Filters(), identity=positive_id(identifier))
        if len(rows)!=1:
            return 'No unique current observation with that identifier.'
        row = rows[0]
        sales = await sale_summaries(conn,[row['uid']])
        history = sales_line(row['uid'],sales.get(row['uid']),row)
        progress, streams = await snapshot(conn)
        note = warning(progress, next(s for s in streams if s['stream']=='primary'), interaction.client.live)
        try:
            result = await value_target(conn,row,exclude=row['id'] if source=='auction' else None)
            if note:
                result.unreliable_source = True
            estimate = headline(result,currency,detailed)
        except Exception as exc:
            print(f'Additional valuation unavailable ({type(exc).__name__})')
            estimate = 'Valuation unavailable.'
        try:
            stats, recent, capped = await compare(conn, row)
        except ValueError as exc:
            return '\n'.join([details(row),history,str(exc),note,estimate])
        quality = 'quality within 5' if row['quality'] is not None else 'quality unrestricted'
        return '\n'.join([details(row), history, f"90 days · item {row['item_id']} · same rarity and exact bonus set with values · {quality}",
                          summary(stats,recent,capped,row['price']),
                          'Index updated '+age(progress['updated_at'])+' · descriptive statistics above.', note, estimate])
    await respond(interaction, render)


def authorised(interaction):
    return interaction.guild_id == GUILD_ID and interaction.permissions.manage_guild


@app.command(description='Manage shared equipment watches. Set adds or replaces a watch.')
@app.default_permissions(manage_guild=True)
@app.describe(bonus='Any for bonus weapons, Ranked for rare armour, All for unfiltered, or exact weapon bonus',
              priority='5 is highest', item='Torn item ID')
async def marketwatch(interaction: discord.Interaction, action: Literal['list','set','remove']='list',
                      item: int=None, priority: int=3, bonus: str='Any'):
    async def render(conn):
        if not authorised(interaction):
            return 'Manage Server permission is required in the configured guild.'
        if action == 'list':
            rows = await conn.fetch('SELECT * FROM market_watch WHERE enabled ORDER BY priority DESC,item_id')
            return '\n'.join(f"{r['item_id']} · P{r['priority']} · {r['bonus'] or 'All'}"
                             for r in rows) or 'No equipment watched.'
        if item is None:
            return 'Specify an item ID.'
        bonus_name = BONUS_NAMES.get(' '.join(bonus.split()).casefold())
        if not bonus_name:
            return 'Use a Torn bonus title, Any or All.'
        await configure(conn, item, priority, None if bonus_name=='All' else bonus_name, action=='remove')
        return f'Watch {item} removed.' if action=='remove' else f'Watching item {item} · P{priority} · {bonus_name}.'
    await respond(interaction, render)


@app.command(description='Show source coverage, shared API demand and historical indexing.')
async def marketstatus(interaction: discord.Interaction, page: app.Range[int,1,5]=1):
    async def render(conn):
        lines = [client.usage(), 'Process totals since startup · free = current rolling-minute slots']
        lines.extend(await bazaar.report(conn,interaction.user.id,int(time.time())))
        for source in INTERVAL:
            c = await coverage(conn, source)
            count = await count_current(conn, source)
            lines.append(f"{source} · {c['watches']} monitored · {count} observed · latest complete "
                         f"{age(c['latest'])} · oldest complete {age(c['oldest'])} · "
                         f"{c['incomplete']} incomplete · {c['stale']} stale · "
                         f"{c['failures']} failing · {c['example'] or 'OK'}")
        progress, streams = await snapshot(conn)
        primary = next(s for s in streams if s['stream']=='primary')
        lines.extend([
                      f"Backfill {'complete' if progress['complete'] else 'partial'} · "
                      f"primary completed {age(primary['last_completed_at'])} · "
                      f"indexed {progress['processed']}/{progress['total']} · updated {age(progress['updated_at'])}",
                      warning(progress, primary, interaction.client.live)])
        lines.extend(await watch_lines(conn,page))
        return '\n'.join(lines)
    await respond(interaction, render)


async def watch_lines(conn,page):
    rows=await conn.fetch("""
        WITH selected AS (SELECT item_id FROM market_watch WHERE enabled ORDER BY item_id
                          LIMIT 8 OFFSET $1)
        SELECT s.item_id,s.source,s.pages,s.error IS NULL AS complete,s.stamp,s.error,
               (SELECT name FROM auction_facts WHERE sold AND item_id=s.item_id
                ORDER BY ended DESC,id DESC LIMIT 1) AS name
        FROM selected JOIN market_scan s USING(item_id) ORDER BY s.item_id,s.source
    """,(page-1)*8,timeout=3)
    lines=[f'Page {page} · age in minutes / pages · partial scans cannot prove absence']
    now=int(time.time())
    for r in rows:
        if r['source']=='auction':
            lines.append(f"#{r['item_id']} {(r['name'] or 'unknown')[:32]}")
        age_s=now-r['stamp'] if r['stamp'] else None
        state='pending' if age_s is None else f'{age_s//60}m/{r["pages"]}p'
        if not r['complete']:
            state+=' partial ('+(r['error'] or 'pending')[:25]+')'
        if age_s is not None and not 0<=age_s<=2*INTERVAL[r['source']]:
            state+=' stale'
        lines[-1]+=f" · {r['source']} {state}"
    return lines


COMMANDS = (marketsearch, liveauctions, marketcompare, marketwatch, marketstatus)
