# Autonomous Development Programme 6 — In-game Market Intelligence Userscript

## Objective

Bring the existing Torn Market Intelligence functionality directly into Torn's marketplace interfaces through a lightweight userscript compatible with desktop browsers and Torn PDA.

The owner wants to make purchasing and bidding decisions without switching between Torn, Discord and the Market Intelligence dashboard.

Extend autonomous development authority through v0.10.0 inclusive.

Implement, test, deploy and verify related functionality without requesting routine release approvals.

## 1. Existing functionality

Reuse the existing:

- Historical auction database.
- Equipment valuation engine.
- Confidence and liquidity assessments.
- Conservative resale calculations.
- Recommended purchase ceilings.
- Personal equipment strategy.
- Weapon and armour targets.
- Personal auction watches.
- Discord reminders.
- Market observation services.
- Currency conversion.
- Equipment comparison.
- Existing auction ID userscript.

Do not duplicate valuation logic in JavaScript.

Market Intelligence remains the authoritative source.

## 2. Auction House userscript

Develop a lightweight userscript for Torn's Auction House.

Support desktop browsers and Torn PDA where practical.

Inspect the actual Auction House page structure and supported browser data to establish reliable auction identity.

Identify:

- Auction ID.
- Equipment UID where available.
- Equipment name.
- Bonuses and percentages.
- Damage.
- Accuracy.
- Armour.
- Quality.
- Rarity.
- Seller.
- Current displayed bid.
- Top bidder where available.
- Remaining time.

Do not confuse circulation counts with auction IDs or equipment UIDs.

Handle dynamically loaded rows, pagination and page updates.

Avoid duplicate overlays and excessive DOM processing.

Do not introduce unauthorised scraping or background crawling.

## 3. Secure userscript API

Implement appropriate authenticated, bounded batch assessment endpoints.

Do not embed existing service-to-service credentials in the userscript.

Provide a dedicated revocable user-scoped authentication mechanism.

Support secure provisioning through the existing authenticated dashboard or Discord where appropriate.

Do not require users to share Torn API credentials with the script.

Protect private acquisition preferences, financial records and watch information.

Use persisted market observations and historical valuation evidence.

Avoid additional Torn API calls for each displayed auction.

Support caching, batching, request limits and graceful failure.

## 4. Auction assessment overlay

Add a compact intelligence panel to each supported auction row.

Display:

- Bonus name and percentage.
- Estimated fair value.
- Recommended resale purchase ceiling.
- Personal maximum purchase price where configured.
- Expected net profit.
- Expected net return.
- Valuation confidence.
- Liquidity.
- Comparable sale count.
- Donator Pack equivalents.
- Observation age.
- Existing watch status.
- Personal acquisition match.

Use the current displayed bid for indicative calculations only where auction identity and displayed price can be reliably established.

Clearly distinguish the current displayed bid from the server's cached observation.

Do not claim that the auction can be won at its current bid.

## 5. Colour coding

Use compact borders or assessment panels without obscuring original equipment rarity colours.

Suggested classifications:

- Green: actionable resale opportunity meeting all approved criteria.
- Blue: personal acquisition match within configured limits.
- Purple: both personal acquisition and resale.
- Amber: early auction candidate, near miss or manual review.
- Red: above applicable purchase ceiling.
- Grey: stale, unsupported or insufficient evidence.

Include text labels so colour is not the only indicator.

Do not classify an early auction as a guaranteed bargain.

Preserve all existing confidence, liquidity and profitability rules.

## 6. In-game filtering

Add a compact toolbar supporting:

- All auctions.
- Resale candidates.
- Personal acquisition matches.
- Watched auctions.
- Auctions the user is visibly leading.
- Bonus name.
- Minimum bonus percentage.
- Maximum observed price.
- Equipment category.
- Minimum confidence.
- Auction ending time.

Where supported, provide sorting by:

- Expected profit.
- Expected return.
- Price relative to fair value.
- Bonus percentage.
- Time remaining.

Clearly distinguish filtering the currently loaded page from searching the wider marketplace.

Do not claim comprehensive market coverage when only visible auctions have been assessed.

## 7. Direct auction watching

Provide a Watch auction button on supported auction rows.

Allow the user to configure:

