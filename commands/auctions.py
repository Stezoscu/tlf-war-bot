"""Guild-only registrations. All reads use PostgreSQL, never Torn."""
import asyncio
import io
import time
from dataclasses import fields
from typing import Literal

import discord
from discord import app_commands as app

from utils.auction_analysis import connection
from utils.auction_queries import (CSV_MAX, DISPLAY_MAX, STATS_MAX, Filters, describe_sales,
                                   export_csv, find_sales, utc)
from utils.equipment_history import equipment_history, history_csv
from commands.equipment import equipment_text


async def snapshot(conn):
    progress = await conn.fetchrow("""
        SELECT s.*, original_count+dequeued+(SELECT count(*) FROM auction_pending) AS total,
               b.complete,b.pages AS historical_pages
        FROM auction_index_state s CROSS JOIN auction_backfill b WHERE s.id=1 AND b.id=1
    """, timeout=2)
    streams = await conn.fetch('SELECT * FROM auction_live_state ORDER BY stream', timeout=2)
    return progress, streams


def warning(progress, primary, worker):
    notes = []
    if not progress['complete']:
        notes.append('historical collection incomplete')
    if progress['total'] is None or progress['processed'] < progress['total']:
        notes.append(f"indexing {progress['processed']:,}/{progress['total'] or '?'}")
    if primary['cursor_to'] or not primary['last_completed_at'] or primary['last_error']:
        notes.append('recovery incomplete')
    valid = primary['last_valid_page_at']
    if (not worker.enabled or worker.status != 'running' or not worker.task or worker.task.done()
            or not valid or time.time()-valid.timestamp() >= worker.cfg.stale):
        notes.append('live freshness unconfirmed')
    return '⚠ Partial data · ' + ' · '.join(notes) if notes else ''


def status_text(progress, streams, worker):
    total = progress['total']
    processed = progress['processed']
    latest = utc(progress['latest']).isoformat() if progress['latest'] else 'none'
    updated = progress['updated_at']
    return '\n'.join([
        f"History {'complete' if progress['complete'] else 'incomplete'} · "
        f"{progress['historical_pages']:,} pages · raw rows {total if total is not None else 'counting'}",
        worker.summary(), worker.health(streams),
        f"Normalised {processed:,} · eligible sales {progress['sales']:,} · "
        f"remaining {total-processed if total is not None else '?'}",
        f"Latest indexed completion {latest} · last batch "
        + (f"<t:{int(updated.timestamp())}:R>" if updated else 'pending')
    ])


async def suggest(interaction: discord.Interaction, current: str):
    option = next((o['name'] for o in interaction.data.get('options', []) if o.get('focused')), None)
    if option == 'secondary':
        option = 'bonus'
    try:
        async with asyncio.timeout(1.5):
            async with connection(interaction.client.pool) as conn:
                rows = await conn.fetch("""
                    SELECT label FROM auction_terms WHERE kind=$1 AND length(label)<=100
                    AND strpos(lower(label),lower($2))>0 ORDER BY label LIMIT 25
                """, option, current[:100], timeout=1)
        return [app.Choice(name=r['label'], value=r['label']) for r in rows]
    except Exception:
        return []


def sale_line(row, delta=None):
    info = [row['rarity'], row['category'], row['subtype']]
    for key in ('damage','accuracy','armour','quality'):
        if row[key] is not None:
            info.append(f"{key} {row[key]:g}")
    info.extend(row['bonuses'])
    name = row['name'] or f"Item {row['item_id']}"
    if row['uid']:
        info.append(f"UID {row['uid']}")
    change = '' if delta is None else f' · Δ {delta:+,} T$'
    return (f"{utc(row['ended']):%Y-%m-%d %H:%M} · **{name}** · ${row['price']:,}"
            f" · {row['bids']} bids{change} · #{row['id']}\n" + ' · '.join(filter(None,info)))


