# Torn Market Intelligence

Python Discord bot for completed Torn auction history, points and Item Market price monitoring, alerts and legacy guild commands. The entry point is `tfl_war_bot.py`. Read [current status](docs/PROJECT_STATE.md), [architecture](docs/ARCHITECTURE.md) and [operations](docs/DEPLOYMENT.md) before enabling workers. See [VERSION](VERSION) for the local release.

## Historical auction commands (0.1.3-rc.1, local candidate)

* `/auctionsearch` defaults to five recent sales over 90 days. Use autocomplete for exact item names, types/subtypes, rarities and bonuses. Item IDs and equipment UIDs are accepted. Combine minimum equipment stats, price and bid filters with primary bonus value bounds and a different secondary bonus. Sort by recent, oldest, highest or lowest. Up to 10 on screen or 500 with `export:true` and an explicit limit.
* `/auctionstats` uses the same filters. It reports a descriptive sample, recent sales and optional `chart:true`. Samples below 10 are flagged. Above 10,000 matches, only the newest 10,000 are summarised and the response says so. The 30-day count is restricted to that sample and the selected dates. The trend compares median prices across the two halves of observed time when the span is at least 14 days and each half has at least five sales. These statistics are not valuations.
* `/weaponhistory` accepts a numeric UID as text. Shows up to 10 auction sales across indexed history, with changes versus the previous displayed sale. It cannot establish every trade or ownership change.
* `/auctionstatus` reports collection, recovery, reconciliation, indexing and freshness. Partial-data warnings apply while coverage or indexing is incomplete.

Use `since` and `until` for inclusive YYYY-MM-DD UTC dates, or `days` for a lookback ending at the chosen end date. Equipment stat filters are minimums. Bonus values use source units. An omitted secondary bonus allows additional bonuses. Results are private Discord responses and use no Torn requests.

## Offline development (PowerShell)

Use Python 3.12 and the existing .venv-market. For a fresh environment install requirements.txt and pytest. Production requirements do not include pytest.

```powershell
.\.venv-market\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
# Full suite including ephemeral PostgreSQL 18.7
$env:RUN_DISPOSABLE_PG='1'
$env:TEST_PG_BIN=Join-Path $env:LOCALAPPDATA 'TornMarket\PostgreSQL-18.7\pgsql\bin'
.\.venv-market\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
```

The first command skips the database group unless opted in. The full suite creates a temporary SCRAM-protected cluster bound to loopback on an ephemeral port. It requires local initdb and pg_ctl, permission to run PostgreSQL and temporary disk space. No existing database, bot login, production environment file or Torn key is required.

[Configuration example](.env.example) documents process variables. The application does not load dotenv files. Never use production credentials for development. Pushing main triggers deployment and requires explicit approval.
