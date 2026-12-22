"""Explicit private settings. No account API, balance or inventory discovery."""
import math

from commands.opportunities import configure
from utils.auction_queries import positive_id
from utils.currency import convert
from utils.opportunity import policy, SLOTS
from utils.opportunity_alerts import preferences


def setup(s,f):
    action = f['action']
    def amount(k):
        v = f.get(k,'')
        if not v.isascii() or not v.isdecimal() or len(v)>16 or int(v)>10**15:
            raise ValueError('Use nonnegative whole amounts up to one quadrillion.')
        return int(v)

    if action=='preset':
        configure(s,'preset',None,None,{})
    elif action=='account':
        if f.get('player'):
            s['player']=positive_id(f['player'])
        if f.get('available'):
            s['policy']=policy(dict(s.get('policy',{}),available=amount('available')))
        if f.get('budget'):
            s['budget']=amount('budget')
        rates=dict(s.get('goal_rates',{}))
        if f.get('dp_dollars'):
            rates['dollars']=amount('dp_dollars')
        if f.get('gbp_per_25'):
            rates['gbp']=f['gbp_per_25']
        convert(0,rates=rates)
        s['goal_rates']=rates
        for k in ('five','fifteen'):
            if f.get(k) in ('yes','no'):
                s.setdefault('reminders',{})[k]=f[k]=='yes'
        if f.get('destination') in ('off','private'):
            s['alerts']=preferences(dict(s.get('alerts',{}),destination=f['destination']))
    elif action in ('owned','rule'):
        name=f.get('name','').strip()
        group='rules' if action=='rule' else 'owned'
        old=s.get(group,{}).get(name.casefold(),{})
        opts={k:v for k,v in old.items() if k not in ('name','uid','slot')}
        slot=f.get('slot') or old.get('slot')
        if slot not in SLOTS:
            raise ValueError('Choose an equipment slot.')
        for k in ('target','maximum','priority'):
            if f.get(k):
                opts[k]=amount(k)
        if not 1<=opts.get('priority',1)<=100:
            raise ValueError('Choose priority 1 to 100.')
        if opts.get('maximum') and opts.get('target',0)>opts['maximum']:
            raise ValueError('Target exceeds maximum.')
        for k in ('uid','preferred','required','set_name'):
            if f.get(k):
                opts[k]=f[k].strip()
        if old.get('uid') and not f.get('uid'):
            opts['uid']=str(old['uid'])
        for k in ('minimum','preferred_value','armour','damage','accuracy','quality'):
            if f.get(k):
                value=float(f[k])
                if not math.isfinite(value) or not 0<=value<=10**6:
                    raise ValueError('Use finite, nonnegative equipment attributes.')
                opts[k]=value
        for key,threshold in [('required','minimum'),('preferred','preferred_value')]:
            if threshold in opts and not opts.get(key):
                raise ValueError('Enter the matching bonus name.')
        for k in ('equipped','independent_head'):
            if f.get(k) in ('yes','no'):
                opts[k]=f[k]=='yes'
        configure(s,action,name,slot,opts)
    else:
        raise ValueError('Choose an onboarding action.')


def checklist(s):
    rates=convert(0,rates=s.get('goal_rates'))
    defaults=s.get('reminders',{})
    owned=s.get('owned',{})
    rules=s.get('rules',{})
    lines=[f"Self-reported player {s.get('player','optional')} · no account access or cash verification",
           f"Available resale cap {s.get('policy',{}).get('available') if s.get('policy',{}).get('available') is not None else 'unset'} · personal per-item budget {s.get('budget','unset')}",
           f"Goal conversions · T${rates.dollars_per_pack:,}/DP · £{rates.gbp_per_25}/25 · other reports use service rates",
           f"New watch defaults · 15 min {defaults.get('fifteen',True)} · 5 min {defaults.get('five',False)} · opportunity preference {s.get('alerts',{}).get('destination','private')} (silent)"]
    if not rules:
        lines.append('No personal matches until you set targets. The Dexterity preset adds Vanguard, Delta and Marauder targets only.')
    if not owned:
        lines.append('Holdings unknown. Record current equipment such as Dune Vest or Riot Helmet to prevent redundant upgrades.')
    if 'budget' not in s:
        lines.append('Personal budget unset. Only individual target caps apply.')
    lines.append('Higher priorities suppress equal or lower upgrades in that slot. Use separate head rules. Use /equipmentprofile to remove entries.')
    lines.extend(f"{group} · {row['name']} · "+' · '.join(f'{k}={v}' for k,v in row.items() if k!='name')
                 for group,rows in [('Owned',owned),('Target',rules)] for row in rows.values())
    return lines
