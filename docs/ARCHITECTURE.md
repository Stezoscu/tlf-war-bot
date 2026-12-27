# Current architecture

The active worker warms the existing manual prediction cache from complete publications. Optional history reads use a shared time budget and savepoints. Valuation, price comparison and automation are independent. See [delivery metrics](releases/v0.13.0-rc.8.md).

Auction bid changes reuse the same visible row assessment until expiry. Price colours belong to the userscript. The global worker reports model maintenance dates and offline candidates remain separate.

Overlay misses allow bounded model retrieval and publication rechecks. Prospective manual prices attach only to monitored auction history after opportunity evaluation.

Global publications warm a bounded cache of public manual predictions from an offline fit. Only the paired overlay applies owner limits. Automated eligibility still uses sales-v1.1.

Auction overlays share bounded public sale pools by active index publication for up to five minutes. Each request computes its own comparisons. No research output feeds automated trading decisions.

Manual auction scenarios are confined to overlay output. Bid guidance consumes existing estimates and resale policy. The automated decision pipeline never reads indicative amounts.

[Auction identity index](releases/v0.12.0.md) augments monitored database observations for overlay batches with current-only global and targeted publications. No expansion of continuous evaluation or retained person data.

Overlay research separates catalogue identity, indicative sale quartiles and full valuation from verified watch identity. Bounded reads only. See [evidence levels](releases/v0.11.0-rc.2.md).

[Programme 7](releases/v0.11.0.md) supersedes the overlay session model. Single-process atomic device registry with hashed grants, short-lived in-memory codes and owner-bound tickets. Bounded read-only valuation fallback. Only verified current observations may create watches. No added Torn transport.

[Programme 6](releases/v0.10.0.md) adds a separate short-lived Discord-scoped grant on the dashboard origin, batched persisted evidence and confirmed personal watch actions. Browser code has no service grant or Torn key. No trade submission or client valuation model.

The [v1 Coach adapter](INTEGRATION_API.md) shares only the existing verified HTTPS listener and bounded read services. Each backend grant selects market scope or a single server-bound owner. The dashboard session and action handlers remain separate. No shared database or provider requests.

[TornW3B](TORNW3B.md) has an isolated anonymous client, independent budget and volatile preview. Private reports reuse completed-sale valuation and opportunity assessment without entering scheduled jobs, writes or notifications.

See [Programme 4](PROGRAMME_LOG.md) for storage, request boundaries and failure handling.

See [Programme 3](PROGRAMME_LOG.md) for storage, request boundaries and failure handling.

See [Programme 2](PROGRAMME_LOG.md) for storage, request boundaries and failure handling.

One Python Discord process runs guild commands, ready-event monitoring loops and setup-hook collection tasks. Existing points, item price observations, thresholds, bank, insurance, trains, war prediction, perks and shoplifting remain in place. JSON data stays on the persistent volume. The lowest-price loops share unfiltered first pages with individual equipment collection.

The shared aiohttp client restricts Torn endpoints, disables redirects, suspends code-2 credentials until restart and reserves at most 30 requests per rolling minute per process. This budget is shared with legacy commands. It does not coordinate other applications. API requests have no open database transaction.

## Completed auctions

PostgreSQL bootstrap under advisory transaction lock 810101 is additive. Versions 1–2 retain auction_raw (ID primary key, JSONB payload, ingestion time), auction_pages (historical cursor hashes) and auction_backfill (singleton). The historical worker uses complete/100/DESC with inclusive prev links and ends at completion. Only this worker advances historical state.

Version 3 adds auction_live_state with primary and reconcile rows plus auction_anomaly keyed by observation fingerprint. One continuous task holds session advisory lock 810103 on one of three pool connections. Use a session-preserving PostgreSQL connection. A standby retries without fetching. Cancellation releases the connection and asyncpg resets its locks. Loss of that session prevents commits through the old connection.

An operator-approved ID and timestamp matching an existing historical row seed trusted coverage after historical completion. This trust decision requires external evidence. The approved inclusive minimum is 1357916218 and the initial anchor is auction 597130 at 1796566925. Preserve all fourteen earlier records as raw evidence. Future timestamp-dependent analysis and trusted checkpoint calculations must exclude them. Unknown history, implausible dates or mismatches block collection. See [operations](DEPLOYMENT.md).

