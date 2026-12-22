"""Guild-only owner controls and direct messages for recorded auctions."""
import asyncio
import time
from typing import Literal

import discord
from discord import app_commands as app

from commands.auctions import snapshot, warning
from utils import auction_watch as store
from utils.auction_analysis import connection
from utils.currency import convert
from utils.valuation_queries import value_target


def funding(amount, gbp=False):
    try:
        c = convert(amount)
    except ValueError:
        return f'${amount:,} · conversion unavailable'
    return (f'${amount:,} · {c.packs:.2f} DP ({c.whole} whole)' +
            (f' · £{c.gbp:.2f} replacement' if gbp else ''))


def status(w, now):
    if w.get('complete'):
        return 'completed record'
    return 'elapsed, outcome unknown' if w['ends'] <= now else 'watching'


def freshness(w, now):
    if not w['data'].get('item_id'):
        return 'manual end, listing unverified'
    stamp = w['stamp']
    age = f'published <t:{stamp}:R>' if stamp else f'checked <t:{w["fetched"]}:R>, publication unknown'
    if now-(stamp or w['fetched']) > 1800:
        age += ' · stale'
    if w['missing']:
        age += ' · update unavailable'
    return age


def safe(value):
    return discord.utils.escape_markdown(str(value)).replace('@', '＠').replace('<', '‹')


def line(w, now):
    r = w['data']
    maximum = w['maximum']
    price = r.get('price') if r.get('bids') else None
    bid = f'${price:,}' if price else 'none recorded'
    limit = f'${maximum:,}' if maximum else 'unset'
    if maximum and maximum > 200_000_000:
        limit += ' (manual exception above resale cap)'
    if maximum and price:
        limit += f' · headroom ${maximum-price:+,}'
    return (f"**{safe(r['name'])[:80]}** #{w['auction']} · {status(w, now)} · {w['purpose']}\n"
            f"Recorded end <t:{w['ends']}:f> (<t:{w['ends']}:R>) · cached bid {bid} · {freshness(w, now)}\n"
            f"Max {limit} · {'bid reported' if w['bid'] else 'watch only'}")


def summary(rows, now, gbp=False):
    active = [w for w in rows if status(w, now) == 'watching']
    reported = [w for w in active if w['bid']]
    known = [w for w in active if w['maximum']]
    total = sum(w['maximum'] for w in known)
    committed = sum(w['committed'] or 0 for w in reported)
    unknown = sum(not w['committed'] for w in reported)
    lines = [f'Active by recorded end · {len(active)-len(reported)} watching only · {len(reported)} bid reported',
             'Leading bids and actual commitments unverified.',
             f'Maximums (potential only) · {funding(total,gbp)} · {len(active)-len(known)} unset',
             f'Self-reported committed · {funding(committed,gbp)} · {unknown} amounts unknown']
    if len(known) == len(active) and all(w['committed'] for w in reported):
        extra = sum(max(0,w['maximum']-(w['committed'] or 0)) for w in known)
        lines.append('Additional to maxima · '+funding(extra,gbp))
    else:
        lines.append('Additional funding unknown · incomplete amounts.')
    for purpose in store.PURPOSES:
        group = [w for w in known if w['purpose'] == purpose]
        lines.append(f'{purpose} maxima · '+funding(sum(w['maximum'] for w in group),gbp))
    resale = sum(w['maximum'] for w in known if w['purpose'] in ('resale','both'))
    lines.append(f'Resale including both ${resale:,} vs $1bn reference · $200m/item. Personal uncapped.')
    if any(w['maximum'] > 200_000_000 for w in known):
        lines.append('Manual exceptions above resale cap present.')
    if len(rows) != len(active):
        lines.append('Elapsed or completed records excluded. Check outcomes before releasing funds.')
    return '\n'.join(lines)


