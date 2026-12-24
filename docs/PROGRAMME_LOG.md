# Programme release evidence

## 0.5.0-rc.1 Legacy financial evidence

JSON stays authoritative. Two source accounts contain integer balances only, including support for loans. The insurance cursor is a timestamp and 25 coverage events carry sender, timestamp, coverage end and message. Preserve three-hour rules. Store only sender, time, coverage end and occurrence identity in PostgreSQL. Trading stays separate. No historical cash events inferred.

Schema 10 compares opening plus signed deltas every five minutes. /bank_history returns the caller's last ten mirrored entries. Existing administrator commands use interaction receipts and the original single-process file writer. Corrections use compensating /bank_adjust. If interrupted between writes a pending receipt blocks that account until manual comparison. Never replay automatically. Compare totals before any future read switch. No switch authorised by this implementation.

Railway 3055b15 · Schema 10, 46 commands, two balances equal and 25/25 insurance rows. No pending receipts, auction backlog, primary failures or live deliveries at 15:45 UTC.

## 0.5.1-rc.1 Portfolio and capital

/portfolio shows four open positions per page. Use /ledger for purchases, listings, sales, corrections, category concentration and date details. Match /equipmentprofile owned and equipped flags by exact UID. No private Torn inventory scope requested. No inferred disposals. Verify listings and bids manually. Save marks with the save option to compare later fair prices in the same position revision history. Missing, conflicting and unreliable evidence suppresses marks.

Confirmed expenditure comes only from manual ledger transactions. Active watch limits indicate potential exposure. Linked watches and held UIDs are excluded. Bid commitments are self-reported, never automatically confirmed, and unknown amounts block resale screening. Headroom excludes gains and personal inventory. Resale release is a page subtotal only.

Railway 59d6012 · 47 commands, schema 10, empty portfolio for synthetic identity, queue empty, zero primary failures. At 17:03 UTC 886 observations, 674 attempts in 4456s, peak 21 and no waits. Added ranked Delta Pants 672 after verifying 75 sales in 90 days and prior positive pair. Nineteen shared watches.

## 0.5.2-rc.1 Trading results and goals

/tradeplan results groups manually confirmed resale performance by category, recorded bonus text and venues. Only linked estimates frozen by purchase time count. Missing or later estimates stay excluded. /tradeplan goals uses /equipmentprofile rules and slots, the lowest matching fresh observed ask or manual target, plus an optional percentage of positive realised net. Compare alternatives individually. Recheck spending before relying on the notional allocation. No set or combat assumptions.

Delta Pants first complete scans returned 29 asks and two auctions. At 17:07 UTC 6939 retained decisions across 932 listings, 19 early, none near, one closed above ceiling and 18 pending. Nine priced forward closes, median absolute error 3.6%. Keep silent. Tests initially spanned a host clock jump. Fresh full run passed.

Railway 73fa082 · 48 commands, schema 10 and empty private planning and portfolio read checks passed. Both balances and 25 insurance records still match, with zero queue or primary failures.

## 0.6.0-rc.1 Private dashboard

/dashboard issues a private, single-use Discord code for a two-minute window only when configured. Only the issuing Discord account's data is available. One 30-minute in-memory session per account. Restart or sign out ends access. No owner ID is configured or inferred. Every view reads existing records under that identity. Empty profiles see the anonymous monitoring baseline. Bank data is excluded. History uses the latest 100 matches, default 90 days. No Torn requests on page load.

No Railway public domain was available. The listener is disabled unless DASHBOARD_HOST exactly matches the Railway-provided RAILWAY_PUBLIC_DOMAIN under up.railway.app and PORT is present. No variables or networking changed. Before enabling, confirm approval for public routing, review installed HTTP dependencies and trusted proxy handling, then verify HTTPS redirects, host/protocol enforcement and log redaction. Use /dashboard privately. Verify expiry, replay rejection, logout and two-account separation via external HTTPS before relying on it. Unset DASHBOARD_HOST to close. No secrets in URLs. Session controls follow [OWASP session](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) guidance.