Each scan persists its head, inclusive cursor timestamp and fixed floor. Requests reconstruct credential-free canonical cursors. Descending order, inclusive boundaries and strictly decreasing cursor timestamps prevent cycles without permanent polling fingerprints. Repeated head requests are legitimate. Crossing strictly below the floor covers timestamp ties. A stalled, malformed, empty or prematurely terminal page holds the previous checkpoint. Extended catch-up triggers an immediate head check. Only a complete primary scan promotes coverage. A separate reconciliation scan looks back from request time, starts after primary completion and resumes independently. It never advances primary coverage. Interleaving shares the same page pacing, with priority to the immediate catch-up recheck.

Inserts, duplicate and conflict counts, anomalies and scan progress commit together. Identical IDs never overwrite raw data. A changed timestamp blocks progress. Other changed payloads retain original raw evidence and record the alternative. Invalid pages preserve sanitised evidence with repeat counts. Page anomalies may include multiple observations. Counters describe observations, not unique unresolved cases. No equipment-specific fields are required. Source delays beyond either lookback, silent API omissions and historical completeness cannot be inferred from a successful scan.

## Primary continuity and freshness

The approved anchor ID and timestamp persist separately from the rotating JSONB witness sets in schema v3. Every pair is [auction ID, completion Unix second]. Bootstrap writes expected before any fetch. Each accepted primary page accumulates exact matches in seen atomically with the page and cursor. A conflicting timestamp blocks the transaction's progress even if other IDs match. A tied lower boundary may return more IDs on the next inclusive page. Once a missing witness has been passed, recovery blocks and records deduplicated evidence. The worker retries from the prior checkpoint. Raw observations may still be stored. Never infer continuity from insertion counts.

On the first valid page, candidates are the first three available pairs within the configured overlap of the head, sorted by timestamp descending then ID ascending. They remain frozen across restart. Only after crossing strictly below the floor and observing every expected pair does the transaction copy expected to last_verified, promote coverage, set expected to candidates for the next cycle and clear seen and candidates. A shorter configured overlap cannot discard a persisted witness. Reconciliation has its own state and cannot satisfy primary verification. The evidence strengthens continuity checks without proving that Torn published every auction.

last_response_at tracks received responses including HTTP errors and malformed bodies. Missing credentials and transport failures without a response do not refresh it. last_valid_page_at advances on accepted page commit. last_completed_at advances only on complete scan commit. Discord reports all three, blocked or incomplete coverage, and primary staleness based on validation time. An idle reconciliation between scheduled scans does not produce a stale primary warning.

## Historical intelligence (schema 4, deployed)

A separate task installs the additive schema under advisory transaction lock 810104 after the main schema bootstrap. Empty derived tables and indexes are created before installing a statement-level AFTER INSERT trigger on auction_raw with a 500 ms lock timeout. Only IDs from actual inserts enter auction_pending in the source transaction. No raw payload is rewritten. This is a small synchronous write dependency. Keep the queue, function and trigger together and confirm INSERT and trigger privileges. Setup failure retries independently of the live task.

The same migration freezes the upper historical ID. A single later snapshot counts raw rows less queued IDs, then each batch records the number dequeued. Status adds the current queue size. This assumes immutable, append-only raw records. A transaction consumes up to 100 queued IDs and scans up to 400 historical rows using the ID primary key. IDs are traversal keys only. A new low ID is still queued. Overlap is deduplicated before expanding bonuses and the facts primary key prevents replay. The cursor, typed facts, ordered bonus rows, autocomplete terms and counters commit together. The transaction lock serialises workers. Processing yields for 250 ms per busy batch or five seconds when idle. Analytics uses at most one pool connection per process at a time.

auction_facts retains one row per completed listing. A usable sale requires matching ID, eligible integer timestamp, item ID or name, positive integer price and bid count, and a positive buyer.id. Explicit negative sale evidence excludes the row. Missing buyer identities can undercount genuine sales. No identities are copied. Implausible times become null. Missing optional equipment fields stay null. auction_bonus stores every named bonus by slot with its numeric value when available. The raw payload remains authoritative for unknown fields and units.

