"""Guild-only valuation presentation. All replies are private."""
import csv
import io
from typing import Literal

import discord
from discord import app_commands as app

from commands.auctions import snapshot, warning
from utils.auction_analysis import connection
from utils.auction_queries import Filters, utc
from utils.currency import convert
from utils.valuation import TIERS, dimensions, signature
from utils.valuation_queries import resolve


def manual_input(rarity, bonus, value, second, second_value, damage, accuracy, armour, quality):
    if not rarity or not bonus or value is None or (second is None)!=(second_value is None):
        raise ValueError('Manual input needs rarity and each bonus with its value.')
    if armour is not None and (damage is not None or accuracy is not None):
        raise ValueError('Choose weapon stats or armour.')
    f = Filters(rarity=rarity,bonus=bonus,bonus_min=value,secondary=second,
                damage=damage,accuracy=accuracy,armour=armour,quality=quality)
    bonuses = [dict(title=f.bonus,value=value)]
    if second is not None:
        Filters(bonus=second,bonus_min=second_value)
        bonuses.append(dict(title=f.secondary,value=second_value))
    return dict(rarity=rarity,bonuses=bonuses,damage=damage,accuracy=accuracy,
                armour=armour,quality=quality,category='Armor' if armour is not None else
                ('Weapon' if damage is not None or accuracy is not None else None))


def currency_text(amount):
    try:
        c = convert(amount)
    except ValueError:
        return 'Currency conversion unavailable.'
    return (f'{c.packs:,.6f} DP · fund with {c.whole:,} whole · indicative replacement '
            f'£{c.gbp:,.2f} (£{c.whole_gbp:,.2f} whole) · no cash-out\n'
            f'T${c.dollars_per_pack:,}/DP · £{c.gbp_per_25}/25 DP · <t:{c.calculated_at}:f>')


def evidence_lines(result, detailed=False, currency=False):
    a = result.assess()
    activity = a.liquidity
    trend = a.movement if a.change is None else f'{a.movement} {a.change:+.1%}'
    last = f'<t:{result.newest}:d>' if result.newest else 'unknown'
    counts = '/'.join(map(str, activity.counts))
    lines = [f'Confidence {a.confidence} · effective n {result.effective:.1f} · ' + ', '.join(a.reasons),
             f'Liquidity {activity.label} · {counts} sales in 7/14/30/90d' +
             (' (partial)' if activity.partial else '') + f' · latest {last} · trend {trend}']
    if a.gross is None:
        lines.append('Resale unavailable')
    else:
        lines.append(f'Resale assumption {a.policy.gross_pct}% of fair · gross ${a.gross:,} · '
                     f'net ${a.net:,} after {a.policy.fee_bps/100:g}% assumed fee')
        if currency:
            try:
                c = convert(a.net)
                lines.append(f'Net {c.packs:.3f} DP · £{c.gbp:,.2f} replacement')
            except ValueError:
                pass  # Fair value already reports unavailable conversion.
    lines.append('Future resale screen · ' + ('eligible' if a.eligible else 'excluded · '+a.restriction))
    if detailed:
        details = [a.version, 'heuristics only', 'trend uses tight matches over successive 30d']
        if result.matches:
            uids = {r['uid'] for r in result.matches if r.get('uid')}
            tight = sum(r['tier'] == 1 for r in result.matches)
            details.append(f'{len(uids)} known UIDs · {tight} tight matches')
        if activity.previous_30 is not None:
            details.append(f'volume {activity.previous_30} → {activity.counts[2]}')
        if activity.interval_days is not None:
            details.append(f'median sale gap {activity.interval_days:.1f}d')
        if activity.uid_gap_days is not None:
            details.append(f'UID resale gap {activity.uid_gap_days:.1f}d')
        if activity.supply:
            details.append(activity.supply)
        lines.append(' · '.join(details) + '. Listing duration unknown.')
    return lines


def headline(result, currency=False, detailed=False):
    n = len(result.matches)
    if result.value is None:
        line = f'Insufficient evidence · {n} comparable sales'
    else:
        line = (f'Estimated value **${result.value:,}** · weighted P10–90 '
                f'${result.lower:,}–${result.upper:,} · {n} sales')
        if result.difference is not None:
            line += f' · observed minus estimate {result.difference:+,} T$'
        if currency:
            line += '\n'+currency_text(result.value)
    line += f' · {result.policy.version}'
    return '\n'.join([line, *evidence_lines(result, detailed, currency), *result.notes])