Railway ef322aa · 49 commands and 22 server-rendered views checked through read-only Railway SSH as a synthetic identity. Historical and UID valuations rendered. 37/38 scans complete. Listener closed, no public domain. No external browser login performed.

## 0.6.1-rc.1 Dashboard controls and private exports

Use /dashboard view to choose your landing page without putting filter data or codes in the URL. Save one private historical filter, manage active shared-feed watch reminders and bid reports, edit existing target budgets, allocate realised gains, configure silent preferences or record manual ledger events. Corrections retain ledger revisions. Downloads contain the latest 500 positions. Use Discord for removing watches, new profile rules and voiding entries. Resale ceilings now share policy and capital logic. Replay protection rotates the form token on mutations. Reload the root page after using an old tab. Never resubmit after an uncertain response without checking history.

22 December at 17:15 UTC · all 6054 historical fingerprints present, primary and reconciliation streams without failures. All 25 insurance event tuples match including multiplicity. 916 observed listings across 19 items. ArmaLite still incomplete. A sample near publication rollover had only eight fresh auction feeds and seventeen fresh market feeds. Keep invalid scans suppressed. All 13 older would-send labels were early bids. No personal rules configured, so personal opportunity effectiveness remains unmeasured. No new credentials, payments, backups or external integration.

Railway 3a12710 · Schema 10, 49 commands and 22 private views rendered offline against production at 17:19 UTC. Historical and UID valuation checks passed. 605391 indexed, no backlog or primary failures, 6054 historical pages and fingerprints, both balances and 25 insurance events matched. 19 fresh auction and 18 fresh complete market feeds. ArmaLite mixed clocks. 916 observations. No live deliveries.

Seven-day window as of 17:19 UTC · 7120 retained decisions over 932 distinct listings. 4514 validity suppressions and zero duplicate alert suppressions. Zero immediate or near opportunities. Nineteen early candidates with 18 pending and none unknown. One closed above cap. Auction 605725 closed at 158372773 against 122599565. Even before adding 5% or 10% acquisition premiums, the illustrative result was a loss of 17383273. No actual trade inferred. Of 10 matched closes, 9 had forward prices and all nine were within 20% with 3.6% median absolute and +2.7% median signed error. Do not tune. Keep notifications disabled and hold coverage at 19 given the observed restart peak of 27/30 with zero waits. Revisit on 29 December.

## 0.6.2-rc.1 Secure dashboard activation

The existing Railway service uses its generated HTTPS route. DASHBOARD_HOST must equal RAILWAY_PUBLIC_DOMAIN. Remove DASHBOARD_HOST and redeploy to close. Every boot starts locked while two synthetic identities exercise the real TLS edge. These identities cannot enter database views. Sign-in opens only after public denial, single use, origin and CSRF enforcement, Secure HttpOnly SameSite Strict host cookies, isolation, logout and forced expiry succeed. Requests are limited to the exact host, forwarded HTTPS, root and bounded uncompressed forms. aiohttp updated to 3.14.5. Access logging disabled.

Use /dashboard inside the existing Discord guild and enter the private two-minute code at https://endearing-reprieve-production-5dddb4f7.up.railway.app/. Never share it. A new sign-in replaces the previous session. Expiry after 30 minutes or restart. No assumption of owner identity. No additional service or plan. Traffic uses existing metered resources.

Railway 6c15750 · 49 commands. HTTPS self-check passed on the generated domain, HTTP 301 upgraded to HTTPS, login 200 no-store, unauthenticated export and query 403. 22 production reports rendered. Both balances and insurance matched. No live Discord user impersonated.

## 0.6.3-rc.1 Practical dashboard workflows

