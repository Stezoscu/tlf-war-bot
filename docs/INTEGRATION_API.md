# Market Intelligence read API v1

[OpenAPI 3.1](integration.openapi.json) · [Coach handover and client](TORN_COACH_HANDOVER.md)

## Boundary

Market Intelligence owns equipment observations, completed sales, valuations, acquisition profiles, watches and recorded trades. Coach owns progression, strategy, missions, merits and coaching. Each keeps its own repository, service, PostgreSQL database and credentials. The only previous HTTP surface was the interactive dashboard. Its Discord login, cookie, CSRF and action handlers remain separate. This adapter reuses the HTTPS listener, database pool, valuation resolver, opportunity decisions, ledger and planning services. No new service, database grant, background task, Torn call or write path.

Railway inspection found the market service and database in production and no identifiable Coach service there. [Private networking](https://docs.railway.com/networking/private-networking) requires sharing a project environment. Use the existing [HTTPS edge](https://docs.railway.com/networking/public-networking) for this topology. Only the exact configured Railway host and forwarded HTTPS are accepted after edge verification. Do not point this build at an internal HTTP alias. Reassess private routing if topology changes.

## Authentication and provisioning

All access is off by default. Apply settings to the Market service only. Never exchange these through chat, Git, browser code, query strings, command arguments, telemetry or logs. Keep credentials distinct from Discord, Torn and database secrets. See [OWASP REST security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).

1. Generate 32 random bytes per grant with a secure secret manager. Encode as 64 lowercase hexadecimal characters. Store that opaque bearer only in Coach backend secrets. Compute the lowercase hexadecimal SHA-256 digest of the **64 ASCII characters** locally in the trusted provisioning context. No printing. Neither the original bytes nor a trailing newline form the digest input.
2. Set COACH_BINDINGS to a JSON object mapping digest strings to the literal string `market` for market-only access or to the verified Discord snowflake **as a decimal string** for one owner. Maximum 32 entries. Invalid or duplicate bindings close all routes. COACH_API_ENABLED must be `1`. COACH_PRIVATE_ENABLED must also be `1` if any owner mappings exist. Flags are read at startup. Start with market-only grants and the private flag absent.
3. Before a private grant, obtain owner consent and confirm the authenticated Coach account and Market Discord account independently. Record the approved link on the Coach server. Choose the grant using that authenticated session only. A verified Torn identity alone is insufficient. No caller-supplied subject, Discord ID, player ID, role or header changes the server-side owner. Each private grant covers all eight owner operations plus market operations. A Coach backend compromise can expose all provisioned grants. Restrict deployment and secret access accordingly.
4. Rotate by provisioning a new grant, switching Coach, then removing the old digest and restarting Market. For revocation remove that binding immediately and redeploy. Set COACH_API_ENABLED to 0 to close everything. Disable owner mappings and remove their digests to return to market-only mode. Remove secrets on Coach too.

## Wire format

POST JSON objects to `/integration/v1/{operation}`. Include Authorization with the Bearer scheme and Content-Type application/json. Use a standard length-delimited UTF-8 body up to 2048 bytes, including `{}` for no arguments. No Origin, cookies, browser fetch metadata, compression, chunked requests, duplicate fields or query string. TLS validation required. Never follow redirects. All operations are read-only. The success envelope is `{"version":1,"as_of":1797900000,"data":{}}` with operation-specific data. All timestamps are UTC Unix seconds. Monetary amounts are whole Torn dollars except statistical medians and explicit conversion values. Use lossless int64 parsing. Missing optional observations are null. Do not treat null as zero.

Paged requests accept optional integer page 1–75, default 1. Responses contain page, total and items with up to 20 rows. Stop when page × 20 reaches total. Pages are independent snapshots and can shift during collection. Use source and identity together to reconcile observations. IDs are positive integers. Unknown request properties are rejected.

### Market operations (all grants)

| Operation | JSON request | Data and interpretation |
|---|---|---|
| valuation | UID or manual target below | fair, lower, upper plus evidence. Unsupported or unreliable estimates return null prices. |
| comparables | Same target | Unweighted median of selected completed sales, recent_30d and effective sample size plus evidence. No raw records. |
| observations | item_id, optional page | Paged source, identity, name, item_id, uid, rarity, price, kind, stamp, ends and issues. |
| prices | item_id | Separate ask and bid objects with count, lowest, median and newest. Only fresh positive observations without issues. No confirmed sales implied. |
| conversion | amount, optional dollars_per_pack integer and gbp_per_25 decimal string | dollars, rates, calculated_at, fractional packs and gbp as decimal strings, whole pack count and whole_gbp. Defaults use VALUATION_DP_DOLLARS and VALUATION_GBP_PER_25. Overrides apply to this request only. |
| health | {} | feeds with watches, usable, due, incomplete, failures, stale and last_complete by source. Also primary_completed, primary_failures and indexed. |

UID example `{"uid":123456}`. Manual example `{"item_id":23,"rarity":"yellow","bonus":"Warlord","value":15,"damage":46,"accuracy":69}`. Use yellow, orange or red. Optional second and second_value must be paired. Use armour instead of damage and accuracy for armour. Quality alone is weaker evidence. Values and stats are finite nonnegative numbers up to 1,000,000. Supported bonus and statistic combinations follow the Discord valuation service.

Both valuation operations include item_id, uid, cutoff, observation_stamp, model, method, confidence, liquidity, unreliable, limitations, matches, oldest and newest. Model and evidence versions evolve independently of this API. Estimates use up to 500 eligible prior sales and the existing matching policy. Historical coverage and capped samples limit confidence. Unreliable evidence or insufficient samples must not drive inferred trades.

### Owner operations (bound grant only)

| Operation | JSON request | Data and interpretation |
|---|---|---|
| equipment | optional page | Recorded name, slot, uid, priority and equipped flag. Manual declarations only. |
| targets | optional page | Profile rules including targets, maximum, effective_limit, priority, slot, required and preferred bonuses, stats and set preferences. Null limits are unconfigured. |
| upgrades / resale | optional page | Paged matching decisions plus evaluated time, stage, applicable limit and valuation evidence. Population counts observed inputs, not opportunities. |
| watches | optional page | Active auction numbers, UID, end, publication and fetch times, missing, pending and failed status, remaining enabled reminder_times and ceiling_enabled. No private notes. Past unsent times can be due. Extensions can change them. |
| capital | {} | Recorded capital, stock, committed, unknown commitment count, available, potential, uncapped and uncommitted. Check unknown before using available. No live cash claim. |
| portfolio | optional page | Open nonvoid positions with purpose, UID, acquisition time and cost plus personal, stock, realised and closed totals. |
| vanguard | {} | Covered and missing slots, allocation_percent and notional_funds from allocated positive realised resale profit. Verify unspent funds separately. |

## Freshness and limits

as_of is report time, not source publication time. stamp is the source clock. Incomplete, superseded, conflicting, future, expired or stale observations are unsuitable for decisions. Maximum ages are 7200 seconds for Item Market asks and 1800 for active bids. Due feeds may still be fresh. Cached decisions require current matching evidence and policy within 1800 seconds. Results cover enabled watches only. Empty results cannot establish absence. No bazaar feed or live alert activation.

One concurrent report per process, 12 authenticated attempts per grant and 30 total per rolling minute per process. A restart clears counters. Read-only repeatable-read transaction, two-second statement limit and five-second handler timeout. Maximum 1500 observed listings and decisions, 1000 ledger positions, 80 owned entries and rules each, 30 watches. These limits are independent of the shared 30-call rolling Torn budget. Coach must account for any Torn calls of its own and coordinate overlapping player or IP quotas. Never fetch Torn to compensate for unavailable data.

Errors return a single error field on handled routes. 400 invalid_request includes unknown or ambiguous targets, invalid combinations and unavailable bounded input. 401 unauthorized means missing or invalid grant. 403 forbidden covers scope and transport violations. 404 unavailable covers disabled, unready and unknown operations. 429 busy or rate_limited includes Retry-After 60. 503 unavailable covers temporary dependency errors and timeouts. Reject non-JSON edge failures safely. Never retry authentication failures. Back off with jitter on transient failures. Do not cache private bodies or log request/response data. New optional fields can appear in v1. Breaking changes require a new version path.

## Additive 0.9.5 operation

POST /integration/v1/strategy accepts the same owner bearer and optional page (1–75). It returns version 1, as_of and data containing page, total, budget and up to 20 items. Each item includes kind (owned or targets) and allowlisted [strategy fields](strategy.schema.json) with null for omitted values. Budget is the configured Strategy amount. Existing equipment and targets continue to expose separate Setup data. No saved queries, notes, financial transactions, writes, browser sessions or caller-selected identity are supported. See [OpenAPI](integration.openapi.json). No change to the Coach client.