def stats_text(values):
    caution = ' · **Small sample**' if values['small'] else ''
    trend = ('insufficient data' if values['trend'] is None else
             f"{values['trend']:+.1f}% median change between halves of observed dates")
    return (f"**{values['n']:,} sales**{caution} · descriptive only, no valuation\n"
            f"Median ${values['median']:,.2f} · mean ${values['mean']:,.2f}\n"
            f"Min ${values['minimum']:,} · P25 ${values['q1']:,.2f} · "
            f"P75 ${values['q3']:,.2f} · max ${values['maximum']:,}\n"
            f"Sales in final 30 days of selection: {values['recent']:,} · trend: {trend}\n"
            f"Latest {utc(values['latest']):%Y-%m-%d %H:%M} UTC · recent comparables")


def chart_bytes(rows):
    from matplotlib.figure import Figure
    from matplotlib.ticker import StrMethodFormatter
    fig = Figure(figsize=(8, 3.6), tight_layout=True)
    ax = fig.subplots()
    ax.scatter([utc(r['ended']) for r in rows], [r['price'] for r in rows],
               color='#147a82', alpha=0.6, s=13)
    ax.set(title='Observed auction sales', ylabel='Sale price (T$)', xlabel='Completion (UTC)')
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    ax.grid(axis='y', alpha=.25)
    ax.tick_params(axis='x', labelrotation=25)
    out = io.BytesIO()
    fig.savefig(out, format='png')
    out.seek(0)
    return out


async def respond(interaction, mode, options):
    await interaction.response.defer(ephemeral=True)
    bot = interaction.client
    files = []
    parts = []
    try:
        limit = options.get('limit', 5)
        export = options.get('export', False)
        order = options.get('sort', 'recent')
        if mode != 'status':
            filters = Filters(**{f.name: options[f.name] for f in fields(Filters) if f.name in options})
            if not 1 <= limit <= (CSV_MAX if export else DISPLAY_MAX):
                raise ValueError('Choose up to 10 results or enable CSV export for up to 500.')
        async with connection(bot.pool) as conn, conn.transaction(isolation='repeatable_read', readonly=True):
            progress, streams = await snapshot(conn)
            primary = next(s for s in streams if s['stream'] == 'primary')
            parts.append(warning(progress, primary, bot.live))
            if mode == 'status':
                parts.append(status_text(progress, streams, bot.live))
            elif mode == 'history':
                history = await equipment_history(conn, filters.uid)
                updated = progress['updated_at']
                parts.append(f'Index updated <t:{int(updated.timestamp())}:R>' if updated else 'Index pending')
            else:
                parts.append(discord.utils.escape_markdown(filters.description()))
                if mode == 'stats':
                    sample = await find_sales(conn, filters, STATS_MAX+1, stats=True)
                    limit = 3
                rows = await find_sales(conn, filters, limit, order)
        if mode == 'history':
            parts.extend(equipment_text(history, min(limit, DISPLAY_MAX)))
            if export and history.events:
                files.append(discord.File(io.BytesIO(history_csv(history, limit)), 'equipment-history.csv'))
                parts.append(f'Exported {min(limit,len(history.events))} events.')
        elif mode != 'status':
            if not rows:
                parts.append('No matching sales in the indexed data.')
            elif mode == 'stats':
                if len(sample) > STATS_MAX:
                    parts.append('⚠ Statistics limited to the newest 10,000 sales. Narrow the filters.')
                    sample = sample[:STATS_MAX]
                parts.append(stats_text(describe_sales(sample, filters.end)))
                if options['chart'] and len(sample) > 1:
                    files.append(discord.File(await asyncio.to_thread(chart_bytes, sample), 'sales.png'))
            elif export:
                files.append(discord.File(io.BytesIO(export_csv(rows)), 'auction-sales.csv'))
                parts.append(f'Exported {len(rows)} sales (limit {limit}, {order}).')
            else:
                parts.append(f'{len(rows)} sales · {order} first · amounts in T$')
            for row in rows[:3 if export else limit]:
                parts.append(sale_line(row, None))
        content = '\n'.join(filter(None, parts))
        if len(content) > 1900:
            files.append(discord.File(io.BytesIO(content.encode()), 'full-results.txt'))
            content = content[:1810] + '…\nFull results attached.'
    except ValueError as exc:
        content, files = str(exc), []
    except Exception as exc:
        print(f'Auction {mode} unavailable ({type(exc).__name__})')
        content, files = 'Auction analytics unavailable or timed out. Narrow the filters or retry shortly.', []
    await interaction.followup.send(content, ephemeral=True, files=files,
                                    allowed_mentions=discord.AllowedMentions.none())