- Maximum bid.
- Acquisition purpose.
- Whether they have already bid.
- Reported commitment.
- Default 15-minute reminder.
- Optional five-minute reminder.
- Price ceiling notification.

Reuse existing personal auction watch services.

Display existing watch status and allow updates or removal.

Require explicit user confirmation.

Do not automatically place bids.

## 8. Existing bid recognition

Where the user's identity and the displayed top bidder can be reliably established, highlight auctions the user is currently leading.

Offer a user-initiated import of visibly identified auctions into personal watches.

Do not infer all previous bids from the current top bidder.

Do not automatically create financial commitments without confirmation.

Preserve the distinction between confirmed leading bids, self-reported bids and watched auctions.

## 9. Detailed research

Provide an expandable research panel or secure dashboard link for:

- Comparable completed sales.
- Valuation evidence.
- Price history.
- Equipment comparison.
- Personal acquisition requirements.
- Recommended maximum purchase calculation.

Keep the default overlay compact, particularly on mobile.

## 10. Item Market overlay

Following successful Auction House implementation, extend the userscript to supported Item Market equipment listings.

Display:

- Asking price.
- Estimated fair value.
- Personal acquisition match.
- Conservative resale estimate.
- Maximum recommended purchase price.
- Expected net profit and return.
- Confidence and liquidity.
- Price freshness.

Distinguish immediately purchasable asking prices from auction bids.

Support relevant filters and colour coding.

Do not automate purchases.

## 11. Bazaar overlay

Investigate whether the same overlay can assess equipment listings already visible to the user on Torn's own bazaar pages.

Where permitted and technically supported, reuse the existing valuation services for visible equipment.

Distinguish this user-initiated assessment of visible listings from automated third-party bazaar collection.

Do not activate TornW3B collection without permission.

Do not use third-party data contrary to its usage terms.

Do not perform automated bazaar crawling.

## 12. Performance and usability

Prioritise Torn PDA and desktop usability.

Use:

- Bounded batch requests.
- Short-lived assessment caching.
- Incremental row processing.
- Debounced page updates.
- Graceful network failure.
- Compact mobile layouts.
- Configurable display preferences.
- An option to disable overlays.

Ensure the script does not interfere with Torn's original bidding or purchasing controls.

Do not replace or manipulate bid submission behaviour.

## 13. Testing

Add focused tests for:

- Auction identity extraction.
- Dynamic page updates.
- Duplicate overlay prevention.
- Batch assessment consistency.
- Current displayed bid handling.
- Colour classification.
- Authentication and ownership.
- Watch registration.
- API limits.
- Mobile layouts.
- Unsupported equipment.
- Stale observations.
- Network failures.

Run the complete existing Market Intelligence regression suite.

Use representative synthetic DOM fixtures where actual device testing is unavailable.

Clearly distinguish simulated mobile testing from physical Torn PDA testing.

## 14. Distribution

Inspect the owner's existing userscript repository and distribution conventions where accessible.

Prepare an installable userscript with appropriate metadata and versioning.

Provide installation instructions for:

- Torn PDA on iOS.
- Tampermonkey or equivalent on desktop.

Do not publish credentials or private configuration.

If access to the separate userscript repository requires owner intervention, retain the installable script in the existing Market Intelligence repository and continue independent work.

## 15. Standing policies

Preserve existing trading thresholds, valuation methodology, personal acquisition rules and privacy controls.

All bidding, buying and selling remain manual.

Do not activate automated opportunity notifications.

Preserve personal auction reminders.

No additional recurring costs, infrastructure or destructive migrations without approval.

Verify compliance with Torn's current scripting rules before enabling functionality.

## 16. Delivery

Group related improvements into sensible releases through v0.10.0.

Implement, test, commit, deploy and verify backend changes automatically through authorised mechanisms.

Update the development pack and docs/NEXT_ACTION.md.

Do not request routine release approvals.

At completion provide:

- Installable userscript.
- Installation and authentication instructions.
- Supported Torn pages.
- Overlay functionality.
- Auction watch functionality.
- API performance.
- Automated test results.
- Production verification.
- Known limitations.
- Physical device testing requirements.

Continue independent work when individual marketplace integrations are blocked.

The objective is to make Market Intelligence available at the point of purchasing or bidding decisions inside Torn itself.
