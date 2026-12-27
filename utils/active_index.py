"""Current-only ongoing auction publications. Never publish absences or queue valuations."""
import asyncio
import time
from collections import OrderedDict

from utils import auction_search as finder
from utils.auction_analysis import integer
from utils.market_source import continuation, equipment, require, remember_seller

# Same supplementary window as Find. Leave at least seven process calls for priority workloads.
def admit(background):
    now=time.monotonic()
    while finder.REQUESTS and now-finder.REQUESTS[0]>=60:
        finder.REQUESTS.popleft()
    if len(finder.REQUESTS)>=(4 if background else 5) or sum(
            now-t<60 for t in finder.client.calls)>=(18 if background else 23):
        return False
    finder.REQUESTS.append(now)
    return True


async def page(item,cursor):
    async with finder.LOCK:
        if not admit(item is None):
            return None
        flag=finder.live_scan.set(True)
        try:
            return await finder.retrieve(item,cursor)
        finally:
            finder.live_scan.reset(flag)


async def publication(item=None,fetch=page):
    """Only terminal, consistent snapshots establish uniqueness. Never follow supplied URLs."""
    start=time.monotonic()
    cursor=stamp=None
    entries={}
    rows={}
    for i in range(2 if item else 32):
        if i and not item:
            await asyncio.sleep(15.2)
        data=await fetch(item,cursor)
        while data is None and not item and time.monotonic()-start<600:
            await asyncio.sleep(6)
            data=await fetch(item,cursor)
        require(data is not None)
        batch=data['auctionhouse']
        links=data['_metadata']['links']
        current=integer(data['auctionhouse_timestamp'])
        require(current and 0<=time.time()-current<=1800 and data['auctionhouse_delay']==900)
        require(stamp in (None,current) and isinstance(batch,list) and len(batch)<=100)
        stamp=current
        if cursor is None:
            require(links['prev'] is None)
        else:
            require(batch and batch[0]['id'] in rows and batch[0]['timestamp']==cursor)
        boundary=cursor or 0
        seen=set()
        for raw in batch:
            model=integer(raw['item']['id'])
            require(model and (not item or model==item))
            row=equipment('auction',model,raw,None)
            aid=row['id']
            require(aid not in seen and row['ends']>=boundary)
            seen.add(aid)
            boundary=row['ends']
            if aid in entries:
                require(entries[aid]==raw and boundary==cursor)
            entries[aid]=raw
            rows[aid]=dict(row,source='auction',identity=aid,stamp=stamp,error=False)
        if links['next'] is None:
            total=data['_metadata'].get('total')
            require(total is None or total==len(rows))
            require(len(batch)<100 or total==len(rows))
            for raw in entries.values():
                remember_seller(raw,stamp)
            return stamp,rows,i+1
        cursor=continuation(links['next'],'auction',item,cursor,batch,None)
    raise ValueError('Partial publication')


class Index:
    def __init__(self):
        self.stamp=0
        self.models={}
        self.targets=OrderedDict()
        self.attempts={}
        self.lock=asyncio.Lock()

    def publish(self,stamp,rows):
        require(stamp>=self.stamp)
        models={}
        for aid,x in rows.items():
            models.setdefault(x['item_id'],{})[aid]=dict(x,origin='global')
        self.models=models
        self.stamp=stamp
        self.targets=OrderedDict((k,v) for k,v in self.targets.items() if v[0]>stamp)

    def scope(self,item,now):
        stamp,rows=self.targets.get(item,(0,{}))
        if self.stamp>=stamp:
            stamp,rows=self.stamp,self.models.get(item,{})
        if 0<=now-stamp<=1800:
            return stamp,rows
        return 0,{}

    def candidates(self,row,items,now):
        if row['source']!='auction':
            return items.values()
        item=row.get('item_id')
        if not item:
            ids={i for i in self.models.keys()|self.targets.keys()
                 if any(x['name'].casefold()==row['name'].casefold()
                        for x in self.scope(i,now)[1].values())}
            if len(ids)!=1:
                return items.values()
            item=next(iter(ids))
        stamp,scope=self.scope(item,now)
        if not stamp:
            return items.values()
        # Merge by auction, never by model or price. A missing entry in a newer
        # snapshot must not resurrect a previously observed auction.
        merged=dict(scope)
        for (source,aid),x in items.items():
            if source!='auction' or x['item_id']!=item:
                continue
            old=merged.get(aid)
            if old and (x.get('conflict') or any(old.get(k)!=x.get(k) for k in
                    ('uid','damage','accuracy','armour','quality','rarity','bonuses'))):
                merged[aid]=dict(old,conflict=True)
            elif x['stamp']>stamp or (old and x['stamp']==stamp and not x.get('error')):
                merged[aid]=x
        return merged.values()

    async def target(self,item,*,missing=False):
        async with self.lock:
            now=int(time.time())
            stamp,_=self.scope(item,now)
            if stamp and (not missing or stamp>self.stamp):
                return
            self.attempts={i:t for i,t in self.attempts.items() if t>now}
            if item in self.attempts:
                return
            self.attempts[item]=now+60
            stamp,rows,_=await publication(item)
            self.attempts[item]=max(now+60,stamp+1800)
            if stamp>self.stamp:
                self.targets[item]=(stamp,{k:dict(v,origin='targeted') for k,v in rows.items()})
                while len(self.targets)>24:
                    self.targets.popitem(last=False)

    async def run(self):
        # Admission already yields to priority workloads. Start warming on boot.
        await asyncio.sleep(5)
        while True:
            start=time.monotonic()
            try:
                stamp,rows,pages=await asyncio.wait_for(publication(),610)
                self.publish(stamp,rows)
                try:
                    from utils.manual_research import prepare,maintenance
                    current=int(time.time())
                    live={k:x for k,x in rows.items() if x['ends']>current}
                    ranked,covered,ms = await asyncio.to_thread(prepare,live)
                    if maintenance(current)=='expired':
                        covered=0
                    print(f'Manual ranked={ranked} covered={covered} milliseconds={ms} '
                          f'refresh={maintenance(time.time())}',flush=True)
                except Exception as exc:
                    print(f'Manual research deferred {type(exc).__name__}',flush=True)
                print(f'Active index rows={len(rows)} models={len(self.models)} pages={pages} '
                      f'age={int(time.time()-stamp)} seconds={round(time.monotonic()-start)}',flush=True)
                delay=max(60,stamp+1805-time.time())
            except Exception as exc:
                print(f'Active index deferred {type(exc).__name__}',flush=True)
                # A rollover invalidates the whole walk. Restart under the same
                # rolling quota instead of adding a long blind period on cold boot.
                delay=16 if isinstance(exc,ValueError) and not self.scope(None,time.time())[0] else 75
            await asyncio.sleep(delay)


active=Index()
