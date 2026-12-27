# Torn Market Intelligence

[MI 0.13.7 valuation coverage](docs/releases/v0.13.0-rc.8.md) distinguishes valuations from bidding limits and restores delivery after index warm-up. See the [population breakdown](docs/releases/v0.13.0-rc.8-coverage.csv).

[MI 0.13.2](docs/releases/v0.13.0-rc.3.md) colours current bid headroom separately for resale and personal limits. Change the amber threshold under Settings.

[MI 0.13.1 auction delivery](docs/releases/v0.13.0-rc.2.md) separates verified identities, standard and predictive valuations and research.

[Manual auction estimates](docs/releases/v0.13.0.md) in userscript 0.13.0 include measured historical errors and conditional bidding limits.

[MI 0.12.2](docs/releases/v0.12.0-rc.3.md) lets you expand auction sale counts to compare bonuses, stats, dates and repeat sales.

[MI 0.12.1 manual guidance](docs/releases/v0.12.0-rc.2.md) separates supported and indicative maximum bids from personal limits.

[Update MI to 0.12.0](docs/releases/v0.12.0.md) for shared active identities, displayed versus cached bids and confirmed personal auction watches.

[Update MI to script 0.11.1](docs/releases/v0.11.0-rc.2.md) for progressive historical ranges when auction identity or equipment details are unavailable.

Today reports unavailable weekly statistics separately if a query times out. Current watch and capital sections remain visible.

[Install and use the in-game overlay](docs/releases/v0.11.0.md) with /marketoverlay. Pair each device once. Verified listings support watches on auctions. Attribute-only results are research. No automated trading. Quiet hourly Discord checks are silent.

Use /dashboard in Discord and open the HTTPS /login link for the private code form. Only enter the single-use code on the configured Market domain. No credentials in URLs.
[Torn Coach handover](docs/TORN_COACH_HANDOVER.md) · [Read-only API v1](docs/INTEGRATION_API.md). Access defaults to disabled. No Coach database credentials or Torn calls.

See /marketstatus and Dashboard → Feed health for fresh and complete feeds by source. A refresh can be due while prices are still fresh.

[TornW3B preview](docs/TORNW3B.md) is disabled pending permission. Check /marketstatus or Market in the dashboard. Only official feeds collect data.

Use /findauction for active listings and /auctionsearch for completed sales. Run /remindertest to check private delivery. In the dashboard use Find & watch or Armour prices. [Practical trading guide](docs/PROGRAMME_LOG.md).

See [Programme 4 usage](docs/PROGRAMME_LOG.md) for updated commands and privacy limits.

