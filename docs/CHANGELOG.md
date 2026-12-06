# Changelog
2026-12-05: project control baseline; no application changes.

## 0.1.0-alpha.1
Async Torn transport, bounded HTTP timeouts, conservative process-wide request budget, PostgreSQL schema bootstrap, private bank responses, basic alert suppression and health command. Partial tests only; not production approved.

## 0.1.0-rc.1
Atomic legacy writes, purpose-specific credentials with fallback, retained price history, train initialisation, startup summary failure isolation. Seven local tests passed; runtime validation outstanding.

## 0.1.1-rc.1
- V2 points endpoint candidate, shared parser, numeric API errors, UTF-8 test fix.
- Configurable storage, case-insensitive perk names and binary Discord attachments. Seed gear keys are bonus names (74), jobs dataset has 39 keys; no expansion or overwrite.
- Additive auction raw rows, page fingerprints, transactional checkpoint, opt-in collector and health counters. Historical filter and live schema not verified; disabled by default.

## 0.1.1-rc.2
- Historical collector follows prev, canonical complete/100/DESC cursor, validates inclusive boundary and stops advancing on stalls. Raw IDs deduplicated transactionally with checkpoints.
- Invalid key code 2 suspends that credential until restart; health reports count.
- Real response fixtures added. 24 tests passed; live ingestion and restart remain pending.
