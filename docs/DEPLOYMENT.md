# Release operations

0.13.0-rc.9 · Update desktop and PDA to 0.13.8 from the existing URL. Check Recent diagnostics for clean model names and compare verified rows, values and limits independently. No schema, model or settings change. [Release notes](releases/v0.13.0-rc.9.md).

0.13.0-rc.3 · Install 0.13.2 in place. Verify threshold boundaries, watch controls and refresh status. [Model maintenance](releases/v0.13.0-rc.3.md) stays offline. No schema or variable changes.

0.13.0-rc.2 · Update MI in place to 0.13.1. Check Overlay assess status, timing, index age and prediction counters. No configuration or schema change.

0.13.0-rc.1 · Update the userscript in place to 0.13.0. Check Manual ranked publication counters and Details. No configuration or migration. Refresh the [offline fit](releases/v0.13.0.md) before 24 February 2027.

0.12.0-rc.3 · Update the userscript in place to 0.12.2. Expand close sales on a ranked auction. Check repeat UID labels and preserved watch controls. No schema or configuration changes.

0.12.0-rc.2 · Update userscript to 0.12.1 in place. No schema or settings changes. Verify maximum and headroom separately. [Coverage methodology](releases/v0.12.0-rc.2.md).

0.12.0-rc.1 · Update script to 0.12.0. No schema, credential or setting changes. Check Active index and API roll logs after warm-up. [Verification](releases/v0.12.0.md).

0.11.0-rc.2 · Update script in place to 0.11.1. Keep device storage and settings intact. Check exact matches and historical ranges independently. No new variables, migrations or API calls to Torn.

0.11.0-rc.1 · Preserve /mnt/data/overlay_devices.json across restarts. Single writer only. Optional OVERLAY_DEVICE_DAYS defaults to 30 and accepts 1–365. No migration. Check UTF-8 script 0.11.0, denied private requests, device option, watches and collector health. Reverting to 0.10 requires the old script and leaves device grants dormant. Revoke devices before reverting if required.

0.10.0-rc.2 · Also check Today after restart. Historical timeouts should appear as unavailable sections. Use Monitoring or Outcomes for a separate retry. No change to time windows or schema.

0.10.0-rc.1 · [Programme 6 release guide](releases/v0.10.0.md). Check the static script, unauthenticated denials, /marketoverlay registration and official feed health. No new secrets, schema or services. Restart revokes in-memory overlay sessions. Preserve existing Coach grants.

0.8.4-rc.1 · Preserve the existing host and both Coach grants. No migration. After the HTTPS startup check verify GET and HEAD on /login, the anonymous form on /, no-store and same-origin HTML policy. Check private Coach reports independently. Deployment expires in-memory sessions and unused codes. Request a fresh code after startup.
0.8.3-rc.1 · Deploy with COACH_API_ENABLED and COACH_PRIVATE_ENABLED absent or off. POST {} to /integration/v1/health and /integration/v1/equipment must return 404 while disabled. No schema change. Follow [grant provisioning and revocation](INTEGRATION_API.md) before access. Keep the verified dashboard domain, private cookies and HTTPS checks unchanged.

0.8.2-rc.1 adds read-only refresh counts. Compare the fresh and complete count against official scan stamps. No new settings or migration.

The dormant TornW3B preview has no startup hook, deployment settings or migration. Keep live access disabled pending documented permissions. Verify the awaiting permission notice in Market and /marketstatus and the Personal reminder polling ready log after startup. Do not call the provider for a smoke test.

Verify /findauction, /remindertest and authenticated Watches. Do not send a live test message on another person’s behalf. No new variables.

Confirm schema 10, bank comparison, guild sync and silent workers. Preserve seb_receipts.json alongside bank_of_seb.json on rollback. Never retry a pending adjustment without reconciliation. No new credentials or services.

On every deployment require the Dashboard HTTPS verified marker and confirm the private sign-in page. See [activation checks](PROGRAMME_LOG.md). The listener denies access until the checks succeed. Never roll back to pre-0.6.2 with DASHBOARD_HOST set.

## Previous 0.3.2-rc.1 rollout

