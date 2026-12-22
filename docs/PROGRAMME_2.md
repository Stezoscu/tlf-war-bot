# Torn Market Intelligence — Autonomous Development Programme 2

## 1. Explicit product owner authorisation

The product owner authorises autonomous development through v0.6.1 inclusive.

This explicitly extends and supersedes the previous release-specific development authority ending at v0.4.5.

Update the repository development authority, AGENTS.md, product requirements, roadmap and autonomous development documents to reflect this extended programme.

The owner has specifically requested maximum useful development progress between interactions.

Do not stop for routine release approvals.

You are authorised to implement, test, commit, push, deploy and verify all approved milestones below.

Respect execution environment approval controls. Do not attempt to bypass them. Where an environment approval is genuinely required, request it with the relevant context.

Continue independent approved work when another workstream is blocked.

## 2. Approved roadmap

- v0.4.x: Continuous operational improvements.
- v0.4.6: Conditional bazaar integration.
- v0.5.0: Financial integrity and legacy migration.
- v0.5.1: Portfolio and capital management.
- v0.5.2: Trading performance and equipment acquisition planning.
- v0.6.0: Private Market Intelligence dashboard.
- v0.6.1: Dashboard usability and Discord integration.

Release numbers may be subdivided where technically useful.

Subdivision does not require further owner approval.

Do not stop between approved releases unless a genuine blocker requires intervention.

## 3. Existing operating principles

Preserve all existing functionality, historical evidence, production credentials, persistent volumes and collection checkpoints.

Retain the existing Railway application and PostgreSQL architecture.

Use the existing disposable PostgreSQL testing environment.

Do not introduce unnecessary infrastructure, backups or recurring costs.

All database migrations must be additive and non-destructive.

All equipment purchases, bids and sales remain manual.

Preserve the approved valuation methodology and trading policy.

The existing 30-request rolling-minute process API budget remains unchanged.

Private financial and equipment information must remain private.

## 4. Continuous operational improvements

Continue proportionate improvements throughout the programme.

Include:

- Market publication freshness.
- API request efficiency.
- Collection scheduling.
- Filtered pagination.
- Evaluation throughput.
- Collector reliability.
- Personal auction reminder reliability.
- Discord command usability.
- Forward valuation validation.
- Auction closing-price validation.
- Opportunity outcome analysis.

Production currently runs v0.4.5-rc.3, with 274 passing tests and schema 9.

Measured API consumption has reduced to approximately 9.08 requests per minute.

Use this improved capacity responsibly.

Gradually expand market coverage where historical evidence, collection capacity and operational measurements justify it.

Prioritise useful personal equipment upgrades and historically promising resale categories.

Do not expand indiscriminately.

Preserve incomplete-scan protection, particularly for unresolved ArmaLite pagination.

Do not weaken freshness requirements to increase opportunity counts.

## 5. v0.4.6 — Bazaar integration

Retain the existing conditional authorisation and requirements.

TornW3B integration remains blocked until the intended API usage is clearly permitted.

Provide the owner with the existing permission request.

Do not contact external parties without approval.

Do not share Torn credentials, purchase Premium or activate an unapproved collector.

If the required permissions are established, implement and deploy the approved bazaar integration.

If permissions remain unresolved, skip this milestone and continue with independent development.

Bazaar integration must not block the remainder of the programme.

## 6. v0.5.0 — Financial integrity and legacy migration

### Objective

Improve financial data integrity and reporting while preserving existing legacy services.

### Requirements

Inspect existing Bank of Seb, insurance and other relevant financial records.

Establish the actual legacy data structures and financial semantics before implementing changes.

Preserve:

- Existing balances.
- Historical transactions.
- Negative balances where currently supported.
- Existing administrative permissions.
- Private statements.
- Existing insurance payment rules.
- Existing command behaviour.

Implement appropriate PostgreSQL-backed financial records where beneficial.

Support:

- Stable transaction identifiers.
- Opening-balance reconciliation.
- Transaction timestamps.
- Transaction categories.
- Explicit adjustments.
- Correction history.
- Idempotent transaction processing.
- Consistent balance calculations.
- Historical financial reporting.

Do not invent historical transactions to explain opening balances.

Distinguish imported opening balances from verified historical transaction records.

