# Current architecture

One Python Discord process runs guild commands, ready-event monitoring loops and setup-hook auction tasks. Existing points, item price observations, thresholds, bank, insurance, trains, war prediction, perks and shoplifting remain in place. JSON data stays on the persistent volume. Lowest returned Item Market prices are sampled. Individual listings and valuations are outside this release.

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

## Target and boundaries

Maintain separate Faction Bot and Coach applications. Any future migration of legacy commands requires approval and replacement validation. Account-wide API coordination, structured market observations, deterministic valuation and authenticated interfaces are future work. No automated bidding or purchasing.
