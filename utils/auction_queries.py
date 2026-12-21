"""Bounded queries over sale facts. Values never become SQL identifiers."""
import csv
import io
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from statistics import mean, median, quantiles

from utils.auction_analysis import EARLIEST

CSV_MAX = 500
DISPLAY_MAX = 10
STATS_MAX = 10000
SORTS = {'recent': 'ended DESC,id DESC', 'oldest': 'ended,id',
         'highest': 'price DESC,ended DESC,id DESC', 'lowest': 'price,ended DESC,id DESC'}


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc)


def parse_day(value):
    try:
        return datetime.strptime(value, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError('Use UTC dates in YYYY-MM-DD format.') from None


def positive_id(text):
    if not text.isascii() or not text.isdigit() or len(text) > 19 or not 0 < int(text) <= 2**63-1:
        raise ValueError('Use a positive numeric ID.')
    return int(text)


@dataclass
class Filters:
    item: str = None
    category: str = None
    bonus: str = None
    bonus_min: float = None
    bonus_max: float = None
    secondary: str = None
    rarity: str = None
    damage: float = None
    accuracy: float = None
    armour: float = None
    quality: float = None
    min_price: int = None
    max_price: int = None
    min_bids: int = None
    since: str = None
    until: str = None
    days: int = None
    uid: str = None

    def __post_init__(self):
        for field, val in vars(self).items():
            if isinstance(val, str):
                val = ' '.join(val.split())
                if not val or len(val) > 120 or '\x00' in val:
                    raise ValueError('Provide non-empty filters of at most 120 characters.')
                setattr(self, field, val)
            elif val is not None and (not math.isfinite(val) or not 0 <= val <= 2**53-1):
                raise ValueError('Numeric filters must be finite and nonnegative.')
        if self.days is not None and (self.since or not 1 <= self.days <= 10000):
            raise ValueError('Use 1–10000 days or a start date, not both.')
        if not self.bonus and any(x is not None for x in (self.secondary, self.bonus_min, self.bonus_max)):
            raise ValueError('Select the primary bonus before adding a range or second bonus.')
        if self.secondary and self.secondary.casefold() == self.bonus.casefold():
            raise ValueError('Choose two distinct bonuses.')
        for low, high in [(self.bonus_min, self.bonus_max), (self.min_price, self.max_price)]:
            if low is not None and high is not None and low > high:
                raise ValueError('Minimum exceeds maximum.')
        now = datetime.now(timezone.utc)
        if self.until:
            last = parse_day(self.until)
            if last.date() > now.date():
                raise ValueError('End date is in the future.')
            self.end = min(int(last.timestamp())+86400, int(now.timestamp())+1)
        else:
            self.end = int(now.timestamp())+1
        start = int(parse_day(self.since).timestamp()) if self.since else self.end-(self.days or 90)*86400
        self.start = max(start, EARLIEST)
        if self.start >= self.end:
            raise ValueError('Choose an ordered date range within the available history.')
        if self.uid:
            positive_id(self.uid)
        if self.item and self.item.isdigit():
            positive_id(self.item)

    def description(self):
        dates = f'{utc(self.start):%Y-%m-%d} to {utc(self.end-1):%Y-%m-%d} UTC'
        bonus = f'bonus={self.bonus}' if self.bonus else 'all bonus combinations'
        others = [f'{k}={v}' for k, v in vars(self).items() if v is not None
                  and k not in ('since','until','days','start','end','bonus')]
        return ' · '.join([dates, bonus] + others)

    def where(self, *, live=False):
        args = []
        clauses = ['l.observed'] if live else ['f.sold']

        def bind(value):
            args.append(value)
            return '$' + str(len(args))

        if not live:
            clauses.extend(['f.ended >= '+bind(self.start), 'f.ended < '+bind(self.end)])
        if self.item:
            if self.item.isdigit():
                clauses.append('f.item_id='+bind(positive_id(self.item)))
            else:
                clauses.append('lower(f.name)=lower('+bind(self.item)+')')
        if self.category:
            p = bind(self.category)
            clauses.append(f'(lower(f.category)=lower({p}) OR lower(f.subtype)=lower({p}))')
        if self.rarity:
            clauses.append('lower(f.rarity)=lower('+bind(self.rarity)+')')
        if self.uid:
            clauses.append('f.uid='+bind(positive_id(self.uid)))
        for col, op, val in [('price','>=',self.min_price), ('price','<=',self.max_price),
                             ('bids','>=',self.min_bids), ('damage','>=',self.damage),
                             ('accuracy','>=',self.accuracy), ('armour','>=',self.armour),
                             ('quality','>=',self.quality)]:
            if val is not None:
                clauses.append('f.'+col+op+bind(val))
        for primary, title in [(True,self.bonus),(False,self.secondary)]:
            if title is None:
                continue
            relation = ('jsonb_to_recordset(f.bonuses) AS b(title text,value float8)'
                        if live else 'auction_bonus b')
            match = ('' if live else 'b.auction_id=f.id AND ') + 'lower(b.title)=lower('+bind(title)+')'
            if primary and self.bonus_min is not None:
                match += ' AND b.value>='+bind(self.bonus_min)
            if primary and self.bonus_max is not None:
                match += ' AND b.value<='+bind(self.bonus_max)
            clauses.append('EXISTS(SELECT 1 FROM '+relation+' WHERE '+match+')')
        return ' AND '.join(clauses), args


async def find_sales(conn, filters, limit=5, sort='recent', *, stats=False):
    if sort not in SORTS or not 1 <= limit <= (STATS_MAX+1 if stats else CSV_MAX):
        raise ValueError('Invalid sort or result limit.')
    where, args = filters.where()
    order = SORTS[sort]
    columns = 'id,ended,price' if stats else 'f.*'
    sql = f'SELECT {columns} FROM auction_facts f WHERE {where} ORDER BY {order} LIMIT ${len(args)+1}'
    if stats:
        return await conn.fetch(sql, *args, limit, timeout=4)
    return await conn.fetch(f"""
        SELECT s.*, ARRAY(SELECT title || coalesce(' '||value::text,'')
                          FROM auction_bonus WHERE auction_id=s.id ORDER BY slot) AS bonuses
        FROM ({sql}) s ORDER BY {order}
    """, *args, limit, timeout=4)


def describe_sales(rows, end):
    if not rows:
        return None
    prices = [r['price'] for r in rows]
    q1, _, q3 = quantiles(prices, n=4, method='inclusive') if len(rows)>1 else prices*3
    first, last = min(r['ended'] for r in rows), max(r['ended'] for r in rows)
    trend = None
    if last-first >= 14*86400:
        mid = (first+last)/2
        earlier = [r['price'] for r in rows if r['ended'] < mid]
        later = [r['price'] for r in rows if r['ended'] >= mid]
        if min(len(earlier), len(later)) >= 5:
            trend = (median(later)/median(earlier)-1)*100
    return dict(n=len(rows), small=len(rows)<10, minimum=min(prices), maximum=max(prices),
                mean=mean(prices), median=median(prices), q1=q1, q3=q3, latest=last,
                recent=sum(r['ended'] >= end-30*86400 for r in rows), trend=trend)


def price_changes(rows):
    # Input is newest first. Equal timestamps give no reliable transaction ordering.
    return [a['price']-b['price'] if a['ended'] != b['ended'] else None
            for a,b in zip(rows, rows[1:])] + ([None] if rows else [])


def export_csv(rows):
    if len(rows) > CSV_MAX:
        raise ValueError('Export limit exceeded.')
    fields = ('id','ended','item_id','name','category','subtype','uid','rarity','price',
              'bids','damage','accuracy','armour','quality','bonuses')
    buf = io.StringIO(newline='')
    writer = csv.writer(buf)
    writer.writerow(['completed_utc' if f=='ended' else f for f in fields])
    for row in rows:
        values = []
        for key in fields:
            value = row[key]
            if key == 'ended':
                value = utc(value).isoformat()
            elif key == 'bonuses':
                value = ' | '.join(value)
            if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
        if buf.tell() > 1500000:
            raise ValueError('Export too large. Reduce the limit.')
    return buf.getvalue().encode('utf-8-sig')