Deployed 79aec15. No new variables or services. On approved rollout confirm additive version 6, 40 guild commands, existing watches and healthy collectors. Use a consenting test account to verify a targeted listing outside the shared watchlist, private DM, extension handling, failed DM indication and removal. Confirm the response shape and freshness before relying on reminders. Verify no private details appear in guild messages or logs. Rolling back to cf7b199 leaves the new table intact and suspends reminders.

## Previous 0.3.1-rc.1 rollout

Deployed cf7b199. Schema 5 and existing variables remain compatible. Optional assumptions are in [valuation](VALUATION.md). No activation step. Previous build c59d8b5 remains compatible.

## Previous 0.3.0-rc.1 rollout

Approved rollout through main. No database migration or required variable changes. Existing default [valuation settings](VALUATION.md) apply when omitted. Keep credentials, watches, volumes and collectors intact. Verify schema 5, 39 guild commands, advancing collection and queue health. Check /valuation with a watched UID and a historical ID, a sparse manual example, private CSV, optional currency and the original /marketcompare statistics. Verify labelled abstentions and monitor query timeouts. See VALUATION_STUDY.md for the approved read-only historical evaluation. Roll back to 522a032 if necessary without modifying data.

## Release operations for 0.2.1-rc.1

Deployed at 522a032 with schema 5, 38 registered commands and all three watches preserved. The five history and CSV checks passed. Preserve credentials, settings and volumes. The previous deployment at 2d11fee can read the existing schema and ignores extra change metadata. Leave the evidence intact. The roadmap update requires no deployment or TornW3B configuration.

## Previous operations for 0.2.0-rc.1

Deployed with schema 5 and 38 synced commands. Three watches are active.

Begin with one high-priority bonus weapon in /marketwatch. Inspect /marketstatus for both feeds and confirm publication clocks and completeness after a cache refresh. Check /marketsearch, /liveauctions and a matching /marketcompare. Test Ranked armour separately. Inspect partial scans before expanding. Expect at most 4 worker requests per rolling minute under the shared 30 limit. Watch database growth and stale counts. Remove a watch to stop its requests. If necessary roll back to 686d9fe, leaving schema 5 and all earlier state intact.

## Previous operations for 0.1.3-rc.1

Deployed with continuous collection enabled. Preserve the live flag, approved boundaries, credentials, shared API budget and both volumes.

After release approval, record current worker progress and available disk space. Allow for indexes, WAL and variable bonus counts. Confirm the application database role can create tables, functions and a trigger. Deploy the reviewed revision through the existing service. The background schema 4 migration runs automatically. No manual backfill or reset is required. Monitor logs for normalisation retries, verify /health still shows collection progressing, and check /auctionstatus for advancing processed rows, queue catch-up and freshness. Confirm the four private commands, a known sale, a collectible, dual bonuses, CSV and chart in Discord. Verify an approved restart resumes indexing without duplicating sales. Do not claim full analytical coverage until both recovery and normalisation are complete.

Rollback by reverting to the approved 0.1.2-rc.1 deployment with its existing variables and checkpoints. Leave all data intact. The v4 trigger continues to queue new IDs even with the old bot, so monitor queue growth. If the trigger itself prevents ingestion, obtain explicit approval for targeted database repair. Never drop the queue under an active trigger.

## Previous release reference only (0.1.2-rc.1, already deployed)

The steps below document the original rollout. A push to main reportedly auto-deploys the Railway service endearing-reprieve. The application entry point is tfl_war_bot.py (Robot Stez). Preserve chess-volume at /mnt/data and postgres-volume on Postgres. Verify service names and mounts before acting. No additional service is required.

## Process environment

See [.env.example](../.env.example). Do not place live values in Git, tickets or logs. Variables are read from the process at startup. Omit unset variables, especially MARKET_DATA_DIR.

