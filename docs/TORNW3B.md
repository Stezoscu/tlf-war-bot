# Bazaar decision · 22 December 2026

**Dormant release 0.8.1-rc.1.** The owner contacted Weav3r on Discord. Permission remains pending. Silence grants no rights. No automated collection, live samples, third-party persistence or alerts. Deployment covers disabled code and permission notices only. Existing official coverage continues independently.

## Synthetic preview

The published [OpenAPI contract](https://weav3r.dev/openapi-spec.json) informs the fixtures in tests/test_tornw3b.py. Run them with the repository pytest command. No credentials or live calls are needed. The anonymous transport refuses access before networking. No startup job or environment toggle is registered.

Use one shared Budget(rpm) across both routes, with 1–5 calls per rolling minute and Retry-After suppression. Each requested item and route has up to three pages of 100. Cache.refresh accepts an injected client, an item ID and exact name, a ranked flag and a Unix clock. The RAM preview holds at most 20 route and item pairs. It defaults to current only. Cache(history_seconds=N) optionally keeps up to 500 replaced price observations for at most 30 days in synthetic exercises. Expiry is lazy on access or refresh. Restart drops everything. Do not use lazy expiry to promise a contractual deletion deadline.

Only single-unit bazaar asks with positive equipment UIDs enter the preview. A bad page blocks the affected item. Unknown, stale or conflicting evidence cannot prove absence or sale. A 180-second age limit is a provisional simulation rule, not a provider guarantee. A ranked update and the older of generation and last check govern freshness. Content change time is separate. Exact agreement on item, UID and ask merges the routes. Any official observation for that UID takes precedence. Other sellers and unknown IDs cannot supply missing attributes.

The dashboard Market page and private /marketstatus show source and disabled status. With injected fixtures they compare up to three unique asks against completed sales and private limits. These simulations bypass persistent opportunity processing. No ask enters sale evidence. Confirm permitted routes, limits, clock semantics, cache duration, UID joins, attribution and reporting separately before enabling anything. Alerts still require explicit owner approval.

[Torn OpenAPI 6.29.1](https://www.torn.com/swagger/openapi.json) lists /market/bazaar and /market/{id}/bazaar for public-key directory lookups. Specialized results identify bazaars, opening status and customer counts. They lack prices, equipment UIDs and bonuses. /user/bazaar returns the key owner's own listings, with offset/limit, category-dependent details and sensitive access. No supported seller inventory fan-out was established. Do not enumerate sellers or request more permissions. [Torn API guidelines](https://www.torn.com/api.html) require appropriate disclosure of integrated services.

Rechecked the [site](https://weav3r.dev/), [API page](https://www.weav3r.dev/api-docs.html), [OpenAPI contract](https://weav3r.dev/openapi-spec.json) and [terms](https://weav3r.dev/terms-of-service). The route matrix below still applies. Anonymous reads and provider-side caching are documented. Excessive automation is prohibited. No clear grant verified for ongoing private monitoring, even a current-only external cache, UID joins, retained observations or price history, automated private Discord alerts or direct purchase links. This is unresolved permission, not a finding of a blanket prohibition. Numeric ranked endpoint limits, the conflicting full-book caps, stable listing identity, armour stats and underlying observation latency remain open. Do not infer completeness from pages with mixed generation times, missing UIDs or incomplete totals. No third-party budget is active.

## Original proposed wording · owner has contacted Weav3r separately

Hi Weav3r, may I poll /ranked-weapons and /marketplace/{itemId} anonymously for a small equipment watchlist in a private, noncommercial Torn bot, at most five total requests per minute or your lower limit? May I cache current asks in memory, match equipment UIDs to my own auction history, and send private Discord alerts with price and bazaar links? Separately, may I keep UID, price and timestamp changes for up to 30 days? Current-only operation is fine if required. No automated trading, mugging or public feed. Could you confirm route limits, required attribution, deletion rules, timestamp meaning and supported listing links? Thanks.

## Prior review

# TornW3B coverage review · 21 December 2026

**Defer 0.2.2 integration and start 0.3.0 next.** Ranked equipment and individual bazaar listings are useful candidates. Retention and alert permissions, listing identity and route limits need clarification. Our completed sales and UID service already support valuation work.

Reviewed the [API documentation](https://www.weav3r.dev/api-docs.html), [published OpenAPI 3.0 specification, API version 1.0.0](https://weav3r.dev/openapi-spec.json), its linked [usage terms](https://weav3r.dev/terms-of-service), and [Torn's API guidelines](https://www.torn.com/api.html). This is a contract review. No marketplace data requests, key registration, Premium purchase or provider contact. The www specification URL challenged automated access. The public apex specification was readable. Runtime behaviour is untested.

## Read routes under https://weav3r.dev/api

| GET route | Published contract | Relevance and limits |
|---|---|---|
| `/ranked-weapons` | Requires a qualifying filter such as weapon name, rarity or armour set. Bonus value alone is insufficient. Offset starts at 0, limit defaults to 20 and caps at 100. Returns `total_count`, `weapons[]`, `response_time_ms`. | First choice for ranked arms and armour from bazaars and Item Market. No numeric route cap or stable snapshot guarantee verified. |
| `/auction/listings` | Same result shape. Prefer offset to legacy page. Limit 20 by default, maximum 100. Supports auction source and ending-time sort. | Community reports restricted to known equipment UIDs. Price is the observed bid. No documented auction ID or bid count in the shared row schema. HTTP 429 documented without a numeric ceiling. Keep Torn authoritative for completion. |
| `/marketplace` | Unpaged item summary with `total_count`, `items[]`, `generated_at` and `response_time_ms`. Includes item ID, name, market price, bazaar average, lowest price and bazaar count. | Aggregate only. No equipment identity or individual listings. Route cap unverified. |
| `/marketplace/{itemId}` | Full response has `item_id`, `item_name`, `market_price`, `bazaar_average`, `generated_at`, `page`, `total_count`, `has_more`, `listings[]`. Pages start at 1. Default and maximum limit 100. | Best candidate for individual bazaar asks. Restricted coverage excludes private, closed, globally blocked and T$1-or-lower offers. No sponsored row. Skip filler mode which omits identity and time. |
| `/marketplace/{itemId}/traders` | Item ID and name, total count, generated time and traders with player, rating, price, pricelist, activity and update fields. Limit 1–100, default 100. No page or offset documented. | Filtered buy offers can include a promoted trader. Exclude from equipment listings and completed sales. |

The ranked row uses string `uid`, integer `itemId`, `itemName`, `weaponType`, Yellow/Orange/Red rarity, nullable string damage, accuracy and quality, and nullable keyed bonuses with a name (`bonus`), numeric value and description. Other fields are integer price, quantity and marketPrice, nullable playerId, playerName and itemImage, source (bazaar, item_market or auction), date-time `lastUpdated` and nullable auction `endsAtUnix` in seconds. No explicit armour stat, listing ID or direct link is declared. Do not assume every property is present.

Full bazaar rows include integer provider row `id`, `item_id`, nullable string `uid`, player ID/name, quantity, price, market price, total value, `content_updated`, `last_checked` and a sponsored field. A provider row ID is not a Torn transaction ID. Verify ID lifetime across relisting and whether a UID maps to one physical item before joining. Do not synthesise missing UIDs or unverified purchase links.

## Polling and permitted use

The five operations declare no mandatory credential. The provider describes most reads as public. Start anonymously if resumed. Never send a Torn key or buy Premium without explicit approval. Public cache TTL is typically 30–180 seconds. The individual item book uses 60 seconds with last-checked information applied at request time. Keep generation, content change, last check, auction end, collection and last update separate. Cache expiry alone cannot establish freshness or complete coverage.

The specification overview gives the full item route and traders one shared per-IP counter. Anonymous ceilings are 60, 30 and 15 requests/minute for limits 1–10, 11–25 and 26–100 respectively. The item route's optional key parameter instead describes a 10/minute anonymous limit. Confirm which applies. Filler has a separate anonymous 600/minute ceiling and is unsuitable. A provisional shared cap of five TornW3B requests/minute is a maximum, subject to stricter provider rules. Pause on 429 and honour Retry-After. No polling is enabled.

The provider restricts excessive automation, mugbots, unauthorised commercial use and violations of Torn rules. Its account retention policy does not settle how long an outside bot can store listing versions. No explicit permission or categorical ban for private price alerts was verified. Torn requires automatic integrations to be covered by the application's terms and opt-in integrations to link the provider's terms.

## Reopen only when the gaps are resolved

1. Confirm permitted polling, retention of UID observations and derived history, deletion obligations, attribution and private Discord alert redistribution with the provider.
2. Confirm numeric route limits, actual anonymous response fields, timestamp semantics, pagination stability, armour details and verified bazaar or listing links. Use small samples only within known permissions.
3. Test missing UIDs, cross-source duplicates, stale or mixed pages, rate limiting and the separation of asks, bids and sales before enabling any collector. Restrict the first integration to sources with adequate evidence. None of these steps blocks valuation.