Collapsible navigation, quick actions, source links, hash-authorised loading progress, cached bid and ask labels and empty-state guidance. Tested 44 synthetic Edge frames, all 22 sections at widths 360 and 1280, forms expanded without page overflow. Disposable database workflows exercised market lookup, watch registration and updates, sales, owner separation and history. Live owner account interaction remains untested. Tests now reuse one loopback server per suite with new isolated schemas per scenario.

Railway 5ed9387 · Verified HTTPS, 49 commands, 22 rendered views, 37 complete feeds, no pending bank entries or ingestion failures.

## 0.6.4-rc.1 Explicit private onboarding

Use /dashboard view Setup. Record a self-reported player ID, available resale limit, personal per-item budget, goal DP and GBP rates, reminder defaults for new watches and silent alert preferences. Add the Dexterity preset for Vanguard, Delta and Marauder rules only. Record Dune, Riot or other owned pieces explicitly. Specify equipped state and independent helmet rules. No private inventory scope assumed. Verify any existing profile entries from older presets manually. No existing profile rewritten. Conversion overrides affect goals in /tradeplan and Vanguard. Service rates still apply to valuations and ledger records.

Railway 99471f2 · 23 views, 49 commands and HTTPS confirmed. No changes to existing holdings or credentials. Identified 468 Assault Boots and 48 Marauder Gloves sales in 90 days. Added ranked items 668 and 679 at 17:50 UTC after verifying capacity.

## 0.6.5-rc.1 Bounded collection and evaluation

Keep the 1500 observation guard. Full population coverage tested in 24 batches of 64 with rejection at 1501. Each profile now writes one atomic batch per cycle using the same revision and timestamp checks. Filtered pages pause four seconds only with at most 14 requests already used, otherwise sixteen. The worker backs off at 25. Contradictory continuation totals stop the scan. Never combine publication clocks.

22 December UTC cohorts on the existing account. Baseline 165/1028s with peak 21. Restart peak 25 with no waits. 17:50 Assault Boots 668 and Marauder Gloves 679 brought population to 1023. 17:52 Dune Helmet 660 and Delta Gloves 674 brought it to 1116. 17:53 Riot Body 656 added after checking headroom. Respective 90-day sales 468, 48, 297, 77 and 375. Observed pair results were negative in aggregate for each. These watches measure coverage and personal alternatives, not profitable trades. Retain the five Vanguard pieces and existing filtered weapon scopes. No active personal watch for live load measurement.

Railway 1e88469 · 24 watches, all ten added feeds complete in one page. Population 1186/1500 at 17:55 UTC, 47 of 48 scans complete. HTTPS verified, 49 commands, 23 sections, zero primary failures and both legacy comparisons passed.

## 0.7.0-rc.1 Daily trading workspace

/dashboard opens Today by default. /today pages 1 to 4 use the same eight sections. Check the most urgent watches, reported commitments, early and near bids, immediate asks and manual cases. Listings are cached and manual review is mandatory. Broad personal matches may lack price caps. Check Setup before acting. The portfolio section marks the two oldest open resale positions, with all holdings in Portfolio. Goals show recorded and missing slots, manual targets or matching asks and notional realised funding. The summary uses aggregate validation only. No automatic trades or opportunity deliveries.

Regression tests cover exact bid ceilings, unsupported valuations, empty goals, ownership, privacy and aggregate fields. Installed Edge rendered all 24 sections at 360 and 1280 pixels without horizontal overflow using synthetic content. No real account transactions performed.

Railway a17c239 · 50 commands, 24 rendered views and 519ms synthetic daily service check. HTTPS verified. Schema 10, both financial checks matched and the completed auction queue was clear. At 18:02 UTC 18 feeds were due while API headroom remained. Follow up within 0.7.0.

## 0.7.0-rc.2 Overdue feed recovery

At 18:02 UTC, 18 feeds were due while process utilisation sampled 14/30. When the claimed job was already at least 45 seconds late, wait four seconds before checking for the next due job. Only after the first minute and with at most 14 requests used. No change to per-publication due times, API limits or freshness. At 25 used the worker still backs off. Check successive publication cycles and actual personal reminders before considering further coverage.

