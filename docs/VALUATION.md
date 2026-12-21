# Equipment valuation · sales-v1.1

The [historically evaluated](VALUATION_STUDY.md) sales-v1.1 model estimates ranked equipment from confirmed auctions. A current price is shown alongside the estimate and never enters its calculation.

## Evidence-v1 · 0.3.1-rc.1

These categories are heuristics. High requires at least ten matches, effective size five, two known distinct UIDs, the same item and rarity, exact complete bonus names and values, direct tier 1 or 2 stats, a sale in 30 days and weighted P90/P10 ≤1.6. These follow the private study screen with added UID, movement and completeness guards. Prior study median errors were 8.46% for 5–9 matches and 5.45% for 30+. Tier 3 had 18.29% overvaluation above 15%.

Moderate covers otherwise sound estimates with fewer than ten matches, wider spread up to 2× or rising prices. Low includes concentrated weights below five effective sales, near bonuses, quality fallback, too few distinct UIDs, stale or conflicting evidence, red or multiple bonuses, no recent match, spread above 2× or falling prices. No supported estimate means Insufficient. Source and index warnings restrict current assessments. No UID premium is added.

Movement compares median tight direct-stat sales in the latest and previous 30 days, requiring five per window and both windows covered by the candidate pool. A 10% change in either direction flags movement. Otherwise report steady, or unknown when unsupported. Unknown movement alone does not veto resale. Thresholds are provisional. No trend extrapolation.

Liquidity counts selected sales in 7/14/30/90 days. Active requires five in 30 days including one within 14. Occasional requires two in 30. Thin requires some evidence in 90 days with fewer than two in a covered 30 days. Otherwise unknown. Counts can be lower bounds when capped. Detailed mode gives median intervals across selected matches, prior 30-day volume where covered, separate median gaps between the last five compatible UID sales and single fresh source observations where available. Neither gaps nor disappearance establish listing duration or outcome. No market-wide depth is inferred.

High and Active permit a gross scenario of 85% of fair and net after an assumed 3% Auction House fee. Both round down to whole Torn dollars. Set optional RESALE_GROSS_PCT (integer 1–100), RESALE_FEE_BPS (integer 0–10000, default 300, use 0 for fee-free assumptions) and RESALE_YELLOW_SCREEN (0 disables eligibility, default 1). Invalid settings withhold resale. Only supported single-bonus yellow equipment may pass the future screen. Orange remains manual. This indicator says nothing about purchase price, profit or availability.

## Exploratory validation · 21 December 2026

Used the existing private 90-day study ending 17:57:17 UTC and its saved sales-v1.1 values. The final 30 days had 8,317 valuations. Reconstructed earlier tight matches for movement from up to 60 prior days, respecting same-second exclusion and the 500-row cap. Checked reconstructed 30-day counts against the export. Excluded 378 cases with unresolved distinct UID coverage. Historical results omit current scan health and unrecorded receipt delays. This window overlaps earlier evaluation and informed the rules. Validate prospectively on new sales before interpreting categories as calibrated risk.

| Evidence | Valued | Median absolute percentage error | Close below 90% of fair | Close below 85% |
|---|---:|---:|---:|---:|
| High | 2,938 | 5.89% | 16.47% | 6.16% |
| Moderate | 892 | 7.81% | 22.09% | 11.43% |
| Low | 4,109 | 8.39% | 27.65% | 13.02% |
| High and Active subset | 1,942 | 5.40% | 12.15% | 3.60% |

These are contemporaneous closing residuals. A later resale may realise less. The prior study found 22.19% below the weighted lower endpoint. The private study's first-half strict tenth percentile of close/fair was 91.6%, yet 17.9% fell below it later. Retain a configurable defensive assumption without fitting category-specific floors.

Among 223 previously screened broad candidates with full 30-day follow-up, subsequent different-UID comparable counts had medians of 5 for Active (63 cases), 2 for Occasional (90), 1.5 for Thin (46) and 1 for no recent sales (24). The other 187 were right-censored. This selected comparison cannot establish sale probability. Of 2,808 identity-matched repeat pairs only 154 cleared both future trading thresholds.

## Reserved for 0.4.0

Retain $1bn working capital, 20% exposure and $200m initial resale cap. Require $10m net and 15% return, exceptional at 25%. Investigate $50m–$200m first, especially yellow Assault, Dune and Riot armour, Warlord, Wither, Plunder and ArmaLite M-15A4. These are research priorities only. Personal upgrades remain outside resale limits.

## Selection

Use the existing eligibility flag, positive price and bids, the approved timestamp floor and a strict cutoff. The historical auction mode uses the instant before the target auction ended and excludes its ID. Current modes use the request time. The SQL query uses the sold item index, retrieves the newest 500 same-item, same-rarity sales over 365 days by default, and reads one overflow row for a truncation warning. Bonus filtering follows this bound, so popular items can lose older matches. Up to five previous confirmed UID sales are reported independently using the UID index. Each auction contributes at most once and receives no UID premium. Live data and current UID state are excluded from replay.

