"""Continuous completed auctions. One session lock, two independent scan positions."""
import asyncio
import hashlib
import json
import os
import time
from dataclasses import dataclass
from urllib.parse import urlencode

from constants import get_api_key
from utils.api import TornError, TornResponseError, client
from utils.auctions import PAGE_SIZE, cursor_for, parse_page, validate_progress

LOCK_ID = 810103
MAX_ID = 2**63 - 1


@dataclass(frozen=True)
class Settings:
    poll: int = 60
    page: int = 30
    overlap: int = 3600
    lookback: int = 172800
    reconcile: int = 86400
    retry: int = 60
    retry_max: int = 300
    warn: int = 3
    stale: int = 300
    future: int = 60
    earliest: int = 0
    anchor_id: int = 0
    anchor_ts: int = 0

    @classmethod
    def load(cls):
        values = {}
        for field, default in vars(cls()).items():
            name = 'AUCTION_' + field.upper()
            raw = os.getenv(name) or str(default)
            if not raw.isascii() or not raw.isdigit() or len(raw) > 19:
                raise ValueError(name)
            value = int(raw)
            maximum = MAX_ID if field == 'anchor_id' else 253402300799 if not default else 31536000
            if value > maximum or (default and not value):
                raise ValueError(name)
            values[field] = value
        cfg = cls(**values)
        if (min(cfg.page, cfg.poll, cfg.retry) < 30 or cfg.retry_max < cfg.retry
                or cfg.lookback < cfg.overlap or cfg.reconcile < cfg.poll
                or cfg.future > 300 or cfg.stale < cfg.poll):
            raise ValueError('auction timing limits')
        return cfg


def auction_key():
    return os.getenv('TORN_API_KEY_AUCTIONS') or get_api_key('items')


class Gap(Exception):
    """Only constant, credential-free diagnostics may be passed here."""


def inspect_page(data, state, floor, now, cfg):
    records = data.get('auctionhouse')
    if isinstance(records, list):
        if len(records) > PAGE_SIZE:
            raise Gap('oversized page')
        for row in records:
            if not isinstance(row, dict) or type(row.get('id')) is not int or not 0 < row['id'] <= MAX_ID:
                raise Gap('invalid auction ID')
            ts = row.get('timestamp')
            if type(ts) is not int or not cfg.earliest <= ts <= now + cfg.future:
                raise Gap('timestamp outside approved range')
    try:
        rows, nxt = parse_page(data)
        validate_progress(cursor_for(state['cursor_to']), rows, nxt)
    except TornError as exc:
        raise Gap('pagination stalled' if 'stalled' in str(exc) else 'invalid page or pagination') from None
    except (ValueError, TypeError, UnicodeError):
        raise Gap('malformed cursor') from None
    if not rows:
        raise Gap('empty page before coverage boundary')
    newest, oldest = records[0]['timestamp'], records[-1]['timestamp']
    if state['recovery_head'] and not cfg.earliest <= state['recovery_head'] <= now + cfg.future:
        raise Gap('saved head outside approved range')
    if state['cursor_to'] is not None and newest != state['cursor_to']:
        raise Gap('missing inclusive boundary')
    if state['cursor_to'] is None and newest < (state['covered_through'] or 0):
        raise Gap('latest page behind trusted coverage')
    if oldest >= floor and nxt is None:
        raise Gap('early terminal page before coverage boundary')
    return newest, oldest


def safe_evidence(obj, secret):
    # Never persist API metadata links or request credentials in anomaly evidence.
    if isinstance(obj, dict):
        return {k: safe_evidence(v, secret) for k, v in obj.items()
                if k.lower() not in {'key', 'token', 'authorization', '_metadata', 'api_key'}}
    if isinstance(obj, list):
        return [safe_evidence(v, secret) for v in obj]
    if isinstance(obj, str):
        if 'key=' in obj.lower():
            return '[redacted]'
        return obj.replace(secret, '[redacted]') if secret else obj
    return obj


async def anomaly(conn, category, reason, record, cursor=None):
    aid = record.get('id') if isinstance(record, dict) else None
    if type(aid) is not int or not 0 < aid <= MAX_ID:
        aid = None
    evidence = json.dumps(safe_evidence(record, auction_key()), sort_keys=True)
    fingerprint = hashlib.sha256(f'{category}:{reason}:{cursor}:{evidence}'.encode()).hexdigest()
    await conn.execute("""
        INSERT INTO auction_anomaly(fingerprint,auction_id,category,reason,evidence)
        VALUES($1,$2,$3,$4,$5::jsonb)
        ON CONFLICT(fingerprint) DO UPDATE SET last_seen=now(),
            observations=auction_anomaly.observations+1
    """, fingerprint, aid, category, reason, evidence)


