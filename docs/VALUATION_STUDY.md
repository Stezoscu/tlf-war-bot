# Historical valuation study · 21 December 2026

**Choose sales-v1.1 with a 30-day half-life.** The change trades some coverage for lower error on comparable cases. The earlier 120-day setting and recent median remain available for evaluation. See [matching rules](VALUATION.md). This exploratory model has limited evidence for rare equipment.

## Sampling and cutoffs

The read-only [study utility](../utils/valuation_study.py) sampled sold ranked weapons and armour by deterministic ordering on MD5 of the fixed prefix `sales-v1:` and auction ID, then ID. Windows are UTC with the end excluded. Development used 800 sales from 1 December 2024 to 1 December 2025. Holdout used 1,000 from 1 December 2025 to 21 December 2026. The separate targeted check used 172 additional unique sales outside the main sample. No target was selected by its comparability. Filters use exact auction facts and normalised bonuses. Results describe these periods, not all market listings.

The study ran inside Railway using one read-only connection, short per-target transactions, statement timeouts, pauses and database activity checks. Only aggregate statistics were returned. The collector kept progressing with no observed lock waits or pending analytical queue. No raw database copy was made.

Replay uses the target equipment description and only **earlier completion seconds**, excluding the target ID and same-second sales. Rolling evaluation can use earlier holdout sales once completed. No fitted premiums, UID price anchor, future transactions, mutable live listings or holdout tuning. This retrospective design cannot reconstruct ingestion delays or prove the service had those records at the time. Use the separate receipt-aware replay for that narrower question.

## Method selection

Across the 560 development targets valued by all three comparable methods, median absolute error was 8.40% for 30 days, 8.87% for the simple recent median and 10.39% for 120 days. P90 was 28.62%, 31.88% and 31.03% respectively. The 30-day choice was fixed before evaluating the holdout. The simple method takes up to ten latest broad-tier sales with at least five matches. The UID-only method takes the most recent prior sale of the same UID and item ID, independent of the comparable tiers.

All metrics except counts are percentages. Errors use valued targets only. MdAPE and MAPE are median and mean absolute percentage errors. Bias is median signed percentage error relative to the actual sale. P90 is the inclusive 90th percentile absolute error. Within counts include the boundary. Over and under are strictly beyond each threshold. Dashes denote no interval or fewer than five valued examples. Treat small groups as illustrative.

| Group | Eligible | Valued | Coverage | MdAPE | MAPE | Bias | P90 | Within 10/20/30 | Over 15/25 | Under 15/25 | In range |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|
| Development 30d | 800 | 560 | 70 | 8.4 | 12.64 | 0.62 | 28.62 | 55/81.43/90.54 | 16.25/7.68 | 12.14/5.71 | 66.43 |
| Development median | 800 | 631 | 78.88 | 9.46 | 13.93 | 2.63 | 33.07 | 52.46/77.02/86.85 | 20.92/10.3 | 12.52/6.66 | — |
| Development 120d | 800 | 629 | 78.62 | 10.47 | 14.26 | 4.17 | 32.34 | 48.33/76.95/87.76 | 23.05/10.81 | 11.13/4.61 | 66.3 |
| Holdout 30d | 1000 | 712 | 71.2 | 6.68 | 10.32 | 1.14 | 24.97 | 66.99/86.66/92.7 | 11.24/5.62 | 8.99/4.35 | 62.92 |
| Holdout median | 1000 | 777 | 77.7 | 7.05 | 11.03 | 0.62 | 27.25 | 63.84/83.01/92.02 | 11.58/5.66 | 12.74/5.92 | — |
| Holdout 120d | 1000 | 776 | 77.6 | 7.27 | 11.03 | 1.11 | 26.52 | 63.53/85.05/92.27 | 12.5/6.31 | 11.21/5.03 | 69.2 |
| Holdout prior UID | 1000 | 284 | 28.4 | 10.45 | 23.74 | 2.94 | 49.21 | 47.54/70.42/78.52 | 28.17/17.96 | 10.21/4.58 | — |
| Paired median | 712 | 712 | 100 | 7.02 | 11.17 | 0.75 | 27.39 | 63.06/82.58/91.85 | 12.36/5.9 | 12.5/5.9 | — |
| Paired 120d | 712 | 712 | 100 | 7.34 | 11.1 | 1.27 | 26.36 | 63.34/85.11/92.42 | 13.06/6.6 | 10.53/4.63 | 69.52 |
| Paired peers excluding UID | 206 | 206 | 100 | 7.02 | 11.08 | 1.96 | 26.4 | 64.56/84.95/92.72 | 13.59/5.83 | 11.65/5.34 | 64.56 |
| Paired prior UID | 206 | 206 | 100 | 11.38 | 26.4 | 6.14 | 52.83 | 44.17/69.42/76.21 | 30.1/20.39 | 10.19/4.85 | — |