Partial B-trees cover sold rows by completion time, item ID and individual UID. The bonus index covers case-insensitive title, value and auction ID. Bonus filters use EXISTS to prevent multiplying sales. Autocomplete reads distinct terms. Parameterised queries use a fixed order allowlist, four-second search timeouts and bounded results. Broad text or stat filters can scan typed facts. Statistics use inclusive interpolated quartiles. Chart rendering and batch JSON parsing run off the event loop. The approximation and sample limits are described in the README.

## Watched equipment (schema 5, deployed)

The independent task waits for v4. Its additive transaction takes lock 810105. Each market_watch item has two market_scan rows. A short SKIP LOCKED claim leases a source for five minutes. Fetches run without a database connection and use purpose-specific credentials. Commit requires the same lease. An interruption resumes from the first page after lease expiry. Reconfiguration invalidates prior leases. Higher priority advances the scheduling order by 30 seconds per point without indefinitely starving older work.

[Torn OpenAPI 6.28.6](https://www.torn.com/swagger/openapi.json) describes /v2/market/{id}/itemmarket and /v2/market/{id}/auctionhouse. Both use up to 100 entries per request. Four permitted live calls on 21 December confirmed two pages each at limit 10. Item 23 had total 2917, offsets 0 and 10 and cache_delay 3600. Global ongoing auctions showed delay 900 and repeated the previous end time at the ASC from boundary. Both publications were older than the advertised minimum interval. These are delayed observations. Per-item ongoing and bonus-filtered calls are schema-based and tested offline. The two ignored exports had 18/67 and 15/33 listings versus metadata totals with no next link. Treat those scans as incomplete.

Rebuild numeric continuations on the same endpoint. Validate scope, publication, totals where supplied and monotonic progress. Keep validated rows from partial scans. Only complete scans update absence within a watch. A cap, ambiguous full final page, missing boundary, malformed equipment, transport error or older publication cannot withdraw prior observations. Local Ranked filtering uses rarity or bonuses. Named bonus watches filter ongoing auctions locally. Item Market uses the documented weapon bonus parameter. No arbitrary URLs, seller or buyer details are saved.

market_listing stores selected source fields and ordered bonuses by item, feed and identity. Item Market supplies a UID but no listing ID or subtype, so repeat listings of one UID can merge. Auctions use their own ID. The market_status view checks auction_raw by primary key and distinguishes completion evidence, elapsed end time, changed scope, observed and no longer observed. None proves a sale. Preserve first and last seen, source time and up to ten prior changed versions. Hourly cleanup removes at most 5000 live rows unseen for 30 days, never completed history. Small watch scope and primary keys avoid extra indexes. Queries apply existing typed predicates to projected JSONB with four-second limits.

One page per source costs about five requests per watched item per hour, up to fifteen for three pages each. The single task spaces requests by at least 16 seconds (roughly 225/hour maximum). Busy watches can run late. The shared budget still covers all requests. At an illustrative 1 KiB per current row, 10,000 observations need roughly 10 MiB before retained changes, indexes, WAL and table overhead. Actual size depends on churn. Measure pg_total_relation_size('market_listing') after activation.

## Cross-market history (0.2.1-rc.1)

`utils.equipment_history` reads schema 5 without materialising another copy. Live result pages share a batched lookup over sold UIDs. The detailed view also checks unconfirmed completions, which can require scanning typed facts outside the partial sold index. Queries have four-second timeouts. The timeline retains the latest 500 events ordered by publication or completion time, separately recording available observation times. It links auction IDs only when the UID matches and the item ID does not conflict. Equal-time events have no inferred order for price changes. Conflicting attributes remain attached to their own observations.

In the existing ten-entry change array, an absence marker records the UID, publication and observation time on an observed-to-absent transition following a complete scan. Reappearance preserves the previous version even when its price is unchanged. Earlier disappearance times cannot be reconstructed. No historical evidence is rewritten. The mixed-publication safeguard remains in force. Production Benelli pagination on 21 December returned timestamps 1797854074 and 1797854114 on adjacent pages. Investigate future coverage without treating mixed pages as a complete snapshot.

## Approved roadmap and dependencies

The [release register](roadmap.csv) and [backlog](backlog.csv) define sequence and status. The following are planned extensions inside the current application and PostgreSQL database. Preserve the collectors, checkpoints, raw evidence, legacy commands and mounted files. Use automated tests and concise release reviews. No additional bot, paid service or infrastructure is required. All purchases, bids and sales remain manual.

### 0.2.2 — optional TornW3B coverage

The [API investigation](TORNW3B.md) recommends deferral. If cleared, route anonymous reads through a separate budget capped at five requests per rolling minute across TornW3B, or lower where required. Keep the existing Torn client and its 30-request limit separate. Start with ranked equipment and individual bazaar listings. Map observations into existing normalisation and UID history with provider, origin market, provider listing ID, equipment UID, item and attributes, rarity, bonuses and values, quantity, price type, source time and local observation time. Keep unknowns explicit. Validate links and distinguish a seller's bazaar from an individual listing.

Preserve each source observation within permitted retention. Use corroborated IDs to group duplicate listings without losing provenance. A UID alone cannot identify a relisting. Check source clocks and pagination before reporting coverage. An ask, bid, expired record or disappearance cannot establish a sale. This source is optional for every following milestone.

### 0.3.0 — deterministic valuation and currency reporting

The [sales-v1.1 methodology](VALUATION.md) is implemented in `utils/valuation.py`. The pure estimator accepts normalised targets and eligible evidence. `utils/valuation_queries.py` resolves five input modes over schema 5 with bounded queries. UID resolution reuses equipment history. A separate UID sale query preserves historical cutoffs. `utils/valuation_backtest.py` reports chronological comparisons to a recent median. `utils/currency.py` performs local decimal conversion. No new cache, API call, worker, storage or schema is needed.

Use our confirmed auction sales as primary evidence. Reuse typed facts, ordered bonuses, comparable queries and UID history. Match item identity, rarity, bonus combinations and values, equipment attributes, recency and individual history. Explain selected and excluded evidence, adjustments, model version and limitations. Return insufficient evidence when necessary. Keep observed prices separate from completed sales.

Backtest on chronological holdouts. Exclude the target sale, later events and future UID observations. Fit any parameters only on earlier training data. Distinguish historical replay by completion time from what the bot actually knew at the cutoff. For the latter also require evidence received by that time. Backfilled rows and mutable current watch state cannot prove contemporaneous knowledge. Record cutoffs, errors and abstentions.

Use one configurable conversion service. For a nonnegative amount in Torn dollars retain the exact ratio to T$23,500,000 per Donator Pack, separately round up to whole packs required, and compute indicative GBP replacement cost from the unrounded equivalent at £77.17 per 25 packs. Use decimal or rational arithmetic and round only for display. Show the rate and effective time. GBP conveys replacement cost only and carries no cash-out implication.

### 0.3.1 — confidence and liquidity

Estimate.assess() evaluates [evidence-v1](VALUATION.md) on demand after UID and source checks. It reuses up to 500 selected confirmed sales and five prior UID sales. No additional reads, schema, collectors or external calls. Comparable frequency and UID gaps are independent of individual listing duration. Disappearance supplies no sale evidence.

### 0.3.2 — personal watch and reminders

Schema 6 adds personal_auction under transaction lock 810106 after schema 5. The primary key pairs Discord owner and auction. Private operations bind the interaction user. Shared refreshes update only public equipment observations and scheduling state. Claim queries use indexed due times, batches of 20, row locks and SKIP LOCKED. Confirmed completion uses auction_raw by primary key. Elapsed watches remain eligible for extension checks for an hour. Missing data preserves the recorded end. The user removes retained records.

The in-process worker checks for due reminders every five seconds plus processing time, independently of refresh HTTP. Normal rechecks take up to 45 seconds with earlier deadlines at reminder boundaries. Extensions rearm only thresholds now outside their window. Reserve due events before private delivery, recheck ownership token, preferences, end and completion before sending. A crash either side of DM acceptance can leave a visible unconfirmed reservation. Prefer a possible missed reminder to replay. Failures stay visible privately. No fallback channel. No exactly-once guarantee.

[Torn OpenAPI 6.29.1](https://www.torn.com/swagger/openapi.json) documents public GET /market/{id}/auctionhouselisting as a single listing with a 15-minute ongoing cache. No pagination or guaranteed publication timestamp. Report retrieval age separately. Reuse shared observations, then use the existing auction credential route and 30-per-minute client. A lookup may occur on add. Background refresh takes at most one ID every 20 seconds per process, normally at most once per ID per 900 seconds. No network requests inside database transactions.

GET /user/auctionhouse returns the authenticated seller's listings with all, ongoing or complete categories, from/to, sort and limit 20 by default up to 100. It requires Limited, Full or sensitive Custom access. It offers no verified personal bid history, freshness or Discord-to-key binding for this use. No user endpoint calls, discovery or outbid inference. No buyer or seller identity stored by this feature.

Manual maximums never follow model changes. For eligible valuations the illustrative ceiling is max(0, min(net minus $10m, floor(net × 100 / 115), $200m)). It ignores existing commitments. Funding excludes elapsed and completed watches without claiming that cash has been released. Keep upgrades and the future ledger independent.

### 0.4.0 — independent acquisition strategies

Evaluate both decisions independently and allow either, both or neither. Keep equipment, holdings and preferences private to each user. Match item and slot, required and preferred bonuses with minimum and preferred values, minimum stats, target and maximum prices, priority, owned versus equipped items, replacement rules, full-set effects and helmet exceptions.

The initial owner profile prioritises Dexterity, broadly balances Strength and Speed and has very little Defence. Start with Dune armour and a Riot Helmet. Target Vanguard by slot, with Delta and Marauder as intermediate upgrades. Once Vanguard is owned for a slot, normally consider lower-priority armour there only for resale. Later assess hit avoidance, mitigation and effective health separately using verified mechanics. A combat simulator is outside scope.

Resale defaults are T$1bn capital, T$10m minimum net profit, 15% minimum net return, exceptional at 25% or above and 20% maximum exposure per item. Apply these constraints only to resale. Let N be conservative resale proceeds after selling fees, C the total acquisition cost including fees, and A the capital available after commitments. Require C ≤ min(N − minimum profit, N / (1 + minimum return), A, exposure cap). Deduct acquisition costs when translating that ceiling into a maximum price, solving for variable fees and rounding down. Reject infeasible purchases. Report net profit N − C and return (N − C) / C for positive C. Require confidence, liquidity and trend checks before issuing guidance.

### 0.4.1 — actionable Discord alerts

Use private delivery, configurable thresholds and duplicate suppression. Include classification, equipment, bonuses, relevant stats, source, verified direct link, ask or bid, observation age and freshness caveats. Include estimated fair value, conservative resale where applicable, maximum purchase price, estimated net profit and return where applicable, comparable count, confidence, pack equivalents and optional GBP. Suppress stale or weakly supported bargain claims. Only use sources cleared for alerts.

### 0.4.2 — manual trading ledger and later releases

Record UID, confirmed purchase price and acquisition date, listing price, selling fees, confirmed resale price and sale date. Keep historical conversion rates and derive realised profit, return percentage and time held from confirmed entries. Defer advanced portfolio reporting, capital allocation, inventory management and dashboards until opportunity detection and alerts work reliably. Preserve the existing 0.5.0 financial migration, 0.6.0 dashboard and integration, and 1.0.0 production validation milestones.

## Target and boundaries

Maintain separate Faction Bot and Coach applications. Any future migration of legacy commands requires approval and replacement validation. Account-wide API coordination and authenticated interfaces are future work. No automated bidding or purchasing.

## Schema 7 · Opportunity selection
Use /equipmentprofile action:preset once for the optional Dexterity build. It adds missing entries only. List shows two entries per page. Set owned or rule with exact Torn name, slot and priority. Replacing by name overwrites its fields. Higher priority replaces lower. Equipped is separate from owned. Use exception for slot overrides. set_name requires owning the rest of a set, independent_head exempts the head. Minimum attributes and required bonus are gates, preferences and targets are advisory. No combat scores.

Use /tradingpolicy for tighter limits, a fixed cost in Torn dollars or a manual available amount. Reset restores defaults. /opportunities shows one private result per page including evaluation ID, observed price, headroom calculation and reasons. Check strategy:coverage and /marketstatus. Links are market landing pages. Bids can rise.

A two-minute cycle scans up to 500 newest enabled observations and batches profiles by 25. Owner zero is the public baseline. Reuse evidence for unchanged observations up to 15 minutes. Incomplete scans, UID conflicts, expired auctions and publications older than two feed intervals suppress eligibility. The 30-day record is unique by owner, revision, source, listing and publication. Reassessment refreshes that row. Cleanup is bounded. A new profile revision may take a cycle to appear. No new provider or API budget. Initial expansion candidate is ranked Assault Gloves 669 after three healthy single-page feeds. Allow about five requests per hour per additional one-page watch. Defer broad weapons until pagination remains consistent.

## Schema 8 · Opportunity alerts
Use /opportunityalerts report or example for seven-day evidence (newest 5,000 decisions). With no profile you see the public policy baseline. Updating preferences creates a private profile. Settings support personal, resale and combined filters, exact equipment name, stricter profit, return, match and price limits, UTC quiet hours, frequency in minutes and optional two-result digest. Reset restores defaults. Delivery destination is private or off.

Schema 8 stores decisions keyed by evaluation. A per-owner lock protects rate and cross-source UID checks. Only fresh matching snapshots qualify. Revisit withheld results after quiet periods and price changes. Suppress repeats unless price improves by at least 5%, expected profit improves by T$5m or a second strategy qualifies. A new publication can qualify after a meaningful change. No live delivery path is enabled. Any future activation requires explicit owner authority and a reviewed change to LIVE_APPROVED. Owner zero can never receive a DM. Delivery failures are recorded without automatic retries. Outcomes are subsequent same-item UID sales only and establish no personal transaction.

Review the initial seven days after deployment alongside subsequent development. Monitor scan age, would-send volume, duplication and missing evidence. Incomplete scans remain protected. No expansion beyond the four watches pending longer publication coverage.

## Schema 9 · Manual ledger
Use /ledger action:buy uid:<UID> item_id:<Torn ID> name:<item> category:<slot or class> purpose:resale source:auction price:<paid> costs:<additional>. Set personal for upgrades. Optionally record a matching watch or evaluation ID, free-text bonuses, attributes and notes. Date accepts ISO UTC or offset, default now. Use the returned position ID for all later actions. Repeated listing actions record dated asks with source. Use sell with actual price, fees, additional costs, date, source and confirm:true. Omitted costs and fees mean zero. No observed sale changes a position.

Inventory lists held items. Open shows resale stock. Show includes recent asks, indicative valuation and any later matching sale where item ID and UID agree. History pages through revision summaries. Correct_buy, correct_listing (latest), correct_sale, reopen and void retain snapshots. Sale edits, reopen and void require confirmation. Private export pages contain at most 500 rows, including marked voids and registration-time rates. Reports use current replacement rates. Up to 1,000 positions including voids and 100 listing entries per position. No private bank access.

Capital and performance use integer dollars. Open resale cost includes acquisition costs. Net sale proceeds deduct fees and extra costs. Personal inventory is separate. Available recorded capital deducts open resale stock, unlinked reported bids and cumulative net losses, excluding gains from reinvestment. A linked watch or currently held UID is counted once. Unsettled bid reports remain until cleared, even after elapsed ends. Unknown committed amounts block private resale eligibility. The Vanguard goal view uses positive cumulative realised resale profit only. It cannot verify cash on hand.

The nine schema versions are additive. Trade mutations and snapshots share an owner lock and transaction. Private opportunity settings receive a new revision after trades. Smoke checks use in-memory examples and read-only schema queries. Do not create fake production trades.

## 0.4.3 scheduling
See [clock alignment, reporting and rate accounting](releases/v0.4.3.md). Existing schema 9 JSONB stores recheck metadata. Only the process client records network attempts.

## 0.4.4-rc.1
The [bounded worker](releases/v0.4.4.md) supersedes the 500-row snapshot and earlier four-watch hold. Schema 9 is unchanged.

## 0.4.5-rc.1
See [timed reassessments and retained decision checks](releases/v0.4.5.md). No new schema or HTTP path.

## 0.4.5-rc.2
The [operational release](releases/v0.4.5-rc.2.md) narrows verified ranked books locally. Existing schema 9 checks also retain fair value. No extra service or schema.

## Programme 5

Discovery uses one observation snapshot with validated opportunity decisions. Interactive calls release the DB slot before contacting Torn. Owner choices use bounded random handles for five minutes. Comparisons retain up to four selections per owner for 15 minutes in memory. Strategy and saved-search state share the locked equipment profile. Strategy edits use the existing revision protocol. Saving or acknowledging a query does not advance an existing evaluation revision. Historical research is a bounded sample with independent evidence labels. No new database, listener or persisted third-party data.
