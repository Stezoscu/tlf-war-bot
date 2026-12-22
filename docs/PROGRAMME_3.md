# Torn Market Intelligence — Autonomous Development Programme 3

## 1. Extended development authority

The product owner accepts Autonomous Development Programme 2 as complete.

Autonomous development authority is extended through v0.7.0 inclusive.

Update the repository development authority, AGENTS.md, roadmap and development pack accordingly.

Do not request routine release approvals.

Continue implementing, testing, committing, deploying and verifying approved functionality until the programme is complete or a genuine owner decision is required.

Release subdivisions are permitted without additional approval.

Continue independent work when another workstream is blocked.

Respect execution environment approval controls.

## 2. v0.6.2 — Secure dashboard activation

The product owner approves configuring secure Railway HTTPS routing for the existing Market Intelligence dashboard, provided this does not introduce additional recurring costs or infrastructure.

Use the existing Railway application.

Configure the appropriate public HTTPS endpoint while ensuring all private functionality remains authenticated.

Verify:

- HTTPS routing.
- Authentication.
- Session security.
- Logout.
- Session expiry.
- Cross-account isolation.
- Server-side ownership checks.
- Unauthenticated request rejection.
- Protection against cross-site request forgery.
- Secure cookie configuration.
- Appropriate proxy handling.
- Bounded request processing.
- Protection of credentials and private data.
- Continued Discord bot and collector operation.

Do not expose private information through unauthenticated endpoints, exports, error messages or application logs.

Do not assume the owner's Discord identity.

If identity confirmation or owner-controlled authentication configuration is required, provide concise setup instructions.

Keep the dashboard inaccessible until authentication and external security checks pass.

Provide the owner with the verified dashboard URL and instructions for obtaining secure access through Discord.

## 3. v0.6.3 — Dashboard practical usability

Review all 22 existing dashboard views.

Prioritise practical daily use rather than unnecessary visual complexity.

Test representative workflows across desktop and mobile layouts:

- Equipment valuation.
- Historical auction research.
- Current marketplace search.
- Opportunity review.
- Auction shortlist.
- Personal auction watch registration.
- Maximum bid updates.
- Portfolio review.
- Purchase recording.
- Sale recording.
- Trading performance.
- Capital management.
- Personal equipment acquisition planning.

Verify dashboard and Discord operations remain consistent.

Provide clear navigation, useful empty states, actionable error messages and appropriate loading indicators.

Make source links easy to access.

Clearly display observation age, valuation confidence and liquidity.

Preserve privacy and existing financial correction history.

## 4. v0.6.4 — Personal configuration and onboarding

Create a straightforward private onboarding workflow.

Allow the owner to configure:

- Torn player identity where appropriate.
- Current owned equipment.
- Currently equipped equipment.
- Personal acquisition targets.
- Preferred bonuses and minimum values.
- Equipment attribute requirements.
- Target and maximum purchase prices.
- Available recorded trading capital.
- Personal acquisition budgets.
- Donator Pack conversion assumptions.
- Auction reminder preferences.
- Future opportunity notification preferences.

Offer the existing Dexterity-focused preset.

Retain Vanguard as the initial long-term armour preference, with Delta and Marauder as intermediate options.

Allow independent helmet preferences.

Do not automatically claim ownership of equipment based on the preset.

Where existing authorised Torn API access can safely assist with equipment reconciliation, offer it.

Otherwise support manual configuration.

Do not request broader API permissions without approval.

Do not assume personal financial balances.

Make it clear which preferences remain incomplete and how they affect opportunity detection.

## 5. v0.6.5 — Market coverage and operational optimisation

Continue improving market collection using existing infrastructure and the approved 30-request rolling-minute process budget.

Current production coverage includes 19 equipment types and approximately 916 observations.

Use historical trading evidence and measured operational capacity to guide further expansion.

Prioritise:

- Additional useful Assault, Dune and Riot armour.
- Relevant Delta and Marauder pieces.
- Complete Vanguard coverage.
- Historically promising Warlord, Wither and Plunder equipment.
- Equipment matching configured personal acquisition preferences.

Expand gradually.

Investigate the existing 1,500-observation safety limit and introduce bounded scalable processing where necessary.

Do not simply remove processing limits.

Continue improving publication scheduling and filtered pagination.

Preserve incomplete-scan protection for ArmaLite and any other unreliable feeds.

Measure API consumption during normal operation, restarts and active personal auction monitoring.

Preserve legacy collector functionality.

Do not weaken confidence, liquidity, freshness or profitability requirements.

## 6. v0.7.0 — Integrated daily trading workspace

Create a consolidated private daily workspace accessible through the dashboard and an appropriate Discord summary command.

The objective is to provide the owner with a single place to decide what requires attention today.

Include:

### Auctions requiring attention