async def store_rows(conn, records):
    payload = json.dumps(records)
    added = await conn.fetchval("""
        WITH added AS (
            INSERT INTO auction_raw(id,payload)
            SELECT (r->>'id')::bigint,r FROM jsonb_array_elements($1::jsonb) r
            ON CONFLICT(id) DO NOTHING RETURNING id
        ) SELECT count(*) FROM added
    """, payload)
    conflicts = await conn.fetch("""
        SELECT r::text AS observed, a.payload->'timestamp' IS DISTINCT FROM r->'timestamp' AS changed
        FROM jsonb_array_elements($1::jsonb) r
        JOIN auction_raw a ON a.id=(r->>'id')::bigint WHERE a.payload <> r
    """, payload)
    for conflict in conflicts:
        await anomaly(conn, 'conflict', 'timestamp changed' if conflict['changed']
                      else 'payload changed', json.loads(conflict['observed']))
    return added, len(conflicts), any(c['changed'] for c in conflicts)


async def failure(conn, stream, reason, observed=False, anomalies=0):
    return await conn.fetchval("""
        UPDATE auction_live_state SET failures=failures+1,last_error=$2,
            last_response_at=CASE WHEN $3 THEN now() ELSE last_response_at END,
            anomalies=anomalies+$4 WHERE stream=$1 RETURNING failures
    """, stream, reason, observed, anomalies)


async def bootstrap(conn, cfg):
    if not await conn.fetchval('SELECT complete FROM auction_backfill WHERE id=1'):
        return 'waiting for historical completion'
    if not 0 < cfg.earliest <= int(time.time()):
        return 'approved earliest timestamp required'
    covered = await conn.fetchval(
        "SELECT covered_through FROM auction_live_state WHERE stream='primary'")
    if covered is None:
        if not (cfg.anchor_id and cfg.earliest + cfg.lookback < cfg.anchor_ts <= int(time.time())):
            return 'approved historical anchor required'
        if not await conn.fetchval("""
            SELECT EXISTS(SELECT 1 FROM auction_raw WHERE id=$1
                AND payload->'timestamp'=to_jsonb($2::bigint) AND payload->'id'=to_jsonb($1::bigint))
        """, cfg.anchor_id, cfg.anchor_ts):
            return 'historical anchor mismatch'
        await conn.execute("""
            UPDATE auction_live_state SET covered_through=$1, anchor_id=$2, anchor_ts=$1,
                expected=jsonb_build_array(jsonb_build_array($2::bigint,$1::bigint))
            WHERE stream='primary' AND covered_through IS NULL
        """, cfg.anchor_ts, cfg.anchor_id)
    elif not cfg.earliest + cfg.lookback < covered <= int(time.time()) + cfg.future:
        return 'review coverage and timestamp settings'
    return None


def continuity(state, records, cfg, done):
    """Track exact pairs. Freeze the next cycle's candidates from this scan's head."""
    expected = json.loads(state['expected'])
    seen = json.loads(state['seen'])
    pairs = [[row['id'], row['timestamp']] for row in records]
    for pair in expected:
        if pair in pairs and pair not in seen:
            seen.append(pair)
    # Equality is inclusive: a tie may still arrive on the following page.
    missing = [p for p in expected if p not in seen and (done or p[1] > pairs[-1][1])]
    if state['cursor_to'] is None:
        eligible = [p for p in pairs if p[1] >= pairs[0][1] - cfg.overlap]
        candidates = sorted(eligible, key=lambda p: (-p[1], p[0]))[:3]
    else:
        candidates = json.loads(state['candidates'])
    return seen, candidates, missing