Make migrations repeatable without duplicating transactions or balances.

Preserve original legacy files.

Where historical data is incomplete, report the limitation rather than manufacturing reconciliation.

Use parallel read-only comparisons before switching authoritative financial reads.

Ensure a safe application-level fallback remains available during migration.

Do not automatically transfer funds between users, trading accounts or legacy financial services.

Do not perform destructive migration or remove original financial records.

### Acceptance criteria

- Existing balances reconcile exactly where source data permits.
- Repeated migration does not duplicate transactions.
- Existing financial commands retain their behaviour.
- Existing insurance and administrative rules remain intact.
- Private financial records cannot be accessed by unauthorised users.
- Transaction corrections remain traceable.
- Production verification demonstrates financial integrity.
- Complete regression suite passes.

If an individual legacy migration cannot be reconciled safely, leave that service on its existing storage and continue other approved work.

## 7. v0.5.1 — Portfolio and capital management

### Objective

Develop the existing trading ledger into a practical private equipment portfolio manager.

### Requirements

Support:

- Owned equipment.
- Equipped equipment.
- Resale inventory.
- Personal acquisition inventory.
- Acquisition cost.
- Acquisition date.
- Acquisition purpose.
- Current asking price.
- Listing history.
- Current estimated fair value.
- Conservative net resale value.
- Valuation confidence.
- Liquidity.
- Holding duration.
- Unrealised profit or loss.
- Realised profit or loss.
- Recorded capital commitments.
- Available recorded trading capital.

Reuse existing equipment profiles, personal auction watches, valuation services and trading ledger.

Avoid creating competing sources of truth.

Link equipment using verified UID identity where available.

Distinguish equipment ownership from equipment currently equipped.

Where existing authorised API access can establish ownership, offer supported reconciliation.

Otherwise support manual recording and correction.

Do not infer purchase price from current valuation.

Do not infer disposal from disappearance.

### Capital management

Preserve approved defaults:

- T$1bn resale working capital.
- T$200m initial single-item exposure ceiling.
- T$10m minimum expected net profit.
- 15% minimum expected net return.
- 25% exceptional expected return.
- 85% conservative gross resale assumption.
- High confidence.
- Active liquidity.

Calculate recorded available capital using confirmed transactions and commitments.

Avoid double-counting commitments across auction watches, inventory and ledger records.

Distinguish:

- Actual recorded expenditure.
- Confirmed commitments.
- Self-reported commitments.
- Maximum potential exposure.
- Uncommitted watched opportunities.

Do not claim recorded capital represents the owner's actual Torn cash balance.

Personal acquisition budgets remain independent of resale limits.

### Portfolio risk reporting

Provide:

- Capital concentration.
- Equipment category concentration.
- Inventory holding periods.
- Capital turnover.
- Exposure to thinly traded equipment.
- Positions with deteriorating valuations.
- Positions with insufficient valuation evidence.
- Potential capital release through conservative resale.

These are advisory assessments only.

Do not automatically list or sell equipment.

### Acceptance criteria

- Portfolio and ledger remain consistent.
- Capital commitments are not double-counted.
- Realised and unrealised results remain separate.
- Personal and resale holdings remain distinguishable.
- Missing evidence is clearly identified.
- Ownership and privacy controls are tested.
- Complete regression suite passes.

## 8. v0.5.2 — Trading performance and equipment acquisition planning

### Objective

Help the owner understand whether trading activity is successful and how it contributes towards personal equipment goals.

### Trading performance

Provide reporting for:

- Total purchases.
- Total confirmed disposals.
- Gross sale proceeds.
- Selling costs.
- Realised net profit.
- Realised return.
- Win and loss rates.
- Average and median holding periods.
- Capital turnover.
- Profit by equipment category.
- Profit by bonus category.
- Profit by acquisition marketplace.
- Profit by resale marketplace.
- Performance against original opportunity estimates.

Distinguish actual trading results from retrospective simulations and hypothetical opportunities.

Do not count an observed auction closing below a ceiling as a successful owner trade.

### Personal equipment acquisition

Support the owner's Dexterity-focused equipment strategy.

Initial priorities:

- Vanguard as the long-term armour target.
- Delta and Marauder as acceptable intermediate upgrades.
- Dune and Riot as the existing starting equipment profile.
- Independent helmet preferences.

Provide:

- Current owned and equipped armour.
- Target equipment by slot.
- Preferred bonus thresholds.
- Estimated acquisition cost.
- Conservative target purchase price.
- Maximum personal purchase price.
- Potential replacement proceeds.
- Remaining funding requirement.
- Progress towards complete Vanguard coverage.
- Mixed-set acquisition options.
- Equipment upgrade priorities.

Use verified armour coverage, protection and bonus mechanics where available.

Distinguish hit avoidance from damage mitigation.

Do not invent combat mechanics or imply that nominal armour values translate directly into overall damage reduction.

Do not implement a full combat simulator.

Support manual preferences where mechanics remain uncertain.

### Funding progress

Report Torn dollars, fractional Donator Packs, whole Donator Packs required and indicative GBP replacement costs.

Reuse existing configurable conversion services.

Allow realised trading profits to be allocated notionally towards equipment acquisition goals.

Do not automatically move funds.

Do not treat unrealised profits as available acquisition funding.

### Acceptance criteria

- Actual performance reconciles with the trading ledger.
- Hypothetical and realised results are clearly separated.
- Equipment targets are configurable.
- Existing ownership and replacement rules are respected.
- Funding calculations are accurate.
- Unsupported equipment mechanics are identified.
- Complete regression suite passes.

## 9. v0.6.0 — Private Market Intelligence dashboard

### Objective

Provide a practical private browser-based interface for the existing Market Intelligence platform.

Prefer extending the existing application and Railway deployment.

Do not create a separate paid service or additional infrastructure without approval.

Inspect the existing application architecture and choose the smallest maintainable dashboard implementation.

Reuse existing business logic and database access services.

Do not duplicate valuation or opportunity calculation logic in the dashboard.

### Authentication and privacy

The dashboard must require secure authentication.

Prefer an appropriate existing authentication mechanism or Discord-based authentication where supported.

Do not assume the product owner's Discord identity.

Do not expose private portfolio, ledger, banking or auction watch data publicly.

Enforce server-side ownership and authorisation on every relevant request.

Use secure session handling and appropriate request protection.

Do not expose Torn API keys or database credentials to browser clients.

If secure authentication requires owner action, document the required setup and continue implementing independent dashboard functionality locally.

Do not deploy an accessible unauthenticated private dashboard.

### Dashboard sections

Provide:

1. Market overview.
2. Equipment valuation.
3. Historical auction search.
4. Current marketplace observations.
5. Personal equipment acquisition opportunities.
6. Resale opportunities.
7. Early auction shortlist.
8. Near-completion auction opportunities.
9. Personal auction watches.
10. Trading portfolio.
11. Trading ledger.
12. Realised performance.
13. Capital commitments.
14. Vanguard acquisition progress.
15. Silent opportunity monitoring.
16. Collection and system health.

Use clear navigation and practical filtering.

Prioritise usability over elaborate visual design.

Support desktop and mobile browser layouts.

### Valuation interface

Allow valuation by:

- Equipment UID.
- Historical auction ID.
- Active auction ID.
- Supported observed listing identifier.
- Manual equipment attributes.

Display:

- Fair value.
- Indicative valuation range.
- Confidence.
- Liquidity.
- Comparable evidence.
- Conservative resale proceeds.
- Maximum sensible resale acquisition price.
- Relevant limitations.
- Donator Pack equivalents.

### Opportunity interface

Distinguish:

- Immediately purchasable listings.
- Early auction candidates.
- Near-completion auction opportunities.
- Personal upgrades.
- Resale opportunities.
- Combined opportunities.
- Manual-review candidates.

Include verified source links where available.

Clearly display observation age and cached-price warnings.

Do not introduce automated purchase or bidding controls.

### Performance requirements

Use bounded queries, pagination and appropriate indexes.

Avoid loading the entire historical auction database into browser memory.

Do not increase Torn API consumption merely because dashboard pages are opened.

Prefer persisted observations and existing valuation services.

### Acceptance criteria