def render(result,detailed=False,currency=False):
    t,p = result.target,result.policy
    axes = dimensions(t)
    names = ', '.join(f'{name} {value:g}' for name,value in signature(t))
    lines = [f"{t.get('name') or 'Item'} #{t.get('item_id')} · {t.get('rarity') or '?'} · "
             f"{names or 'missing bonuses'} · UID {t.get('uid') or '?'}",
             headline(result,currency,detailed),
             f'Before <t:{result.cutoff}:f> · {p.days} days']
    if result.tier:
        tight = result.tier==1
        gap = ((p.quality_tight if tight else p.quality_wide) if axes==('quality',)
               else (p.tight if tight else p.wide))
        lines.append(f'T{result.tier} {TIERS[result.tier-1]} · ' +
                     ', '.join(f'{k} {t[k]:g} ±{gap:g}' for k in axes))
    if result.observation:
        obs = result.observation
        label = 'Ask' if obs['source']=='market' else 'Bid'
        stamp = f"<t:{obs['stamp']}:R>" if obs.get('stamp') else 'unknown'
        lines.append(f"{label} ${obs['price']:,} · source {stamp}")
    if detailed and result.distribution:
        lines.append('Unweighted Q1 / median / Q3 '+ ' / '.join(f'${x:,.0f}' for x in result.distribution))
    if detailed and result.newest:
        lines.append(f'Sales <t:{result.oldest}:d> to <t:{result.newest}:d>')
    if result.uid_sales:
        lines.append('Prior UID sales · '+', '.join(f"#{r['id']} ${r['price']:,}" for r in result.uid_sales[:3]))
    if detailed:
        lines.append(f'Half-life {p.half_life}d · tier weights {p.similarity} · minimum {p.minimum} · '
                     f'T3 per bonus ≤{p.bonus_gap:g} and ≤{p.bonus_fraction:.0%}')
    for r in result.matches[:6 if detailed else 0]:
        lines.append(f"#{r['id']} <t:{r['ended']}:d> ${r['price']:,} · T{r['tier']} · weight {r['weight']:.3f}")
    lines.append('Empirical range only. No guaranteed resale or calibrated interval.')
    return '\n'.join(lines)


def export_csv(result):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(['model','cutoff_utc','auction','sold_utc','item','uid','rarity','bonuses',
                     'damage','accuracy','armour','quality','price','tier','weight'])
    for row in result.matches[:100]:
        bonuses = ' | '.join(f'{k} {v:g}' for k,v in signature(row))
        if bonuses.startswith(('=','+','-','@')):
            bonuses = "'"+bonuses
        writer.writerow([result.policy.version,utc(result.cutoff).isoformat(),row['id'],
                         utc(row['ended']).isoformat(),row['item_id'],row.get('uid'),row['rarity'],bonuses,
                         *(row.get(k) for k in ('damage','accuracy','armour','quality','price','tier','weight'))])
    data = buffer.getvalue().encode('utf-8-sig')
    if len(data)>1000000:
        raise ValueError('Comparable export too large.')
    return data


@app.command(description='Estimate ranked equipment value from earlier confirmed auction sales.')
@app.describe(identifier='UID for market or uid, auction ID for historical or auction, Torn item ID for manual')
async def valuation(interaction: discord.Interaction,
                    source: Literal['uid','historical','auction','market','manual'],identifier: str,
                    rarity: Literal['yellow','orange','red']=None,bonus: str=None,value: float=None,
                    second: str=None,second_value: float=None,damage: float=None,accuracy: float=None,
                    armour: float=None,quality: float=None,detailed: bool=False,currency: bool=False,
                    export: bool=False):
    await interaction.response.defer(ephemeral=True)
    files = []
    try:
        args = (rarity,bonus,value,second,second_value,damage,accuracy,armour,quality)
        if source!='manual' and any(x is not None for x in args):
            raise ValueError('Equipment overrides are for manual mode only.')
        manual = manual_input(*args) if source=='manual' else None
        async with connection(interaction.client.pool) as c, c.transaction(isolation='repeatable_read',readonly=True):
            result = await resolve(c,source,identifier,manual)
            progress,streams = await snapshot(c)
        primary = next(r for r in streams if r['stream']=='primary')
        note = warning(progress,primary,interaction.client.live)
        if note and source != 'historical':
            result.unreliable_source = True
        updated = progress['updated_at']
        text = render(result,detailed,currency)+'\n'+(f'Index updated <t:{int(updated.timestamp())}:R>' if updated else 'Index pending')
        if note:
            text = note+'\n'+text
        if export and result.matches:
            files.append(discord.File(io.BytesIO(export_csv(result)),'valuation-comparables.csv'))
            text += f' · exported newest {min(100,len(result.matches))}'
        if len(text)>1900:
            files.append(discord.File(io.BytesIO(text.encode()),'valuation.txt'))
            text = text[:1800]+'… Full result attached.'
    except ValueError as exc:
        text = str(exc)
    except Exception as exc:
        print(f'Valuation unavailable ({type(exc).__name__})')
        text = 'Valuation unavailable or timed out. Please retry.'
    await interaction.followup.send(text,ephemeral=True,files=files,allowed_mentions=discord.AllowedMentions.none())