Baseline during the first release rollout was 12 verified closes with 11 priced, all within 20% and median absolute error 3.6%. Of 27 early candidates, one closed above the ceiling, 26 remained pending, none near, none unknown and no fits at either illustrative premium. Keep the 29 December review.

Railway 97983dd · Schema 10 and 50 guild commands. HTTPS verified. All 24 reports rendered, daily synthesis 524ms. 605397 indexed, zero pending, both collectors without failures, 6054 page fingerprints. Two balances and 25 events match. At 18:05 UTC 1189 observations and 47/48 complete feeds. All 24 auctions fresh. Market rollover still recovering. 8047 public decisions on 1207 distinct listings, 5379 validity suppressions, zero actionable immediate would-sends. Personal rule matches require independent review. No live opportunity deliveries. No active personal watches available for load measurement.

## 0.7.1-rc.1 Mobile auction registration

In Discord use /findauction with an exact seller, item substring, exact bonus and optional percentage, UID or auction number. Choose from the first 20 active results within two minutes. In /dashboard select Watches and search, then use Watch this auction. Only that account can use the selection. A new search replaces the previous choices. An empty result never proves absence. /auctionwatch still supports the original controls. /remindertest sends one private test DM to the caller with a 60-second cooldown and leaves reminder state untouched.