- Secure authentication and ownership controls verified.
- Existing application and Discord bot remain operational.
- Dashboard calculations match existing service calculations.
- Historical search and portfolio queries remain bounded.
- No private data is exposed publicly.
- No secrets are sent to browser clients.
- Complete regression suite passes.

## 10. v0.6.1 — Dashboard usability and Discord integration

### Objective

Make the dashboard and Discord bot complementary interfaces to the same Market Intelligence platform.

### Requirements

Improve:

- Navigation.
- Equipment search.
- Saved filters.
- Portfolio usability.
- Opportunity explanations.
- Auction watch management.
- Ledger recording.
- Personal acquisition planning.
- Mobile browser usability.
- Collection status visibility.

Where secure links are available, allow Discord commands to link to relevant dashboard views.

Do not include credentials, private data or authentication tokens in URLs.

Allow appropriate dashboard actions to update existing personal settings and records.

Use the same validated service methods as Discord commands.

Support bounded private CSV exports.

Preserve correction histories for financial records.

Provide useful error messages and empty states.

Ensure dashboard and Discord settings remain consistent.

### Alert integration

Prepare dashboard views for:

- Alert preferences.
- Silent monitoring.
- Previous opportunity assessments.
- Auction outcomes.
- Notification history.

Do not activate live automated opportunity notifications without explicit owner approval.

Personal auction reminders remain enabled and independent.

### Acceptance criteria

- Dashboard and Discord use consistent underlying records.
- Private settings cannot be modified by other users.
- Financial changes remain traceable.
- Exports respect privacy and query limits.
- Existing personal reminders remain operational.
- Complete regression suite passes.

## 11. Parallel opportunity validation

Continue silent opportunity monitoring throughout the programme.

The 29 December 2026 review is an evidence milestone, not a development freeze.

Report:

- Immediately purchasable opportunities.
- Early auction candidates.
- Near-completion opportunities.
- Confirmed auction closing prices.
- Auctions closing below contemporaneous purchase ceilings.
- Illustrative acquisition premiums.
- Forward valuation accuracy.
- Personal equipment upgrade opportunities.
- Marketplace coverage.
- Observation freshness.
- API consumption.
- Duplicate suppression.
- Unknown outcomes.

Preserve the original valuation and trading policies.

Do not tune models based on very small forward samples.

Prepare an owner recommendation regarding live opportunity alert activation.

Do not enable live opportunity notifications without approval.

Continue independent approved development while awaiting that decision.

## 12. Escalation conditions

Request owner input only for:

- Additional recurring costs.
- Additional infrastructure.
- Destructive database operations.
- Unreconciled financial changes that could alter actual balances.
- Broader API permissions.
- Sharing credentials.
- Unresolved third-party usage permissions.
- Material changes to trading risk.
- Material valuation methodology changes.
- Activation of live opportunity notifications.
- Authentication setup requiring owner-controlled credentials or identity confirmation.
- Major architectural changes.
- Genuine environment approval requirements.

When a blocker affects only one workstream, continue other approved work.

Do not request routine technical or release approvals.

## 13. Release execution

For each release:

- Inspect actual repository and production state.
- Implement the approved requirements.
- Run existing regression tests.
- Add focused tests.
- Correct material defects.
- Review privacy and data integrity.
- Update documentation and registers.
- Commit and push through authorised mechanisms.
- Deploy.
- Verify production health.
- Update docs/NEXT_ACTION.md.
- Continue to the next approved milestone.

Do not repeatedly deploy documentation-only changes where they can be included in the next appropriate release.

Do not bypass environment approval controls.

Do not stop merely to provide a routine progress report.

## 14. Programme completion

Continue through v0.6.1 inclusive.

Maintain a durable development pack sufficient for a fresh Codex session to resume work.

At programme completion, provide:

- Release summary.
- Production verification.
- Automated test results.
- Financial migration and reconciliation results.
- Portfolio functionality.
- Trading performance reporting.
- Dashboard functionality and authentication status.
- Opportunity monitoring results.
- Outstanding limitations.
- Decisions genuinely requiring owner input.
- Recommended subsequent roadmap.

Do not autonomously extend beyond v0.6.1 without further product direction.

Start by recording this explicit extended authority in the repository development pack.

Then proceed with the approved programme.

The owner wants substantial autonomous progress, not a sequence of small releases requiring repeated interaction.