def searchable(command):
    descriptions = dict(item='Exact item name or numeric item ID', category='Item type or subtype',
                        bonus='Primary bonus title', secondary='Additional required bonus title',
                        bonus_min='Minimum primary bonus value, in source units',
                        bonus_max='Maximum primary bonus value, in source units',
                        since='First UTC date YYYY-MM-DD', until='Last UTC date YYYY-MM-DD',
                        days='Days ending at the selected date (default 90)', uid='Equipment UID',
                        rarity='Exact rarity', min_price='Minimum sale price', max_price='Maximum sale price',
                        min_bids='Minimum bids')
    for stat in ('damage','accuracy','armour','quality'):
        descriptions[stat] = 'Minimum ' + stat
    return app.autocomplete(item=suggest, category=suggest, bonus=suggest,
                            secondary=suggest, rarity=suggest)(app.describe(**descriptions)(command))


@app.command(name='auctionsearch', description='Find completed sales with optional equipment and price filters')
@searchable
@app.describe(export='Attach CSV of up to 500 sales', limit='Default 5, up to 10 on screen or 500 with export')
async def auctionsearch(
    interaction: discord.Interaction, item: str = None, category: str = None,
    bonus: str = None, bonus_min: float = None, bonus_max: float = None,
    secondary: str = None, rarity: str = None, damage: float = None,
    accuracy: float = None, armour: float = None, quality: float = None,
    min_price: int = None, max_price: int = None, min_bids: int = None,
    since: str = None, until: str = None, days: int = None, uid: str = None,
    sort: Literal['recent','oldest','highest','lowest'] = 'recent',
    limit: app.Range[int,1,CSV_MAX] = 5, export: bool = False
):
    await respond(interaction, 'search', locals())


@app.command(name='auctionstats', description='Describe matching sale prices and volume, without estimating value')
@searchable
@app.describe(chart='Include a chart of observed sales')
async def auctionstats(
    interaction: discord.Interaction, item: str = None, category: str = None,
    bonus: str = None, bonus_min: float = None, bonus_max: float = None,
    secondary: str = None, rarity: str = None, damage: float = None,
    accuracy: float = None, armour: float = None, quality: float = None,
    min_price: int = None, max_price: int = None, min_bids: int = None,
    since: str = None, until: str = None, days: int = None, uid: str = None,
    chart: bool = False
):
    await respond(interaction, 'stats', locals())


@app.command(name='weaponhistory', description='Show sales, asks and bids for a weapon, armour or other equipment UID')
@app.describe(limit='Newest events to include (10 on screen, up to 500 with export)')
async def weaponhistory(interaction: discord.Interaction, uid: str, limit: app.Range[int,1,500] = 10,
                        export: bool = False):
    await respond(interaction, 'history', dict(uid=uid, limit=limit, export=export))


@app.command(name='auctionstatus', description='Check collection coverage, recovery, reconciliation and indexing')
async def auctionstatus(interaction: discord.Interaction):
    await respond(interaction, 'status', {})


COMMANDS = (auctionsearch, auctionstats, weaponhistory, auctionstatus)