async def scan(conn, stream, cfg, fetch):
    """Return next delay. Only the session holding LOCK_ID may call this method."""
    state = await conn.fetchrow("""
        UPDATE auction_live_state SET last_attempt_at=now() WHERE stream=$1 RETURNING *
    """, stream)
    primary = stream == 'primary'
    floor = state['recovery_floor']
    if primary:
        expected = json.loads(state['expected'])
        if not expected or (state['cursor_to'] and not json.loads(state['candidates'])):
            return backoff(cfg, await failure(conn, stream, 'continuity evidence unavailable'))
        if floor is None:
            # Never drop a persisted witness if the configured overlap shrinks.
            floor = min(state['covered_through'] - cfg.overlap, min(ts for _, ts in expected))
    try:
        data = await fetch(cursor_for(state['cursor_to']) + '&' +
                           urlencode({'key': auction_key() or ''}))
    except TornError as exc:
        reason = ('authentication blocked' if not auction_key() or auction_key() in client.rejected_keys
                  or str(exc) == 'Torn API error code 2' else 'Torn request failed')
        attempts = await failure(conn, stream, reason, isinstance(exc, TornResponseError))
        return backoff(cfg, attempts)

    # A received response remains observable even if the subsequent page transaction rolls back.
    await conn.execute("UPDATE auction_live_state SET last_response_at=now() WHERE stream=$1", stream)
    now = int(time.time())
    if floor is None:
        floor = now - cfg.lookback
        # A stale first page cannot establish a complete reconciliation window.
        covered = await conn.fetchval(
            "SELECT covered_through FROM auction_live_state WHERE stream='primary'")
        state = dict(state, covered_through=covered)
    async with conn.transaction():
        try:
            newest, oldest = inspect_page(data, state, floor, now, cfg)
        except Gap as exc:
            records = data.get('auctionhouse')
            evidence = records if isinstance(records, list) and records else [records]
            if str(exc) == 'timestamp outside approved range':
                evidence = [r for r in evidence if isinstance(r, dict) and (
                    type(r.get('timestamp')) is not int or
                    not cfg.earliest <= r['timestamp'] <= now + cfg.future)]
            for record in evidence:
                await anomaly(conn, 'coverage', str(exc), record, state['cursor_to'])
            attempts = await failure(conn, stream, str(exc), anomalies=len(evidence))
            return backoff(cfg, attempts)

        records = data['auctionhouse']
        added, conflicts, blocked = await store_rows(conn, records)
        await conn.execute("""
            UPDATE auction_live_state SET pages=pages+1,
                latest_observed=greatest(latest_observed,$2),inserted=inserted+$3,
                duplicates=duplicates+$4, conflicts=conflicts+$5, anomalies=anomalies+$5
            WHERE stream=$1
        """, stream, newest, added, len(records)-added, conflicts)
        if blocked:
            return backoff(cfg, await failure(conn, stream, 'conflicting auction timestamp'))

        # Strictly cross the floor so all IDs tied at its timestamp are considered.
        done = oldest < floor
        if primary:
            seen, candidates, missing = continuity(state, records, cfg, done)
            if missing:
                for aid, ts in missing:
                    await anomaly(conn, 'coverage', 'missing continuity witness',
                                  {'id': aid, 'timestamp': ts, 'through': state['covered_through']})
                attempts = await failure(conn, stream, 'missing continuity witness',
                                         anomalies=len(missing))
                return backoff(cfg, attempts)
            # Commit evidence with the cursor. Only a completed cycle can rotate
            # witnesses. The next request starts with a fresh observation set.
            await conn.execute("""
                UPDATE auction_live_state SET seen=$1::jsonb, candidates=$2::jsonb,
                    last_verified=CASE WHEN $3 THEN expected ELSE last_verified END,
                    expected=CASE WHEN $3 THEN $4::jsonb ELSE expected END
                WHERE stream='primary'
            """, json.dumps([] if done else seen), json.dumps([] if done else candidates),
                done, json.dumps(candidates))
        head = state['recovery_head'] or newest
        follow_up = state['follow_up'] or (
            primary and not state['cursor_to'] and oldest >= state['covered_through']
        )
        await conn.execute("""
            UPDATE auction_live_state SET failures=0, follow_up=$7,last_error=NULL,
                last_valid_page_at=now(),
                recovery_floor=$2,recovery_head=$3,cursor_to=$4,
                covered_through=CASE WHEN $5 AND stream='primary' THEN greatest(covered_through,$6) ELSE covered_through END,
                last_completed_at=CASE WHEN $5 THEN now() ELSE last_completed_at END
            WHERE stream=$1
        """, stream, None if done else floor, None if done else head,
            None if done else oldest, done, min(head, now), follow_up and not done)
    if not done:
        return cfg.page
    if not primary:
        return cfg.reconcile
    if follow_up:
        return 0
    return cfg.poll


def backoff(cfg, failures):
    return min(cfg.retry_max, cfg.retry * 2**min(20, failures-1))