Paired comparables use the same 712 holdout targets. The last two rows use a separate 206 with prior UID evidence and a supported estimate after removing sales of the target UID from the candidate pool. Retain prior UID sales for context. Do not infer that repeating a prior sale price is a reliable valuation.

The empirical 10th–90th percentile band contained 62.92% of valued holdout transactions. Actual sales were below the lower endpoint in 22.19% and above the upper in 14.89%. Median signed error of the lower endpoint was −7.56%. It is unsuitable as a guaranteed floor, a quick-sale estimate or a calibrated prediction interval.

## Holdout breakdown

Weapon slots are reporting labels from the [Torn weapon tables](https://wiki.torn.com/wiki/Weapon) and melee subtypes. Unknown names stay unmapped. Bonus frequency is descriptive within the sample, with common meaning at least one title appearing 15 or more times. The sales bands use the selected or last attempted tier count. Price bands use actual sale prices only for reporting.

| Group | Eligible | Valued | Coverage | MdAPE | MAPE | Bias | P90 | Within 10/20/30 | Over 15/25 | Under 15/25 | In range |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|
| bonuses/1 | 969 | 712 | 73.48 | 6.68 | 10.32 | 1.14 | 24.97 | 66.99/86.66/92.7 | 11.24/5.62 | 8.99/4.35 | 62.92 |
| bonuses/2 | 31 | 0 | 0 | — | — | — | — | — | — | — | — |
| frequency/common | 746 | 561 | 75.2 | 6.7 | 10.45 | 1.12 | 26.28 | 66.84/86.27/92.16 | 11.59/5.88 | 8.91/4.81 | 65.42 |
| frequency/other | 254 | 151 | 59.45 | 6.67 | 9.85 | 1.24 | 22.86 | 67.55/88.08/94.7 | 9.93/4.64 | 9.27/2.65 | 53.64 |
| price/100m-1bn | 368 | 252 | 68.48 | 7.36 | 11.62 | -0.84 | 28.5 | 61.51/85.32/90.48 | 9.13/5.16 | 14.68/6.75 | 70.63 |
| price/1bn+ | 45 | 25 | 55.56 | 4.79 | 7.3 | 0 | 18.26 | 72/92/100 | 8/4 | 8/0 | 76 |
| price/under100m | 587 | 435 | 74.11 | 6.55 | 9.74 | 1.91 | 23.93 | 69.89/87.13/93.56 | 12.64/5.98 | 5.75/3.22 | 57.7 |
| prior/no | 716 | 501 | 69.97 | 6.65 | 9.93 | 0.65 | 23.97 | 68.46/87.62/93.01 | 10.38/5.19 | 7.78/3.99 | 62.48 |
| prior/yes | 284 | 211 | 74.3 | 6.9 | 11.25 | 2.38 | 27.91 | 63.51/84.36/91.94 | 13.27/6.64 | 11.85/5.21 | 63.98 |
| rarity/orange | 166 | 52 | 31.33 | 8.38 | 15.03 | 3.2 | 37.92 | 51.92/73.08/82.69 | 26.92/15.38 | 11.54/3.85 | 71.15 |
| rarity/red | 22 | 1 | 4.55 | — | — | — | — | — | — | — | — |
| rarity/yellow | 812 | 659 | 81.16 | 6.67 | 9.96 | 1.02 | 24.03 | 68.13/87.71/93.47 | 10.02/4.86 | 8.8/4.4 | 62.22 |
| sales/0-4 | 223 | 0 | 0 | — | — | — | — | — | — | — | — |
| sales/10-29 | 308 | 302 | 98.05 | 6.6 | 9.61 | 1.02 | 23.93 | 67.88/87.09/94.37 | 10.26/4.3 | 9.6/4.97 | 62.91 |
| sales/30+ | 156 | 156 | 100 | 5.45 | 7.68 | 0 | 15.52 | 80.77/94.87/96.15 | 6.41/3.21 | 3.85/0.64 | 75.64 |
| sales/5-9 | 313 | 254 | 81.15 | 8.46 | 12.8 | 2.19 | 32.41 | 57.48/81.1/88.58 | 15.35/8.66 | 11.42/5.91 | 55.12 |
| slot/armour | 202 | 201 | 99.5 | 5.88 | 8.6 | 0 | 18.81 | 74.13/92.54/95.02 | 6.47/2.99 | 7.46/2.49 | 76.12 |
| slot/melee | 240 | 135 | 56.25 | 8.71 | 11.89 | 1.91 | 26.32 | 57.78/83.7/91.11 | 18.52/7.41 | 8.15/4.44 | 59.26 |
| slot/primary | 305 | 219 | 71.8 | 5.94 | 9.62 | 0.28 | 24.68 | 69.41/86.3/94.06 | 8.22/4.57 | 11.42/5.48 | 60.73 |
| slot/secondary | 244 | 151 | 61.89 | 7.7 | 12.38 | 3.39 | 33.09 | 61.59/81.46/88.74 | 15.89/9.27 | 8.61/5.3 | 52.32 |
| slot/unmapped | 9 | 6 | 66.67 | 5.85 | 6.14 | 5.85 | 10.98 | 83.33/100/100 | 0/0 | 0/0 | 50 |
| tier/1 | 302 | 302 | 100 | 6.25 | 8.26 | 0.71 | 17.94 | 71.85/93.05/97.02 | 6.62/2.65 | 6.29/1.66 | 69.54 |
| tier/2 | 235 | 235 | 100 | 6.78 | 11.03 | 1.66 | 27.6 | 65.53/84.68/91.91 | 11.91/5.96 | 10.64/5.96 | 55.74 |
| tier/3 | 463 | 175 | 37.8 | 8 | 12.93 | 1.42 | 35.16 | 60.57/78.29/86.29 | 18.29/10.29 | 11.43/6.86 | 61.14 |

## Separate acquisition examples

The supplemental sample uses up to 20 hash-selected targets for each requested interest plus red and multiple-bonus equipment during the holdout window, excluding holdout IDs and deduplicating. Rows below overlap. Type 98 reports its own 20-item draw. The supplement favours these interests and never enters the main results. On its 124 jointly valued targets the simple median beat the selected estimator on median absolute error (4.71% vs 5.63%). No subgroup tuning was applied.

| Group | Eligible | Valued | Coverage | MdAPE | MAPE | Bias | P90 | Within 10/20/30 | Over 15/25 | Under 15/25 | In range |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|
| focus/warlord | 38 | 35 | 92.11 | 5.95 | 8.29 | 0.26 | 18.5 | 74.29/88.57/97.14 | 5.71/5.71 | 8.57/2.86 | 74.29 |
| bonuses/2 | 23 | 0 | 0 | — | — | — | — | — | — | — | — |
| focus/delta | 20 | 20 | 100 | 7.18 | 9.19 | 5.75 | 15.93 | 75/90/100 | 10/5 | 5/0 | 70 |
| focus/marauder | 20 | 20 | 100 | 4.48 | 9.03 | -0.86 | 19.16 | 75/90/95 | 15/5 | 5/5 | 75 |
| focus/benelli | 21 | 17 | 80.95 | 5.71 | 7.38 | 0 | 14.23 | 70.59/94.12/100 | 0/0 | 11.76/5.88 | 52.94 |
| focus/vanguard | 20 | 20 | 100 | 4.33 | 4.81 | 0.9 | 9.16 | 90/100/100 | 0/0 | 0/0 | 95 |
| rarity/red | 20 | 2 | 10 | — | — | — | — | — | — | — | — |
| focus/stricken | 20 | 14 | 70 | 4.82 | 9.7 | 2.13 | 24.75 | 57.14/78.57/100 | 7.14/7.14 | 14.29/7.14 | 42.86 |
| focus/type 98 | 20 | 15 | 75 | 3.19 | 6.3 | 1.73 | 13.57 | 80/93.33/93.33 | 6.67/6.67 | 0/0 | 93.33 |

For 0.3.1 measure tier and rarity errors over new time windows, test interval calibration, and evaluate liquidity using confirmed sale frequency. Keep sparse categories separate and avoid inferring sale duration from disappearance.
