# Programme 5 · Market Intelligence

The owner extended routine development and release authority through 0.9.5 inclusive on 24 December 2026. One release combines the dependent dashboard, search, watch, planning, research, monitoring and verification changes. The accepted 0.8.3 baseline includes the subsequent 0.8.4 browser fix. No changes in Torn Coach.

## Daily use

Open /dashboard privately. Today separates available asks, closing auctions and early watches from research. Check the personal bid panel and expand the daily brief for recorded funds and collector health. An uncapped personal match alone cannot qualify. Net returns are conditional estimates. Only confirmed transactions enter realised performance. Manual review also includes unsupported and stale observations.

In Find equipment try Stricken in Bonus with Category weapon. Leave other fields blank. Add a minimum percentage, second bonus, price, category, seller or attributes as needed. A blank category permits armour. Armour slot matching uses model and subtype terms. Set uses the name prefix. Seller is available only for matching transient auction publications. Compare up to four results with declared owned equipment. Use the source selector to separate bids and asks. Links open the official marketplace, where you must recheck the UID, auction, price, end, availability and funds. No unverified deep links or automated trades.

Use /findequipment bonus:Stricken with optional refinements such as `category=primary damage=50 sort=ending` in filters. Results are ephemeral, five per page. The dashboard displays nine per page. An estimate may lack a range until a new evaluation. The existing valuation methodology, liquidity, confidence and automated restrictions remain in force. Research supports double bonuses without changing resale eligibility. The existing defaults remain T$1bn capital, T$200m item exposure, T$10m profit, 15% net return, 25% exceptional and 85% conservative gross.

## Coverage

Find and Discord use monitored official observations. Include targeted lookups adds a temporary partial sample. Recent sales matching the bonus, model and attributes rank up to two models, preferring those outside permanent monitoring, for one Item Market page and one active auction page each. Without a model filter, spare capacity can sample up to three general auction pages. These additional rows stay in research until supported by the normal monitored process. Recent occurrence is evidence, never a guarantee of eligibility. Results expire and do not change shared monitoring, establish absence or publish scans. Partial coverage includes empty, delayed, unavailable and throttled responses. Review Feed health for individual scan completeness. TornW3B remains unavailable pending explicit permission. No premium, new storage service or background third-party activity.

Weapon prices groups historical sales separately from current asks and bids. The selected 1–365 day window is bounded to the latest 25,000 sales and 3,000 candidate rows. Counts and sample rates can understate activity. Up to 20 models show bonus ranges, quartiles, median DP equivalents and recent sales. Band analysis compares single-bonus sales within model, rarity and five-point damage, accuracy and quality bands. Require two five-percentage-point bands with at least five sales each. No causal premium, effectiveness score or automatic bid cap follows from this.

## Personal watches and bids

Open Watch this auction on a result, review the verified identity and end, choose purpose and reminder options, then confirm any maximum and reported commitment. Blank amounts clear values on update. Removal is explicit. Existing Discord reminder scheduling and private ownership checks apply. The 15-minute option defaults on unless changed by personal settings. No opportunity notifications are sent.

To import a visible bid, use Find & watch with seller, UID or equipment. Alternatively select a visible label such as Auction ID 123456 and press Copy auction ID in [the optional script](../tools/copy_auction_id.user.js), then paste into Auction and search. Confirm a verified active result only. Report a previous bid or leading when checked, tick I have bid and enter the current commitment if known. Update when outbid. These are dated reports, never verified leadership. Without a verified bidder-to-owner mapping there is no safe complete automatic import. Even a verified top bidder would omit previous bids.

The script reads a manual selection in a focused, visible Auction House page and copies one ID locally. No page requests, hidden scraping, keys, bidding or background sync. Desktop and PDA clipboard availability varies. Use the manual fallback where the page or browser lacks support. See [Torn rules](https://www.torn.com/rules.php), [API](https://www.torn.com/api.html) and [PDA userscripts](https://github.com/Manuito83/torn-pda/blob/master/userscripts/README.md).

## Strategy transfer

Give the [schema](strategy.schema.json) and [example](strategy.example.json) to the research conversation. Ask for version 1 JSON with only agreed requirements, explicit owned records and confirmed amounts. The example contains no holdings or invented ceilings. Export current strategy first. Paste JSON in Strategy. Use Merge to add entries and replace matching IDs in full, or Replace to replace the entire strategy including budget. Read the resulting plan and confirm. Existing Setup armour rules, independent helmets, ownership, reminder preferences and ledger stay separate. Setup export is a separate reference document.

Use unique lowercase IDs across both arrays, up to 40 entries each, unique UIDs and whole positive T$ amounts. Each submission is limited to 4,000 characters and 8 KiB form-encoded. Split large documents into smaller Merge batches, each including both arrays. Total plan size is limited to 24,000 JSON characters. Review differences against your export. Invalid fields, duplicate JSON keys, inverted limits and stale previews fail closed.

Categories are weapon, primary, secondary, melee and armour. Omit model for broad requirements. Owned entries require model. For owned data, minimum and second_min describe the recorded percentages. Targets require additional or replacement. Specify any role as plain text, for example general combat, ranked war respect, rewards, energy, debuffs, combat stats, penetration, finishing, missions, seasonal or resale inventory. Role and mode are planning labels. No holdings are sold or replaced. Preferred bonus and target price are context. Required bonuses and minimum attributes filter candidates. Higher priority sorts matched roles first. Personal caps use the lowest applicable strategy budget, Setup budget and target maximum. A target price alone is never a cap. No role implies a verified game effect.

## Saved searches

Run a search before saving it. Name the applied filters and optionally link a target and purpose. Ten searches per owner. Signal choices are inactive drafts. Run search reads the latest monitored population. Mark seen stores up to 100 fresh matching identities, prices, item IDs, UIDs and closing flags. Narrow larger searches before marking. Changes are calculated when viewing Saved, including 5% moves, entry into the final 15 minutes and same-UID observations under another identity. A missing match can reflect filters, partial coverage, stale data or disappearance. Changes also shows local observation history. Neither a price change nor disappearance establishes a completed sale.

Preview as target requires a category. Item text becomes an exact model and maximum observed price becomes a proposed personal cap only on confirmation. Marketplace, seller, timing, valuation and sorting filters do not become acquisition rules. No saved search reserves cash.

## Operational boundaries

Keep the 30-call rolling minute and the shared interactive allowance of five calls per minute with a stop at 23 recent calls. Targeted responses share a 90-second cache. Other applications are outside this process counter. Keep the 1,500-observation guard, 64-row evaluation batches and complete-scan safeguards. See [release evidence](releases/v0.9.5.md). The 29 December review remains independent.