| Variable | Purpose or default |
|---|---|
| BOT_TOKEN | Discord login |
| FACTION_ID | Faction for war prediction |
| DATABASE_URL | Existing PostgreSQL connection. Omission disables PostgreSQL and both auction workers |
| MARKET_DATA_DIR | /mnt/data on Railway, .local-data on Windows |
| TORN_API_KEY | Existing default fallback and shoplifting |
| TORN_API_KEY_T1 | Points |
| TORN_API_KEY_B1 | Item prices |
| TORN_API_KEY_S1 | Logs |
| TORN_API_KEY_V1 | Wars |
| TORN_API_KEY_AUCTIONS | Prefer a dedicated key. Falls back to items then default |
| AUCTION_BACKFILL_ENABLED | 0 by default. Preserve existing setting. Only 1 enables historical collection |
| AUCTION_CONTINUOUS_ENABLED | 0 by default. Only 1 enables the independent worker |
| AUCTION_EARLIEST | Required for continuous collection. Operator-approved earliest plausible Unix second inclusive |
| AUCTION_ANCHOR_ID | Approved positive historical auction ID for first bootstrap |
| AUCTION_ANCHOR_TS | Matching approved Unix second for first bootstrap |
| AUCTION_POLL | 60 seconds after a normal completed scan |
| AUCTION_PAGE | 30 seconds minimum spacing for recovery and reconciliation pages |
| AUCTION_OVERLAP | 3600 seconds before previous trusted timestamp |
| AUCTION_LOOKBACK | 172800 seconds for deeper reconciliation |
| AUCTION_RECONCILE | 86400 seconds after successful reconciliation |
| AUCTION_RETRY | 60 seconds first retry, then exponential |
| AUCTION_RETRY_MAX | 300 seconds cap |
| AUCTION_WARN | 3 consecutive failures |
| AUCTION_STALE | 300 seconds since the last validated primary page |
| AUCTION_FUTURE | 60 seconds clock-skew tolerance, maximum 300 |

Timings and warning count are positive decimal integers up to 31536000. Empty timing values use defaults. Page, poll and initial retry must be at least 30. Retry cap must cover initial retry, lookback must cover overlap, and reconciliation interval and stale threshold must each cover poll. Invalid settings stop the continuous worker and appear in health. IDs must fit positive signed bigint. Unix settings must not exceed 253402300799. Zero or empty anchor fields mean unset. Stored state takes precedence after first bootstrap. Keep earliest unchanged during recovery. No API launch date is assumed. Future tolerance is for clock skew only. Trusted coverage cannot advance past the local scan time. The fixed page limit is 100. Overlap and reconciliation are operational assumptions, with no guarantee of source publication delay.

## Approved boundaries and release gates

The verified project is balanced-elegance, production, application endearing-reprieve, database Postgres. See the [verified snapshot and test evidence](PROJECT_STATE.md). The owner deferred backup and restore. No independent PostgreSQL recovery point has been demonstrated. Approval for a disabled deployment must account for this risk. Rolling back the application cannot restore lost data.

Keep continuous collection off during the first deployment. Preserve all credential routing, volume mounts, DATABASE_URL, AUCTION_BACKFILL_ENABLED and other legacy variables. Before pushing, confirm the flag is unset or 0 on the target service. Stop if it is 1. The following are the approved bootstrap values. All other operational defaults remain as in [.env.example](../.env.example).

```dotenv
AUCTION_CONTINUOUS_ENABLED=0
AUCTION_EARLIEST=1357916218
AUCTION_ANCHOR_ID=597130
AUCTION_ANCHOR_TS=1796566925
```

Set the three boundary variables before activation. First floor 1796563325. Preserve the fourteen earlier rows and exclude them from time-based analysis. If the checkpoint or historical evidence has changed materially since preflight, pause for review. Verify session-preserving connections for advisory locks. No increase to the 30 per minute process budget.

## Exact release manifest and proposed commands

After explicit approval only. Confirm main is based on the reviewed d3d94fa and the index is empty. Review new files as well as the tracked diff. Stop on any unexpected path, secret, changed base, failed check or unrelated staged change.

