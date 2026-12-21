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