def ceiling(net):
    return max(0, min(net-10_000_000, net*100//115, 200_000_000))


def pricing(result, bid):
    if not result or not result.value:
        return 'Valuation unavailable.'
    a = result.assess()
    lines = [f'Fair {funding(result.value)} · confidence {a.confidence} · liquidity {a.liquidity.label}']
    if a.net is not None:
        lines.append(f'Assumed resale ${a.gross:,} · net ${a.net:,} after {a.policy.fee_bps/100:g}% fee')
        if bid:
            profit = a.net-bid
            lines.append(f'Indicative at cached bid ${profit:+,} ({profit/bid:+.1%})')
        if a.eligible:
            lines.append(f'Indicative resale ceiling ${ceiling(a.net):,} (before commitments)')
        else:
            lines.append(a.restriction)
    return '\n'.join(lines)


def message(w, reasons, now, result=None):
    r = w['data']
    traits = [f'{k} {r[k]:g}' for k in ('damage','accuracy','armour','quality') if r.get(k) is not None]
    bonuses = [f"{safe(b['title'])} {b['value'] if b['value'] is not None else '?'}"
               for b in r.get('bonuses') or []]
    lines = ['Auction reminder · '+', '.join(reasons), line(w,now),
             ' · '.join([r.get('rarity') or 'unrated', *traits, *bonuses])[:300],
             pricing(result, r.get('price') if r.get('bids') else None)]
    if w['maximum']:
        lines.append('Max funding '+funding(w['maximum']))
    if r.get('uid'):
        lines.append(f"UID {r['uid']} · /weaponhistory · /valuation source:uid")
    lines.append('Bid and end may have changed. Check the Auction House <https://www.torn.com/amarket.php>.')
    return '\n'.join(lines)


async def valuation(bot, w):
    if not w['data'].get('item_id'):
        return None
    try:
        async with asyncio.timeout(3), connection(bot.pool) as conn:
            result = await value_target(conn, w['data'], exclude=w['auction'])
            progress, streams = await snapshot(conn)
            primary = next(s for s in streams if s['stream']=='primary')
            if w['missing'] or warning(progress, primary, bot.live):
                result.unreliable_source = True
            return result
    except Exception:
        return None


async def deliver(bot, w, reasons, token):
    success = False
    sent = None
    try:
        result = await valuation(bot,w)
        user = bot.get_user(w['owner_id']) or await bot.fetch_user(w['owner_id'])
        async with connection(bot.pool) as conn:
            current = await conn.fetchrow("""
                SELECT * FROM personal_auction WHERE owner_id=$1 AND auction=$2 AND pending=$3
            """, w['owner_id'], w['auction'], token)
            if not current or await store.completed(conn,w['auction']):
                return
        fresh = store.unpack(current)
        now = int(time.time())
        if fresh['ends'] <= now:
            return
        # Recheck timing and user preferences after potentially slow valuation or Discord reads.
        allowed = store.events(dict(fresh, sent15=False, sent5=False, warned=False), now)
        reasons = [reason for reason in reasons if reason in allowed]
        if not reasons:
            success = True  # Superseded before delivery.
            return
        if fresh['data'] != w['data']:
            result = None
        await asyncio.wait_for(user.send(message(fresh, reasons, now, result),
                                         allowed_mentions=discord.AllowedMentions.none()), 10)
        sent = int(time.time())
        success = True
    except Exception:
        # Never log a DM body or route delivery failures to a public channel.
        pass
    finally:
        async with connection(bot.pool) as conn:
            await store.finish(conn,w,token,success,sent)


def listing(rows, now, page):
    ordered = sorted(rows,key=lambda w:(status(w,now)!='watching',w['ends']))
    group = ordered[(page-1)*3:page*3]
    if not group:
        return 'No watches on this page.'
    text = [f'Page {page}/{(len(rows)+2)//3} · cached bids and ends may change']
    for w in group:
        uid = w['data'].get('uid')
        prefs = [name for name,k in [('15m','fifteen'),('5m','five'),('over max','ceiling')] if w[k]]
        text.append(line(w,now)+'\nDM '+(', '.join(prefs) or 'off')+
                    (f' · UID {uid}' if uid else ''))
    text.append('Use /auctionwatch show for details · /valuation · /weaponhistory')
    return '\n'.join(text)


@app.command(description='Privately track auction end times and personal funding. Never places bids.')
@app.describe(auction='Auction ID or credential-free Torn API listing reference',
              end_utc='Optional fallback if lookup unavailable, UTC Unix seconds within 7 days (add only)',
              maximum='Personal maximum in whole dollars, 0 clears',
              committed='Self-reported committed dollars, 0 clears', notes='Private notes, - clears',
              ceiling='DM when the observed bid exceeds your maximum', five='Enable five-minute DM',
              fifteen='Enable fifteen-minute DM (default on)', bid='You report having placed a bid')
@app.checks.cooldown(3, 30, key=lambda i: i.user.id)
async def auctionwatch(interaction: discord.Interaction,
                       action: Literal['add','list','show','update','remove','summary'],
                       auction: str=None, maximum: int=None,
                       purpose: Literal['personal','resale','both','unspecified']=None,
                       bid: bool=None, committed: int=None, notes: str=None,
                       fifteen: bool=None, five: bool=None, ceiling: bool=None,
                       page: app.Range[int,1,10]=1, gbp: bool=False, end_utc: int=None):
    await interaction.response.defer(ephemeral=True)
    user, bot = interaction.user.id, interaction.client
    prefs = dict(maximum=maximum, purpose=purpose, bid=bid, committed=committed,
                 notes=notes, fifteen=fifteen, five=five, ceiling=ceiling)
    try:
        try:
            aid = store.identifier(auction or '') if action not in ('list','summary') else None
        except ValueError:
            from utils.auction_search import HINT
            raise ValueError(HINT) from None
        data = stamp = None
        if end_utc is not None and (action != 'add' or not 0 < end_utc-time.time() <= 7*86400):
            raise ValueError('Use a future UTC Unix timestamp within seven days on add.')
        if action == 'add':
            store.options(None,prefs)
            async with connection(bot.pool) as conn:
                data, stamp = await store.shared(conn,aid)
            if not data or data['ends'] <= time.time() or not 0 <= time.time()-stamp < 900:
                newer = await store.lookup(aid)
                if newer:
                    data, stamp = newer, None
                elif not data and end_utc:
                    data = dict(id=aid, ends=end_utc, name='Unverified auction')
                elif stamp and stamp > time.time():
                    raise ValueError('Invalid publication time. Retry after cache refresh.')
        if action=='add' and not data:
            from utils.auction_search import HINT
            raise ValueError('No active listing verified. '+HINT)
        now = int(time.time())
        async with connection(bot.pool) as conn:
            if action in ('add','update'):
                await store.save(conn,user,aid,now,add=action=='add',data=data,stamp=stamp,**prefs)
            elif action == 'remove':
                await store.remove(conn,user,aid)
            rows = await store.watches(conn,user)
        if action == 'remove':
            text = 'Watch removed.'
        elif action == 'summary':
            text = summary(rows,now,gbp)
        elif action == 'list':
            text = listing(rows,now,page)
        else:
            w = next((r for r in rows if r['auction']==aid),None)
            if not w:
                raise ValueError('Watch not found.')
            text = line(w,now)
            if action == 'show':
                text = message(w,['private details'],now,await valuation(bot,w))
            text += '\nDM · '+(', '.join(k for k in ('fifteen','five','ceiling') if w[k]) or 'off')
            if w['committed']:
                text += f" · reported committed ${w['committed']:,}"
            if w['notes']:
                text += '\n'+safe(w['notes'])
        failures = [str(r['auction']) for r in rows if r['failed'] or r['pending']]
        if failures:
            text = 'DM failed or unconfirmed · #'+', #'.join(failures)+'\n'+text
    except ValueError as exc:
        text = str(exc)
    except Exception:
        text = 'Watch service unavailable. Check your list before retrying.'
    await interaction.followup.send(text[:1950], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


@auctionwatch.error
async def watch_error(interaction, error):
    if not interaction.response.is_done():
        await interaction.response.send_message('Check inputs or retry in 30 seconds.', ephemeral=True)