```powershell
$releaseFiles = @(
    '.env.example'
    '.gitignore'
    'AGENTS.md'
    'README.md'
    'VERSION'
    'docs/ARCHITECTURE.md'
    'docs/CHANGELOG.md'
    'docs/DEPLOYMENT.md'
    'docs/PROJECT_STATE.md'
    'docs/api_register.csv'
    'docs/auction_preflight.sql'
    'docs/backlog.csv'
    'docs/data_migration.csv'
    'docs/decisions.csv'
    'docs/defects.csv'
    'docs/features.csv'
    'docs/release_history.csv'
    'docs/roadmap.csv'
    'docs/tests.csv'
    'tests/conftest.py'
    'tests/test_auction_continuous.py'
    'tests/test_auction_database.py'
    'tfl_war_bot.py'
    'utils/api.py'
    'utils/auction_live.py'
    'utils/auctions.py'
    'utils/database.py'
)
git status --short --branch
git diff --check
git add -- $releaseFiles
git diff --cached --check
git diff --cached --name-only
git diff --cached
```

After checking all 27 paths and the complete staged content, the proposed commit command is:

```powershell
git commit -m "feat: add resumable completed-auction collection and verified coverage for 0.1.2-rc.1" -- $releaseFiles
```

A separate approved `git push origin main` triggers Railway deployment. Do not force push. Verify the deployed commit matches the reviewed local commit.

## Owner-run preflight in VS Code (only after separate approval)

Verify the project ID, environment and database service in Railway. Use an existing authorised read-only connection if available. No new roles, proxies or variable changes are authorised. Railway CLI 5.81.1 supports SSH but lacks the newer read-only option. If the existing account may use that route, open a fresh PowerShell terminal at the repository root. Substitute the confirmed project ID and environment. Stop if the CLI requests setup or the target differs.

```powershell
$env:Path = (Join-Path $env:LOCALAPPDATA 'TornMarket\PostgreSQL-18.7\pgsql\bin') + ';' + $env:Path
$env:PGOPTIONS = '-c default_transaction_read_only=on'
$projectId = Read-Host 'Confirmed Railway project ID'
railway.cmd connect Postgres --project $projectId --environment production --ssh
```

Use the following in psql. If the working directory differs, supply the absolute SQL path with forward slashes. Quit on any error. Never share the connection banner, environment, credentials or URLs.

```text
\set ON_ERROR_STOP on
\pset pager off
\i 'docs/auction_preflight.sql'
\q
```

Close the terminal afterwards. Verify read_only is on and the transaction reached COMMIT. The script sets transaction-local timeouts only. Check totals against sample limits (100 exceptions, 50 oldest, 100 most recent). A null below_approved_minimum means the cutoff is undecided. Compare ranks 14 and 15 and nearby gaps with the source data. Candidate timestamps and gap size alone do not establish validity or continuous coverage. Obtain approval for any revised query. Database size is distinct from volume usage and available capacity.

## Deferred independent backup (separate future approval required)

After separate backup approval, use a server-compatible pg_dump in custom format against the confirmed database via an approved secure connection. Keep the compressed archive on encrypted storage outside Railway, the repository and synced folders. Keep credentials out of command lines and transcripts. Verify exit status, archive listing and SHA-256. Restore to an empty isolated database, compare preflight counts, historical state and representative IDs, then record restore evidence. A Railway snapshot is complementary. Do not restore over production.

### Proposed commands for the approved operator only

Production was PostgreSQL 18.7 at preflight. Use compatible 18.x binaries, an approved secure libpq service profile (illustrative name below), an encrypted local directory outside OneDrive, and an independently provisioned empty disposable PostgreSQL 18 cluster. No backup profile, encrypted destination or restore cluster has been provisioned. Verify encryption and restrict access before writing an archive. Confirm the source profile and the destination cluster's loopback port, data directory and owner in advance. Never use a forwarded production port for restoration. Use a clean terminal without inherited production connection settings. The archive covers the database, not global roles or the legacy volume.

```powershell
$bin = Join-Path $env:LOCALAPPDATA 'TornMarket\PostgreSQL-18.7\pgsql\bin'
$archive = Join-Path $env:LOCALAPPDATA ("TornMarket\Backups\auctions-{0}.dump" -f (Get-Date -Format yyyyMMdd-HHmmss))
& "$bin\pg_dump.exe" --dbname='service=torn_backup' --format=custom --file=$archive --lock-wait-timeout=5s
if ($LASTEXITCODE) { throw 'Dump failed' }
& "$bin\pg_restore.exe" --list $archive | Out-Null
if ($LASTEXITCODE) { throw 'Archive unreadable' }
Get-FileHash -LiteralPath $archive -Algorithm SHA256
```

