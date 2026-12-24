"""Private acquisition plan. Never changes resale rules, existing holdings or ledger."""
import json
import math
import re

CATEGORIES = 'weapon primary secondary melee armour'.split()
SLOTS = 'head hands feet legs body'.split()
TEXT = 'id model role bonus second preferred rarity set slot category mode'.split()
MONEY = 'target maximum uid'.split()
STATS = 'minimum upper preferred_value damage accuracy armour quality second_min'.split()
FIELDS = TEXT + MONEY + STATS + ['priority','equipped']
EMPTY = dict(version=1,owned=[],targets=[])


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    check(len(dict(pairs))==len(pairs),'Duplicate JSON key.')
    return dict(pairs)


def validate(doc):
    check(isinstance(doc,dict) and set(doc)<=set(EMPTY)|{'budget'} and type(doc.get('version')) is int
          and doc['version']==1,'Expected version 1 with owned, targets and optional budget.')
    check('budget' not in doc or type(doc['budget']) is int and 0<doc['budget']<=10**15,'Invalid budget.')
    ids, uids = set(), set()
    for kind in ('owned','targets'):
        rows=doc.get(kind)
        check(isinstance(rows,list) and len(rows)<=40,'Provide owned and targets arrays, at most 40 each.')
        for i,r in enumerate(rows):
            label=f'{kind} {i+1} · '
            check(isinstance(r,dict) and set(r)<=set(FIELDS),label+'Unknown field or invalid record.')
            for k,v in r.items():
                if k in TEXT:
                    ok=isinstance(v,str) and 0<len(v)<=64 and v==v.strip() and v.isprintable()
                elif k in MONEY:
                    ok=type(v) is int and 0<v<=10**15
                elif k in STATS:
                    ok=type(v) in (float,int) and 0<=v<=100000 and math.isfinite(v)
                elif k=='priority':
                    ok=type(v) is int and 1<=v<=100
                else:
                    ok=type(v) is bool
                check(ok,label+'Invalid '+k)
            key=r.get('id','')
            check(re.fullmatch('[a-z0-9_-]{1,40}',key) and key not in ids,label+'Missing, invalid or duplicate id.')
            ids.add(key)
            check(r.get('category') in CATEGORIES and ('slot' not in r or
                  r['category']=='armour' and r['slot'] in SLOTS),label+'Check category or armour slot.')
            if kind=='owned':
                check('model' in r and not set(r).intersection(('mode','maximum','target')),label+'Provide owned model without purchase terms.')
            else:
                check(r.get('mode') in ('additional','replacement') and 'equipped' not in r,label+'Specify additional or replacement.')
            if 'uid' in r:
                check(r['uid'] not in uids,label+'Duplicate UID.')
                uids.add(r['uid'])
            check(r.get('target',0)<=r.get('maximum',10**15) and r.get('minimum',0)<=r.get('upper',100000),
                  label+'Inverted price or percentage bounds.')
            check(('bonus' in r or not set(r).intersection(('minimum','upper','second'))) and
                  ('second' in r or 'second_min' not in r) and ('preferred' in r or 'preferred_value' not in r)
                  and ('second' not in r or r['second'].casefold()!=r['bonus'].casefold()),label+'Check bonus names.')
    check(len(json.dumps(doc,ensure_ascii=False))<=24000,'Plan too large. Limit 24,000 characters.')
    return doc


def proposed(old,raw,mode):
    try:
        incoming=validate(json.loads(raw,object_pairs_hook=unique))
    except (json.JSONDecodeError,RecursionError):
        raise ValueError('Invalid JSON structure.') from None
    check(mode in ('merge','replace'),'Choose merge or replace.')
    if mode=='replace':
        return incoming
    result={**old,**incoming}
    for key in ('owned','targets'):
        result[key]=list({r['id']:r for r in old[key]+incoming[key]}.values())
    return validate(result)


def category(x):
    value=(x.get('category') or '').casefold().replace('armor','armour')
    return next((k for k in CATEGORIES[1:] if k in value),value)


def matches(x,q):
    name=x['name'].casefold()
    cat=category(x)
    if q.get('category')=='weapon':
        if cat not in ('primary','secondary','melee','weapon'):
            return False
    elif q.get('category') and cat!=q['category']:
        return False
    if q.get('model') and q['model'].casefold()!=name:
        return False
    if q.get('uid') and q['uid']!=x.get('uid'):
        return False
    if q.get('set') and not name.startswith(q['set'].casefold()+' '):
        return False
    if q.get('slot'):
        terms=dict(head='helmet respirator mask head',hands='gloves hands',body='body vest chest',
                   legs='pants legs trousers',feet='boots feet')
        if not any(t in (name+' '+(x.get('subtype') or '').lower()) for t in terms[q['slot']].split()):
            return False
    if q.get('rarity') and q['rarity'].casefold()!=(x.get('rarity') or '').casefold():
        return False
    for k in ('damage','accuracy','armour','quality'):
        if k in q and (x.get(k) is None or x[k]<q[k]):
            return False
    for key,lo,hi in [('bonus','minimum','upper'),('second','second_min',None)]:
        if key in q and not any(b['title'].casefold()==q[key].casefold() and
                (lo not in q or b.get('value') is not None and b['value']>=q[lo]) and
                (hi not in q or b.get('value') is not None and b['value']<=q[hi]) for b in x.get('bonuses',[])):
            return False
    return True


def plans(x,settings):
    plan=settings.get('strategy',EMPTY)
    if x.get('uid') and any(r.get('uid')==x['uid'] for r in plan['owned']+list(settings.get('owned',{}).values())):
        return []
    rows=[]
    for r in plan['targets']:
        if matches(x,r):
            caps=[v for v in (plan.get('budget'),settings.get('budget'),r.get('maximum')) if v is not None]
            rows.append((r,min(caps) if caps else None))
    return sorted(rows,key=lambda pair:-pair[0].get('priority',1))