class Worker:
    def __init__(self):
        self.task = None
        self.status = 'disabled'
        self.enabled = False
        self.cfg = Settings()
        self.started_at = None

    def start(self, pool):
        if self.task and not self.task.done():
            return
        self.enabled = os.getenv('AUCTION_CONTINUOUS_ENABLED', '0') == '1'
        if not self.enabled:
            return
        if pool is None:
            self.status = 'database unavailable'
            return
        try:
            self.cfg = Settings.load()
        except ValueError as exc:
            self.status = 'invalid configuration: ' + str(exc)
            return
        self.status = 'starting'
        self.started_at = time.time()
        self.task = asyncio.create_task(self.run(pool))

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.status = 'stopped'

    async def run(self, pool):
        failures = 0
        while True:
            try:
                # asyncpg releases session advisory locks on pool reset. Holding one
                # connection keeps ownership across HTTP calls without an open transaction.
                async with pool.acquire(timeout=10) as conn:
                    if await conn.fetchval('SELECT pg_try_advisory_lock($1)', LOCK_ID):
                        self.status = await bootstrap(conn, self.cfg)
                        if not self.status:
                            self.status = 'running'
                            await self.schedule(conn)
                    else:
                        self.status = 'standby (another owner)'
                failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failures += 1
                self.status = f'worker retry {failures} ({type(exc).__name__})'
                print('Auction ' + self.status)
            await asyncio.sleep(backoff(self.cfg, max(1, failures)))

    async def schedule(self, conn):
        cfg = self.cfg
        due = {'primary': 0, 'reconcile': float('inf')}
        while True:
            stream = min(due, key=due.get)
            await asyncio.sleep(max(0, due[stream]-time.monotonic()))
            delay = await scan(conn, stream, cfg, client.get)
            now = time.monotonic()
            due[stream] = now + delay
            if delay == 0:
                # A catch-up scan must be followed immediately by a head request.
                due['reconcile'] = max(now + cfg.page, due['reconcile'])
                continue
            if stream == 'primary' and due['reconcile'] == float('inf'):
                remaining = await conn.fetchval("""
                    SELECT CASE WHEN cursor_to IS NOT NULL OR last_completed_at IS NULL THEN 0
                        ELSE $1::int - extract(epoch FROM now()-last_completed_at)::float8 END
                    FROM auction_live_state WHERE stream='reconcile'
                    AND EXISTS (SELECT 1 FROM auction_live_state WHERE stream='primary'
                                AND last_completed_at IS NOT NULL)
                """, cfg.reconcile)
                if remaining is not None:
                    due['reconcile'] = now + remaining
            # Bound combined workload, including when both scans are due.
            await asyncio.sleep(cfg.page)

    def summary(self):
        status = self.status
        if self.task and self.task.done() and status != 'stopped':
            status = 'unexpected termination'
        suspended = bool(auction_key() and auction_key() in client.rejected_keys)
        return f"Continuous {'enabled' if self.enabled else 'disabled'} | {status} | auth suspended {suspended}"

    def health(self, rows):
        def age(dt):
            return f'{int(time.time()-dt.timestamp())}s ago' if dt else 'never'

        def utc(ts):
            return time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(ts)) if ts else '-'

        lines = []
        for row in rows:
            primary = row['stream'] == 'primary'
            mode = ('recovering' if row['cursor_to'] else 'monitoring'
                    if row['last_completed_at'] else 'pending') if primary else (
                        'in progress' if row['cursor_to'] else 'scheduled')
            last = row['last_valid_page_at']
            reference = last.timestamp() if last else self.started_at
            stale = (self.enabled and reference is not None and (primary or row['cursor_to'])
                     and time.time() - reference >= self.cfg.stale)
            warning = ' WARNING' if row['failures'] >= self.cfg.warn else ''
            if row['last_error']:
                mode = 'BLOCKED recovery' if primary else 'BLOCKED reconciliation'
            if row['cursor_to'] or row['last_error'] or not row['last_completed_at']:
                mode += ' | coverage incomplete'
            lines.append(f"{row['stream']} {mode}{warning} | response {age(row['last_response_at'])}"
                         f" | valid page {age(last)}{' STALE' if stale else ''}"
                         f" | completed scan {age(row['last_completed_at'])}"
                         f" | newest {utc(row['latest_observed'])}")
            if primary:
                lines.append(f"Trusted through {utc(row['covered_through'])}"
                             f" | witnesses {len(json.loads(row['seen']))}/{len(json.loads(row['expected']))}"
                             f" | last verified {len(json.loads(row['last_verified']))}")
            if row['cursor_to']:
                lines.append(f"Head {utc(row['recovery_head'])} cursor {utc(row['cursor_to'])}"
                             f" floor {utc(row['recovery_floor'])}")
            lines.append(f"Pages {row['pages']} | new {row['inserted']} | duplicates {row['duplicates']}"
                         f" | anomalies {row['anomalies']} incl conflicts {row['conflicts']}"
                         f" | failures {row['failures']} {row['last_error'] or ''}")
        return '\n'.join(lines)