Only in the separately verified isolated restore environment, with a fresh database name and its own test-only role and port (examples below):

```powershell
$localArgs = @('--host=127.0.0.1','--port=55432','--username=restore_operator')
$db = 'auction_verify_' + (Get-Date -Format yyyyMMddHHmmss)
& "$bin\createdb.exe" @localArgs --template=template0 $db
if ($LASTEXITCODE) { throw 'Test database creation failed' }
& "$bin\pg_restore.exe" @localArgs --dbname=$db --no-owner --no-privileges --exit-on-error --single-transaction $archive
if ($LASTEXITCODE) { throw 'Restore failed' }
& "$bin\psql.exe" @localArgs --dbname=$db -X -v ON_ERROR_STOP=1 -f docs/auction_preflight.sql
if ($LASTEXITCODE) { throw 'Validation failed' }
```

Compare counts, schema, checkpoint, fingerprint totals and representative IDs against the backup-time baseline. Plan at least 3 GiB free for one archive, restore, indexes, WAL and scratch at the observed size. Reassess for growth. The archive is compressed, not encrypted by pg_dump.

## Controlled release

1. After explicit approval, deploy the reviewed revision with AUCTION_CONTINUOUS_ENABLED=0. Preserve historical flag, key routing, entry point and mounts. Startup transaction adds schema version 3, two auction_live_state rows and auction_anomaly even when disabled. No legacy import, historical rewrites or additional raw indexes. If startup fails, stop and review database availability and schema privileges.
2. Verify version 0.1.2-rc.1, PostgreSQL connection, historical completion at 6054 pages and continuous disabled in /health. With read-only approval verify schema versions 1–3, the two idle stream rows and unchanged 599240 historical rows, fingerprints and checkpoint. Compare historical evidence with preflight. Smoke test points, items, perks, bank privacy, train and insurance checks, war and shoplifting workflows. Confirm existing alerts still run.
3. Following separate activation approval, confirm the three approved bootstrap values above and change only AUCTION_CONTINUOUS_ENABLED to 1. Restart the service through the approved Railway procedure. Check /health for actual ownership, saved head, decreasing cursor, fixed floor, stable previous coverage and growing insert/duplicate counters. Do not start another collector manually.
4. Confirm the first completed scan crosses the floor, then catches up to a fresh head. Verify a later primary poll and independent reconciliation. API observation age and newest completed auction time measure different things. Counters include observations from repeated scans. Inspect each stream independently.

Approved read-only follow-up checks after migration:

```sql
BEGIN READ ONLY;
SELECT stream, anchor_id, anchor_ts, covered_through, recovery_head, cursor_to,
       recovery_floor, expected, seen, candidates, last_verified,
       last_attempt_at, last_response_at, last_valid_page_at, last_completed_at,
       latest_observed, pages, inserted, duplicates, anomalies, conflicts, failures,
       last_error FROM auction_live_state ORDER BY stream;
SELECT category, reason, status, count(*), sum(observations), max(last_seen)
FROM auction_anomaly GROUP BY category, reason, status;
SELECT complete, pages, updated_at FROM auction_backfill;
COMMIT;
```

## Missing witness or source removal

A missing exact ID and timestamp pair blocks promotion even after crossing the overlap. Compare expected, seen, last_verified, saved cursor, anomalies, historical evidence and the source under separately authorised read-only review. A page error may coexist with recent responses. Use the valid-page age for staleness and completed scan age for coverage. Check that seen survives a restart. If Torn returns the original record again, retry must verify it normally.

