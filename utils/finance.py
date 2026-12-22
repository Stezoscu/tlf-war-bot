"""Parallel evidence only. The original Bank and insurance files stay authoritative."""
import asyncio
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

from utils import bank, happy_insurance
from utils.atomic import atomic_open


def journal():
    return Path(bank.BANK_FILE).with_name('seb_receipts.json')


def receipts():
    return json.loads(journal().read_text('utf8')) if journal().exists() else {}


def save(rows):
    with atomic_open(journal()) as f:
        json.dump(rows, f)


def apply(request, actor, owner, category, amount):
    # Synchronous single-writer section like the existing JSON commands.
    rows = receipts()
    key = str(request)
    if key in rows or any(not r['done'] and r['owner']==owner for r in rows.values()):
        return False
    before = bank.get_balance(owner)
    row = rows[key] = dict(owner=owner, actor=actor, category=category, delta=amount,
                           before=before, at=int(time.time()), done=False)
    save(rows)
    bank.update_balance(owner, amount)
    row['done'] = True
    save(rows)
    return True


async def migrate(c):
    async with c.transaction():
        await c.execute('SELECT pg_advisory_xact_lock(810110)')
        await c.execute("""
            CREATE TABLE IF NOT EXISTS seb_opening(
                account bigint PRIMARY KEY, amount numeric NOT NULL,
                imported timestamptz NOT NULL DEFAULT now());
            CREATE TABLE IF NOT EXISTS seb_event(
                request bigint PRIMARY KEY, account bigint NOT NULL REFERENCES seb_opening,
                actor bigint NOT NULL, category text NOT NULL, delta numeric NOT NULL,
                prior numeric NOT NULL, stamp bigint NOT NULL);
            CREATE INDEX IF NOT EXISTS seb_history ON seb_event(account,request DESC);
            CREATE TABLE IF NOT EXISTS xanax_evidence(
                receipt text PRIMARY KEY, sender bigint NOT NULL, stamp bigint NOT NULL,
                coverage_end timestamptz NOT NULL);
            INSERT INTO market_schema_version(version) VALUES(10) ON CONFLICT DO NOTHING;
        """)


async def compare(c):
    balances = bank.load_bank_data()
    rows = receipts()
    opening = {int(k): v for k,v in balances.items() if k.isdecimal() and type(v) is int}
    if len(opening)!=len(balances):
        raise ValueError('Invalid account')
    for r in reversed(list(rows.values())):
        opening[r['owner']] = r['before']
    async with c.transaction():
        await c.executemany('INSERT INTO seb_opening(account,amount) VALUES($1,$2) ON CONFLICT DO NOTHING',
                            list(opening.items()))
        await c.executemany('INSERT INTO seb_event VALUES($1,$2,$3,$4,$5,$6,$7) ON CONFLICT DO NOTHING',
            [(int(k),r['owner'],r['actor'],r['category'],r['delta'],r['before'],r['at'])
             for k,r in rows.items() if r['done']])
        totals = await c.fetch("""SELECT account, amount+coalesce(sum(delta),0) AS balance
            FROM seb_opening LEFT JOIN seb_event USING(account) GROUP BY account,amount""")
        expected = {int(k):v for k,v in balances.items()}
        actual = {r['account']:r['balance'] for r in totals}
        return (sum(expected.get(k)!=actual.get(k) for k in expected.keys() | actual.keys()),
                sum(not r['done'] for r in rows.values()))


async def insurance(c):
    p = Path(happy_insurance.HAPPY_INSURANCE_LOG_FILE)
    if not p.exists():
        return
    seen = Counter()
    values = []
    for entry in json.loads(p.read_text('utf8')):
        digest = hashlib.sha256(json.dumps(entry,sort_keys=True).encode()).hexdigest()
        seen[digest] += 1
        values.append((f'{digest}-{seen[digest]}',entry['sender_id'],entry['timestamp'],entry['coverage_end']))
    await c.executemany("""INSERT INTO xanax_evidence VALUES($1,$2,$3,$4::text::timestamptz)
                           ON CONFLICT DO NOTHING""",values)


async def monitor(pool):
    ready = False
    while True:
        try:
            async with pool.acquire() as c:
                if not ready:
                    await migrate(c)
                    ready = True
                mismatch, pending = await compare(c)
                print('Bank comparison differences', mismatch, 'pending', pending)
        except Exception:
            print('Bank comparison unavailable')
        try:
            async with pool.acquire() as c:
                await insurance(c)
        except Exception:
            print('Insurance comparison unavailable')
        await asyncio.sleep(300)


async def history(c,owner):
    return await c.fetch("""SELECT request,category,delta,stamp FROM seb_event
        WHERE account=$1 ORDER BY stamp DESC,request DESC LIMIT 10""",owner)
