# Torn Coach handover · Market Intelligence v1

Coach development can start with synthetic responses from the [OpenAPI contract](integration.openapi.json) and the examples below. Railway deployed application 4c0f60e with no active grants. Health and equipment returned 404 with no-store on 22 December 2026. Authenticated access was tested locally with synthetic identities only. No owner mapping, bearer or activation is supplied by this release.

## Responsibilities

Keep both apps and databases independent. Coach owns training, progression, missions, merits and recommendations. Use Market Intelligence for market evidence, manual inventory, acquisitions and recorded financial state. Do not copy history or implement a second valuation engine. No database connection, shared Torn key, dashboard code, browser access, automatic alerts or trading actions are needed. Neither integration nor a missing response should interrupt coaching.

## Configuration checklist

1. Read [the contract and grant procedure](INTEGRATION_API.md). Use the exact HTTPS host below from the Coach backend only. The current deployment has no verified private Coach peer. Do not change TLS validation or follow redirects.
2. Keep the Coach feature off until a grant is provisioned. Generate a distinct secret for market-only reads. Coach retains the raw token in a protected backend secret. Market receives only its digest mapped to the literal string `market` in COACH_BINDINGS. Enable COACH_API_ENABLED only when provisioned. Smoke-test health and conversion before equipment queries.
3. Before any private grant, confirm consent and ownership on both sides. Bind the approved authenticated Coach account to its own backend secret reference. Map only that grant digest to the verified Market Discord snowflake string in Market configuration. Set COACH_PRIVATE_ENABLED to 1 only after confirmation. Do not use any ID, token selector, host or URL supplied in chat, by a model or by a browser. No cross-user fallback or shared private cache.
4. On revocation remove the digest, restart Market and retire the Coach secret. For incident containment disable COACH_API_ENABLED and redeploy. Keep request and response bodies and Authorization out of logs, tracing, client errors, chat transcripts and model prompts.

## Example backend client

This example assumes an existing async aiohttp backend. Create a dedicated session once per application with no default authorization, cookies, proxies or tracing. The backend supplies the token through its secret manager. The caller must use a fixed operation and validated input. Never implement a general HTTP proxy.

```python
import asyncio
import aiohttp

BASE = "https://endearing-reprieve-production-5dddb4f7.up.railway.app/integration/v1/"
MARKET = {"health", "valuation", "comparables", "observations", "prices", "conversion"}
OWNER = {"equipment", "targets", "upgrades", "resale", "watches", "capital", "portfolio", "vanguard"}


async def read_market(session, token, operation, fields=None):
    if operation not in MARKET | OWNER or not token:
        raise ValueError("Unavailable operation or grant")
    async with session.post(
        BASE + operation, json=fields or {}, allow_redirects=False,
        headers={"Authorization": "Bearer " + token},
        timeout=aiohttp.ClientTimeout(total=8),
    ) as response:
        if response.status != 200:
            # Return status only. Do not attach the request or error body.
            return response.status, None
        payload = await response.json()
        if payload.get("version") != 1 or not isinstance(payload.get("data"), dict):
            return 503, None
        return 200, payload


async def lookup(market_token, uid):
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(),
                                     trust_env=False) as session:
        try:
            status, body = await read_market(session, market_token, "valuation", {"uid": uid})
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return None
        if status != 200:
            return None
        result = body["data"]
        if result["unreliable"] or result["fair"] is None:
            return None
        return result  # Retain confidence, liquidity, cutoff and limitations.
```

Use the same helper with a verified owner grant and `"equipment", {"page": 1}` for recorded equipment. Request targets, watches or capital separately only when needed. Serialize requests, limit each grant to 12 per rolling minute and the service to 30 total. Respect 429 by waiting at least 60 seconds. Back off on 503. A 404 during rollout or before activation is expected. Do not retry a 400, 401 or 403 without correcting the cause.

## Acceptance scenarios

* Until provisioning, both health and equipment must return 404. After market activation health returns 200, a missing or invalid token gives 401 and a market-only grant gets 403 for equipment.
* Use synthetic independent owners to check ownership, pagination and no private notes. Verify two consenting owners before enabling multi-user production use. Explicit owner selectors must fail. Do not test against another user's live data.
* Compare valuation and comparables for a known UID with /valuation. Preserve weak evidence and explanations. Empty, stale or incomplete observations cannot establish a sale. Never compare a bid as if it were an asking price.
* Test conversion with amount 100 and dollars_per_pack 50. Expect two whole packs. Cash and holdings reflect manual records. Missing caps, reminder times and notional funds do not establish affordability, delivery or actual balances.
* Use source timestamps and health when displaying persisted evidence. Do not substitute the response time or consume more Torn calls on failures. Continue coaching without the optional market panel during an outage.
