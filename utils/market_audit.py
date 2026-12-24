"""Manual aggregate-only release smoke. No provider calls, no Discord or private profile output."""
import asyncio
import os
import time

import asyncpg

from utils import discovery, opportunity_store, marketplace
from utils.dashboard_views import page


async def audit(c):
    async with c.transaction(readonly=True,isolation='repeatable_read'):
        await c.execute("SET LOCAL statement_timeout='3s'")
        now=int(time.time())
        counts=await c.fetch("""SELECT source,count(*) AS watched,count(*) FILTER(WHERE error IS NULL) AS complete,
            count(*) FILTER(WHERE error IS NULL AND $1-stamp BETWEEN 0 AND
            CASE WHEN source='auction' THEN 1800 ELSE 7200 END) AS fresh
            FROM market_scan JOIN market_watch USING(item_id) WHERE enabled GROUP BY source""",now)
        print('schema',await c.fetchval('SELECT max(version) FROM market_schema_version'))
        for r in counts:
            print(r['source'],'monitored complete fresh',r['watched'],r['complete'],r['fresh'])
        start=time.monotonic()
        rows=await discovery.population(c,0,now)
        print('population',len(rows),'evaluations',sum(bool(r['d']) for r in rows),
              'ms',round((time.monotonic()-start)*1000))
        monitored={r['item_id'] for r in await c.fetch('SELECT item_id FROM market_watch WHERE enabled')}
        for bonus in ('Stricken','Warlord','Revitalize'):
            q=dict(bonus=bonus,category='weapon')
            start=time.monotonic()
            sales=await discovery.history(c,q,now)
            hits=[r for r in rows if discovery.accepts(r,q,now)]
            print(bonus,'sample sales',len(sales),'monitored sales models',len({x['item_id'] for x in sales}&monitored),
                  'sample models',len({x['item_id'] for x in sales}),'live',len(hits),
                  'valued',sum(bool(r['e'].get('fair')) for r in hits),'ms',round((time.monotonic()-start)*1000))
        for view in ('Find','Today','Weapons','Strategy','Saved','Compare','Changes'):
            start=time.monotonic()
            html=await page(c,0,'offline',dict(view=view,bonus='Stricken'))
            print(view,'bytes',len(html.encode()),'ms',round((time.monotonic()-start)*1000))
        print('peak_kib',opportunity_store.peak_kib())


async def main():
    c=await asyncpg.connect(os.environ['DATABASE_URL'],timeout=5)
    try:
        await audit(c)
    finally:
        await c.close()


if __name__=='__main__':
    try:
        asyncio.run(main())
    except Exception as exc:
        print('Audit incomplete',type(exc).__name__)
        raise SystemExit(1)