If a removal is confirmed, pause the continuous worker with deployment approval. Preserve raw rows, the original anchor, checkpoint, missing-witness evidence and an independent verified backup. Obtain written product owner and architecture lead approval identifying the removed pair, supporting evidence, conservative replacement pairs, replay interval, risks and rollback plan. No bypass flag or automatic substitution exists. Require a separately reviewed, isolated-tested repair transaction under the same exclusive lock with the worker stopped. Archive the prior state and decision, retain unaffected witnesses, and restart the interval from the head with a conservative floor that includes every replacement. Never advance coverage by hand or change historical tables. If no verified replacement exists, remain blocked. Resume only with explicit approval, verify all expected pairs and the full replay, then review anomalies and observe for 24 hours. Changing bootstrap settings alone cannot repair an existing checkpoint.

## Restart, observation and rollback

Record state before an approved restart mid-recovery. Verify the persisted cursor resumes with the same floor and head, then verify monitoring resumes after another restart. Check the ID primary key and reconcile changes in raw count with inserted counts across both streams. Historical counts and fingerprints must remain stable once complete. Watch for at least 24 hours after recovery, including one deep scan, authentication failures, stalls, conflicts, stale polling, API contention and legacy command regressions. Record evidence before marking production validated.

An empty or early terminal page, same-second saturation, invalid timestamp, missing inclusive boundary or timestamp conflict requires investigation. Do not skip seconds, manually advance a cursor or declare success. A rejected key remains suspended in process. Correct the credential securely and restart with approval. Inspect unresolved evidence under restricted access. Repeated evidence increments observations. Resolution status is for review and does not override validation.

If unsafe or degraded, disable AUCTION_CONTINUOUS_ENABLED and restart with approval. If necessary restore the previous approved Railway deployment. Leave additive tables, raw rows, checkpoints and both volumes intact. Compare preflight evidence, verify legacy commands and document the incident. Re-enable only after the cause is understood and approval renewed.

## 0.4.0-rc.1
Verify additive schema 7 and command sync. Check both collector feeds and analysis. See [release checks](releases/v0.4.0.md). Application rollback to 79aec15 preserves new tables. No opportunity notification activation.

## 0.4.1-rc.1
Verify additive schema 8 and command sync. Check both collector feeds and analysis. See [release checks](releases/v0.4.1.md). Application rollback to 25dd23a preserves new tables. No opportunity notification activation.

## 0.4.2-rc.1
Verify additive schema 9 and command sync. Check both collector feeds and analysis. See [release checks](releases/v0.4.2.md). Application rollback to a791a4c preserves new tables. No opportunity notification activation.

## 0.4.3-rc.1
No schema or credential changes. Verify 45 commands, API counters in process logs, stale suppressions and healthy collectors before expanding gradually. Observe the 500-row assessment cap. Preserve original scopes on rollback.

## 0.4.4-rc.1
No settings or migrations. Verify evaluation backlog drains, peak memory, API waits and command sync. Keep existing scopes and incomplete scans. Rollback to f380a35 restores the 500-row constraint. See [coverage evidence](releases/v0.4.4.md).

## 0.4.5-rc.1
Preserve 18 scopes, schema 9 and personal reminders. Verify report, outcomes, 45 commands and worker health. Rollback 884b3ef retains data but restores early-bid counting.

## 0.4.5-rc.2
No migration or variables. Check three previously incomplete scoped books, request peaks, fresh coverage and /opportunityalerts validation. Rollback 83880be keeps storage compatible but restores filtered total mismatches.

## 0.4.5-rc.3
Schema 9. Confirm week, validation, personal reminder clocks, collector progress and request budget. Rollback 82de938. No configuration changes.

For 0.8.0 confirm all 52 commands sync and application ready follows. Verify the public HTTPS sign-in gate, synthetic private views, error-free collector loops and both financial comparisons. No schema or configuration change.

## 0.9.5 verification

Use the existing production service and main deploy. No new environment variables or migrations. Verify command sync, legacy startup, Dashboard HTTPS verified, collector progress and API roll. Run /opt/venv/bin/python -m utils.market_audit inside the service once for aggregate repeatable-read evidence. Verify unauthenticated /login and denial of unauthenticated /integration/v1/strategy. Do not create private records for smoke tests. Application rollback to 6e03620 leaves additive profile keys in place. The existing read-only integration uses the same grants.