Require ranked rarity, item ID, valued bonuses and usable stats. Match category and subtype when both records supply them. Primary, secondary and melee map to weapon. Require identical unordered bonus titles including multiplicity. Use damage and accuracy together for weapons or armour for defensive gear. When direct target stats are incomplete, use quality alone and disclose the fallback. Do not add a quality premium.

| Tier | Bonus values | Maximum gap for each direct stat | Quality proxy gap | Relative weight |
|---|---|---:|---:|---:|
| 1 | Exact | 1 | 5 | 1 |
| 2 | Exact | 3 | 12 | 0.75 |
| 3 | Within both 1 source unit and 10% of target magnitude | 3 | 12 | 0.5 |

Apply each row's tightest eligible tier. Stop at the first cumulative tier with at least five sales and effective sample size at least three by default. Effective size is the square of the sum of weights divided by the sum of squared weights. The effective minimum is the smaller of three and the configured minimum minus one. Otherwise abstain. Tier boundaries are conservative starting parameters, not measured price effects.

Multiply the relative weight by 2 raised to the negative sale age in days divided by the half-life in days. Estimate the weighted median by selecting the first price where cumulative weight reaches half the total. The weighted 10th and 90th percentiles describe observed dispersion. They can include extreme observations, especially in small groups. Report a warning above a twofold spread and below ten sales. Also report unweighted inclusive quartiles, 30-day count and date coverage. No fitted trend or premium adjustments are justified yet.

## Configuration and reporting

`VALUATION_DAYS` defaults to 365 (30–1095), `VALUATION_HALF_LIFE` to 30 (1–730), and `VALUATION_MINIMUM` to 5 (3–100). All are integers. Other model parameters live in the versioned Policy object. Save the full policy, evaluation mode and cutoff with any later evaluation. No valuations or currency conversions are persisted by the bot.

`VALUATION_DP_DOLLARS` defaults to 23500000. `VALUATION_GBP_PER_25` defaults to 77.17. The conversion result retains both rates, computation time, Torn dollars, decimal packs, integer ceiling and indicative GBP costs for both quantities. It computes costs before display rounding. Discord shows six pack decimals and two GBP decimals. GBP is only a replacement-cost equivalent.

## Replay and evidence

Run from the project root using PowerShell.

```powershell
.\.venv-market\Scripts\python.exe -B -m utils.valuation_backtest
.\.venv-market\Scripts\python.exe -B -m utils.valuation_backtest --synthetic
```

The default fixture replay uses completion time because arrival times are absent. Fixture IDs are deduplicated. Select the latest eligible ranked weapon and armour transactions without conditioning on comparability, then evaluate oldest first. Use `--limit` for 1–500 targets. The simple baseline takes the median of up to ten newest broad-tier comparables subject to the minimum count. It uses no weights. Reports include paired results, coverage, median and mean absolute percentage error, median signed percentage error (estimate minus actual divided by actual), P90 absolute error, absolute error bands through 10%, 25%, 50% and above, and empirical range coverage. Groups require five targets. Bonus groups may overlap. Avoid conclusions from sparse valued subsets.

`database_replay(conn, before)` takes a separately authorised connection and fixed Unix cutoff. It reads at most 120 targets with a 45-second overall timeout in a read-only repeatable-read transaction. Its default mode requires both completion and raw receipt before the target second. It does not reconstruct historical index processing delays. This deliberately excludes late backfill. No command automatically connects to production.

| Local data | Valued / eligible | Median absolute error | Mean absolute error | Median signed error | P90 absolute error | Range coverage |
|---|---:|---:|---:|---:|---:|---:|
| Auction fixtures, both methods | 0 / 97 | — | — | — | — | — |
| Synthetic weighted | 86 / 120 | 6.35% | 10.10% | −4.12% | 11.72% | 77.91% |
| Synthetic median | 86 / 120 | 5.89% | 10.00% | −2.25% | 12.67% | — |

The 120 fixture rows represent 100 distinct IDs, including 75 ranked weapons and 22 ranked armour pieces over less than five hours. None had adequate earlier evidence. Synthetic coverage was 71.67%, including 43/60 in each category and 0/24 sparse red targets. Absolute error band counts were 70/12/0/4 for weighted and 69/13/0/4 for the median. The synthetic median performed slightly better on median absolute error. These exercise computation only. Use the separate historical study for selection evidence.

A local disposable PostgreSQL 18.7 scenario with 600 same-item facts and two bonuses each took about 100–104 ms for one candidate read and all five source resolutions combined. This is a small local smoke measurement, not a production latency guarantee.
