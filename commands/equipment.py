"""Formatting only. Keep calculations reusable outside Discord."""
from utils.equipment_history import difference


def sales_line(uid, sale, row=None):
    if not uid:
        return 'UID history unavailable.'
    if not sale:
        return 'No confirmed sales indexed for this UID.'
    last = f"${sale['price']:,}" if sale['price'] is not None else 'ambiguous (same time)'
    noun = 'sale' if sale['n']==1 else 'sales'
    line = f"{sale['n']} confirmed {noun} · last {last} <t:{sale['ended']}:d>"
    if row is not None:
        delta = difference(row,sale,row['stamp'])
        if delta is not None:
            line += f" · vs last {delta:+,} T$"
        else:
            line += ' · comparison unavailable'
    return line


def equipment_text(history,limit):
    lines = [f'UID {history.uid} · '+sales_line(history.uid,history.sale)]
    if not history.events:
        return lines + ['No indexed or retained observations for this UID.']
    versions = [e['data'] for e in reversed(history.events) if e['data']]
    if versions:
        item = max(versions, key=lambda d: sum(d.get(k) is not None for k in
                   ('name','damage','accuracy','armour','quality','rarity')) + bool(d.get('bonuses')))
        stats = [f'{k} {item[k]}' for k in ('damage','accuracy','armour','quality') if item.get(k) is not None]
        bonuses = [b['title'] + (f" {b['value']}" if b.get('value') is not None else '')
                   for b in item.get('bonuses',[])]
        lines.append(' · '.join([item.get('name') or 'Unnamed equipment',item.get('rarity') or 'rarity unknown',
                                 *stats,*bonuses]))
        if item is not versions[0]:
            lines.append('Equipment details from an earlier, more complete observation.')
    lines.extend(history.notes)
    if not history.listings:
        lines.append('No retained live observations.')
    listings = sorted(history.listings,key=lambda r:r['status']!='observed')
    for row in listings[:5]:
        d = row['data']
        label = 'Market' if row['source']=='market' else f"Auction #{row['identity']}"
        state = row['status']
        if state=='observed':
            state = ('ask' if row['source']=='market' else 'bid') + f" ${d['price']:,}"
            delta = difference(d,history.sale,row['stamp'])
            if delta is not None:
                state += f' · vs last sale {delta:+,} T$'
        elif state!='completed record':
            state += ' · outcome unknown'
        lines.append(f"{label} · {state} · source <t:{row['stamp']}:R> · seen <t:{row['last_seen']}:R>")
    if len(history.listings)>5:
        lines.append('Showing five listing states, current observations first.')
    lines.append('Cached watch data · 10 changes per listing · removed after 30 days unseen. '
                 'Trades can be missed. Disappearance alone leaves the outcome unknown.')
    lines.append(f"Newest {min(limit,len(history.events))} events in time order · changes in T$")
    for e in history.events[-limit:]:
        d = e['data']
        ref = 'Market' if e['source']=='market' else f"Auction #{e['identity']}"
        line = f"<t:{e['at']}:f> {ref} · {e['kind']}"
        if e['kind'] in ('sale','ask','bid'):
            line += f" ${d['price']:,}"
        if e['kind']=='bid':
            line += f" ({d['bids']} bids)"
        if e['delta'] is not None:
            line += f" · {e['delta']:+,}"
        if e['linked']:
            line += ' · linked completion'
        lines.append(line)
    return lines