- Personally watched auctions.
- Auctions with user-reported bids.
- Auctions ending soon.
- Maximum personal bids.
- Known commitments.
- Potential exposure.
- Cached bid warnings.
- Relevant auction links.

### Potential acquisitions

- Immediately purchasable opportunities.
- Early auction shortlist.
- Near-completion auction opportunities.
- Personal equipment upgrades.
- Resale candidates.
- Manual-review candidates.

Distinguish actual asking prices from current auction bids.

Do not describe early auction bids as achievable purchase prices.

### Portfolio

- Open resale positions.
- Acquisition costs.
- Current estimated values.
- Conservative net resale estimates.
- Holding periods.
- Capital commitments.
- Available recorded trading capital.
- Positions requiring manual review.

### Trading performance

- Confirmed realised profits and losses.
- Selling costs.
- Realised returns.
- Capital turnover.
- Performance against original opportunity assessments.

Do not mix hypothetical opportunity profits with realised trading results.

### Personal acquisition progress

- Current equipment.
- Target equipment.
- Vanguard progress by slot.
- Intermediate upgrade options.
- Estimated remaining acquisition cost.
- Notionally allocated realised trading profits.
- Torn dollar and Donator Pack funding requirements.

### System and market status

- Market coverage.
- Observation freshness.
- Collection limitations.
- API consumption.
- Silent monitoring results.
- Pending auction outcomes.

Use existing services and records.

Avoid duplicating business logic or creating competing sources of truth.

Provide concise prioritised information rather than simply combining every existing report.

## 7. Financial reconciliation

Continue parallel reconciliation of legacy financial records and PostgreSQL records.

Preserve existing balances, permissions, insurance rules and original JSON files.

Do not switch authoritative financial storage unless reconciliation and transaction consistency are demonstrated.

Do not fabricate historical transactions.

Escalate discrepancies that could change actual balances.

Continue independent development if financial migration remains incomplete.

## 8. Bazaar integration

v0.4.6 remains conditionally authorised.

Provide the owner with the exact prepared TornW3B permission request from docs/TORNW3B.md.

Do not contact external parties without approval.

Do not activate third-party collection until intended usage is clearly permitted.

If permission is established, implement the previously approved integration and continue the programme.

Do not let unresolved third-party permissions block independent development.

## 9. Opportunity validation

Continue silent opportunity monitoring and forward validation.

Retain the 29 December 2026 evidence review.

Report:

- Immediate purchase opportunities.
- Early auction candidates.
- Near-completion opportunities.
- Confirmed auction closing prices.
- Auctions closing below contemporaneous ceilings.
- Illustrative acquisition premiums.
- Forward valuation accuracy.
- Personal acquisition opportunities.
- Collection coverage.
- Observation freshness.
- Unknown outcomes.

Do not tune the valuation model based on the current small forward sample.

Keep automated opportunity notifications disabled until explicitly authorised.

Personal auction reminders remain operational and independent.

## 10. Standing policies

Preserve:

- T$1bn resale working capital.
- T$200m initial single-item exposure ceiling.
- T$10m minimum net profit.
- 15% minimum net return.
- 25% exceptional return threshold.
- 85% conservative gross resale assumption.
- High confidence.
- Active liquidity.
- Existing rarity and bonus eligibility restrictions.
- Independent personal acquisition limits.

All bids, purchases and sales remain manual.

Do not introduce additional recurring costs, infrastructure, destructive migrations or backups without explicit approval.

## 11. Delivery and escalation

For each approved release:

- Implement.
- Run the complete regression suite.
- Add focused tests.
- Correct material defects.
- Update documentation.
- Commit and deploy through authorised mechanisms.
- Verify production.
- Update docs/NEXT_ACTION.md.
- Continue to the next milestone.

Do not stop for routine sign-offs.

Escalate only:

- Genuine security or authentication blockers.
- Additional costs.
- Infrastructure requirements.
- Destructive operations.
- Unreconciled financial discrepancies.
- Broader credential permissions.
- Third-party usage permissions.
- Material trading policy changes.
- Material valuation methodology changes.
- Live opportunity notification activation.
- Environment approvals that cannot be resolved within delegated authority.

## 12. Programme completion

Continue through v0.7.0 inclusive.

At completion, report:

- Release and deployment summary.
- Automated test results.
- Dashboard URL and access instructions.
- Authentication verification.
- Personal onboarding functionality.
- Integrated daily workspace.
- Market coverage and API consumption.
- Financial reconciliation.
- Opportunity monitoring.
- Outstanding limitations.
- Genuine owner decisions.
- Recommended subsequent roadmap.

Do not autonomously extend beyond v0.7.0.

Start now by recording the extended authority and progressing secure dashboard activation.

Maximise useful development progress between owner interactions.