Torn [OpenAPI](https://www.torn.com/swagger/openapi.json) 6.29.1 provides no seller-side filter on public ongoing listings. Shared active rows plus one direct ID or exact item feed (lookup among latest 25000 sold records), otherwise up to three global pages. Maximum five supplementary requests per process minute within the same 30 call budget. Search stops at 23 rolling requests. The 90-second result cache and transient seller names never publish absence or persist identities. After restart some seller names need the next refresh.

Optional [copy helper](../tools/copy_auction_id.user.js) for desktop and Torn PDA. Select an explicit visible auction ID label on the manually opened auction page and tap Copy auction ID. No network, storage, background navigation or bidding. No inference from circulation counts. See [Torn scripting rules](https://www.torn.com/forums.php?p=threads&t=16000717) and [Torn PDA script support](https://github.com/Manuito83/torn-pda/blob/master/userscripts/README.md). Syntax checked only. Real PDA clipboard support and live page label availability remain unverified.

## 0.7.1-rc.2 Active command compatibility

The initial rollout 4abf54c collided with historical /auctionsearch before guild sync and legacy startup. Preserve /auctionsearch for completed sales and use /findauction for active selection. 52 guild commands serialised offline before deployment.

Railway 9b1ea26 · 52 guild commands synced and application ready marker confirmed. HTTPS, 24 reports, historical pages, zero auction queue and exact financial comparisons verified. No live user DM sent.

## 0.8.0-rc.1 Armour research and reliable trading workflows

Choose Armour prices and a slot. Compare Vanguard, Delta and Marauder or Assault, Dune and Riot. Each piece shows up to 100 confirmed ranked sales from the last 90 days, price median, inclusive lower quartile from four or more sales, rarity counts and top five bonuses. The example valuation uses the lowest fresh observed ask or the latest sold item with its own sale excluded. Neither proves fair value for a different UID. Funding gaps use the manual target when set and otherwise the quartile. No inferred personal caps. Set prices explicitly in Setup or use the confirmed target form.

The 25 dashboard sections now use six groups and common shortcuts. The login form allows 10, 20 or 30 minutes with matching cookie and server expiry. Edge synthetic checks at 360 and 1280 pixels. Monitoring separates capped from uncapped matches and Outcomes shows illustrative premiums with confirmed auction comparisons. Preserve 29 December review and disabled opportunity notifications.

22 December UTC. Measured 1192 observations before expansion with zero pending evaluations, 21/30 restart peak and no active personal watches. Added Delta Body 671 and Marauder Boots 678 around 18:22 followed by Marauder Face Mask 675 around 18:23 for slot coverage. Respectively 58, 66 and 67 confirmed 90-day sales. Negative historical pair aggregates preclude a profitability claim. All six feeds completed on one page, 1274 observations in total, 53/54 fresh at 18:24. Keep 27 watches. Read one consistent snapshot in 250-row batches and propagate UID conflicts across chunks. The 1500 guard and 64-work batches stay in force. No pagination or trading policy relaxations.

Railway 7973533 · 52 guild commands synced and ready. HTTPS redirect, login, forbidden requests, 25 reports, 30 armour pieces and cached discovery (9 choices with supplementary calls disabled) passed. Synthetic Edge rendered all sections at 360 and 1280 pixels without page overflow. No live owner flow, test DM or device script exercised. Historical 6054 pages and fingerprints preserved, 605405 indexed, zero queue or stream failures. Both bank balances and all 25 insurance events matched, no pending receipts. Keep JSON authoritative.

At 18:29 UTC, 8765 retained public decisions on 1293 distinct listings. 5620 stale or conflicting decisions, zero immediate Item Market sends and zero live deliveries. Seven-day candidate review (latest 5000 auction rows) found 27 early, zero near, one confirmed outside the resale ceiling and 26 pending. Broader forward sample of 12 verified closes had 11 priced, all within 20%, median absolute error 3.6% and signed +2.7%. Too small for tuning. Rollover coincided with startup. Auction freshness fell to 3/27 and recovered progressively. Evaluation backlog drained from a logged 91 to zero. Peak 26/30 rolling in the first 64 seconds with no waits. No personal watches active, so keep current headroom.


By 18:32:35 UTC all 27 auction feeds were fresh again, 26/27 Item Market feeds fresh and ArmaLite still protected for mixed publications. The process used 58 calls in 190 seconds including 31 legacy, 4 completed and 23 active. At this sample 345 personal matches (328 asks and 17 early auctions) had no configured ceiling. These are research matches only. Confirm individual limits before judging affordability.

## Dormant integration and feed reporting

22 December 2026. Railway bfadd8a started with 52 synced commands and first reminder poll confirmed. Only official listing and opportunity sources were stored. Both private surfaces rendered the pending notice. No active personal watch or real DM test. At 19:00 UTC 27 complete auction scans included only seven inside the freshness window. By 19:02 this recovered to 22. The evaluation queue cleared. 0.8.2-rc.1 exposes both feed freshness and due work. Counts can overlap. The 1800 and 7200 second limits and 30 request budget remain unchanged.

## 0.8.3-rc.1 · Coach handover

22 December 2026 at 20:10 UTC. Railway 4c0f60e verified with schema 10, 52 commands, 25 dashboard reports and personal reminder polling. All 54 official feeds were fresh and complete, 605423 auctions indexed and no analytical queue. Both balances and 25 insurance events matched. No opportunity deliveries or active personal watches. No live test DM. Disabled Coach health and equipment requests returned 404 JSON with no-store. No grants configured. Health and conversion services checked read-only. All 339 tests passed locally. Authenticated production validation awaits provisioning. See [handover](TORN_COACH_HANDOVER.md).

## 24 December · Programme 5

Owner extended authority through 0.9.5. Bundled related workflows under the [release brief](releases/v0.9.5.md). Verified 6e03620 in production before changes. The first regression run caught a disabled-source diagnostic regression. Kept the original Market diagnostics. Chrome exposed duplicate view fields which were corrected without relaxing request validation. Kept existing form limits and CSRF rotation. Confirmed disposable PostgreSQL and headless Chrome workflows. Retain the 29 December review.

5a4598a deployed successfully. Verified the version, 53 synced commands, HTTPS gate, independent owner grant count, dashboard entry, access denial, official feed health and aggregate read timings. See releases/v0.9.5.md. The sample showed zero monitored models out of eleven historical Revitalize models. The follow-up favours unmonitored models within the same allowance.