Use /dashboard for a private two-minute code and [Today](https://endearing-reprieve-production-5dddb4f7.up.railway.app/). Use Setup to review your profile or /today for the private Discord briefing. All trades remain manual.

See [Programme 3 usage](docs/PROGRAMME_LOG.md) for updated commands and privacy limits.

See [Programme 2 usage](docs/PROGRAMME_LOG.md) for updated commands and privacy limits.

Python Discord bot for completed Torn auction history, points and Item Market price monitoring, alerts and legacy guild commands. The entry point is `tfl_war_bot.py`. Read [current status](docs/PROJECT_STATE.md), [architecture](docs/ARCHITECTURE.md) and [operations](docs/DEPLOYMENT.md) before enabling workers. See [VERSION](VERSION) for the local release.

The [roadmap](docs/roadmap.csv) includes deterministic valuation and currency reporting in 0.3.0. The [TornW3B investigation](docs/TORNW3B.md) records the outstanding questions for optional coverage.

## Personal auction reminders (0.3.2-rc.1)

Use `/auctionwatch action:add auction:123456 maximum:180000000 purpose:resale five:true ceiling:true` with your auction ID. The bot checks retained observations first, then looks up the listing if necessary. If the listing cannot be retrieved, supply `end_utc` as future Unix seconds within seven days for an unverified reminder. Never paste a key. A credential-free Torn API listing reference is also accepted. A browser link to a specific listing could not be verified.

* `list` orders active watches by recorded end, three per page. `show` adds equipment, funding and valuation where available. Use the UID with `/weaponhistory` or `/valuation`. Remove old records with `remove` to free one of 30 slots.
* `update` changes only the specified settings. Use `bid:true` and optionally `committed` for your own report. Use zero to clear dollar amounts, disable ceiling notifications before clearing a maximum, and use a single hyphen to clear notes. Never put secrets in notes.
* `summary` separates maximum exposure and reported commitments. Both-purpose items count once. Optional `gbp:true` shows replacement costs. Personal limits are yours, including amounts above the resale reference.
* Enable DMs from this server. The 15-minute reminder defaults on. Five-minute and cached bid above maximum notices are optional. Late additions receive due reminders together on the next scheduler pass. Check the auction yourself. Prices and end times may have changed. No outbid, lead or win is inferred.

Responses are private. Saved settings and notes persist in PostgreSQL until removal. No bidding, automatic bid discovery, shared watchlist changes or opportunity alerts.

## Equipment valuation (0.3.1-rc.1)

Both private commands show [confidence, sale frequency and resale assumptions](docs/VALUATION.md). Use `detailed:true` for transaction gaps, volume and movement evidence. High confidence and Active liquidity permit a separate 85% gross scenario with an assumed 3% selling fee. This is a planning assumption. No listing duration, guaranteed price or trade recommendation is implied.

`/valuation` privately estimates ranked equipment using earlier confirmed sales. Choose `uid` for equipment, `market` for a watched Item Market UID, `auction` for an observed active auction ID or `historical` for an auction ID valued immediately before completion. Use the numeric ID as text. A historical replay uses completion times and may include subsequently backfilled evidence.

For manual equipment try `/valuation source:manual identifier:23 rarity:yellow bonus:Warlord value:15 damage:46.49 accuracy:69.08`. Use the Torn item ID, both bonus names and values where applicable, and armour for defensive equipment. Quality is a fallback. Add `detailed:true` for weights, `export:true` for up to 100 recent comparables or `currency:true` for Donator Pack and indicative GBP replacement costs. The existing `/marketcompare` also shows a separate valuation alongside its descriptive sample.

An estimate requires enough comparable evidence. The range describes observed prices and cannot guarantee resale. Read the [method, replay commands and test limitations](docs/VALUATION.md) before relying on results. The [historical study](docs/VALUATION_STUDY.md) found 71.2% holdout coverage with 6.68% median absolute error among supported cases.

## Equipment history (0.2.1-rc.1, deployed)

Use `/weaponhistory uid:22030974566` for any equipment UID, including armour. The private response shows the latest confirmed sale, live observations and up to ten recent events in chronological order. Add `export:true limit:500` for a bounded CSV including source and observation times. A blank observation time means the older version lacks that timestamp.

Sale changes compare confirmed sales. Ask and bid changes compare observations of the same listing identity. A disappearance leaves the outcome unknown. Repeated offers of one UID may merge between polls. Live data covers watched items only, retains ten prior transitions per listing and ages out after 30 days unseen. Ownership transfers can go unobserved.

`/marketsearch`, `/liveauctions` and `/marketcompare` include indexed confirmed sale counts and the last sale for each UID. Price differences are shown only for a newer publication and an unambiguous prior sale with compatible item identity. These differences do not establish profit.

## Live equipment (0.2.0-rc.1, deployed)

The list starts empty. In the configured guild, a member with Manage Server can use `/marketwatch action:set item:23 priority:5 bonus:Any`. Set replaces the settings for one Torn item ID. Use `list` or `remove` to inspect or stop watches. Priority 5 goes first among similarly due scans. Up to 40 items share the schedule.

* Use **Any** for bonus weapons, an exact Torn weapon bonus such as **Warlord** for a narrower watch, **Ranked** for local rarity or bonus filtering on armour, or **All** for unfiltered equipment. Ranked and All can miss expensive items beyond page three. No automatic whole-market scan.
* `/marketsearch` and `/liveauctions` show up to five matches using exact name or item ID, category, UID, rarity, minimum stats, primary bonus range, secondary bonus and price bounds. Sort by price, quality, source time or auction ending. The source clock is Torn's publication time. Cached asks and bids can change before you see them. Disappearance does not establish a sale.
* `/marketcompare source:market identifier:22030974566` takes a UID. For source auction use the auction ID. Compares the newest 1,000 matching indexed sales over 90 days by item ID, rarity, exact bonus names and values and quality within five points when present. Damage and accuracy can differ. Requires valued bonuses and rarity. Reports inclusive quartiles, median, current minus median, up to three recent sales and warnings below ten. Descriptive only.
* `/marketstatus` shows coverage, source errors, freshness, indexed history and rolling process demand. Empty results may reflect a partial scan. Responses are private. The five commands read or configure local observations without fetching on demand.

## Historical auction commands (0.1.3-rc.1, deployed)

* `/auctionsearch` defaults to five recent sales over 90 days. Use autocomplete for exact item names, types/subtypes, rarities and bonuses. Item IDs and equipment UIDs are accepted. Combine minimum equipment stats, price and bid filters with primary bonus value bounds and a different secondary bonus. Sort by recent, oldest, highest or lowest. Up to 10 on screen or 500 with `export:true` and an explicit limit.
* `/auctionstats` uses the same filters. It reports a descriptive sample, recent sales and optional `chart:true`. Samples below 10 are flagged. Above 10,000 matches, only the newest 10,000 are summarised and the response says so. The 30-day count is restricted to that sample and the selected dates. The trend compares median prices across the two halves of observed time when the span is at least 14 days and each half has at least five sales. These statistics are not valuations.
* `/weaponhistory` accepts a numeric UID as text. See Equipment history above.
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

## Opportunity selection · 0.4.0
Private /equipmentprofile, /tradingpolicy and /opportunities add separate acquisition and resale assessments. See [usage and limitations](docs/releases/v0.4.0.md).

## Opportunity alerts · 0.4.1
Private /opportunityalerts records silent decisions, rate limits, quiet hours and review examples. Live delivery is disabled. See [usage and limitations](docs/releases/v0.4.1.md).

## Manual ledger · 0.4.2
Use /ledger for private manual acquisitions, listing history, confirmed disposals, corrections, capital and bounded CSV. No automatic trading. See [usage and limitations](docs/releases/v0.4.2.md).

## Operational monitoring · 0.4.3
Use /marketstatus page:1 for coverage and rolling API demand. Use /opportunityalerts action:report for private [decision counts and limitations](docs/releases/v0.4.3.md).

## 0.4.4-rc.1
Use /opportunities strategy:coverage to check [bounded evaluation and monitoring](docs/releases/v0.4.4.md). Early bids can rise before close.

## 0.4.5-rc.1
See [actionable auctions](docs/releases/v0.4.5.md) for /opportunities strategy:early or actionable and /opportunityalerts action:outcomes.

## 0.4.5-rc.2
Use /opportunityalerts action:validation for a private forward check, /marketstatus for per-feed problems and /opportunityalerts action:outcomes for auction examples. See [operations](docs/releases/v0.4.5-rc.2.md).

## 0.4.5-rc.3
Use /opportunityalerts action:week when the detailed 5,000-decision report fills.

## 0.9.5 · Unified equipment discovery

Start with /dashboard → Find equipment or /findequipment. See [Programme 5](docs/PROGRAMME_5.md), [strategy example](docs/strategy.example.json) and [release notes](docs/releases/v0.9.5.md). The upper release boundary is now 0.9.5. Previous stop points below or above are historical.
