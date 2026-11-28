# BTC state

- BTC 81,268 on 2026-10-28, -35% from the high of 124,753.
- Trend up (200d MA 73,067); 30d vol 25%, at the 3% percentile of 2 years; risk score 20/100.
- Day 921 after the 2024-04-20 halving; price is 1.25x the halving price. Prior cycles at the same day: 2016 5.61x, 2020 1.94x.
- Holders: moderate profit (MVRV 1.49, realized price 54,081). Exchanges: coins leaving exchanges over 30 days (accumulation). Miners: revenue near its yearly norm. Network: activity below its yearly average.
- Backtest verdicts: S1 FAIL, S2 FAIL, S3 FAIL. No strategy passed the pre-registered bar.
- Participant signals informative at the pre-registered bar: none.

## Price and risk

| 7d | 30d | 90d | 365d |
|---|---|---|---|
| -3.3% | -2.7% | +25.6% | -28.1% |

| measure | value |
|---|---|
| Risk score (0-100) | 20 |
| Trend vs 200d MA | up (MA 73,067) |
| 30d realized vol | 25% |
| EWMA vol | 28% |
| Vol percentile, 2y | 3% |
| 1-day VaR 95%, last 365d | 3.5% |
| 1-day CVaR 95%, last 365d | 5.2% |
| 1-day Cornish-Fisher VaR 99%, last 365d | 9.5% |
| Vol-target weight at 40% | 100% |

VaR caveat: Phase 1 found no VaR method calibrated at both 95% and 99%. Treat these as rough sizes, not guarantees.

## Participants

- **miners**: puell 1.147, puell_pct 0.5525, hash_ribbon 0.04507, hash_state expanding, fee_share 0.00578, hashprice_usd_per_eh_day 3.645e+04, label revenue near its yearly norm
- **exchanges**: exchange_supply_btc 2.678e+06, exchange_share 0.1332, chg30_share_of_supply -0.000215, netflow30_btc -4.423e+04, pct 0.3408, label coins leaving exchanges over 30 days (accumulation)
- **holders**: mvrv 1.494, mvrv_pct 0.3824, realized_price 5.408e+04, price_vs_realized 0.4941, label moderate profit
- **network**: active_addr_growth -0.007917, funded_addr_growth90 0.005442, pct_N1 0.68, pct_N2 0.904, label activity below its yearly average
- **supply**: supply_btc 2.01e+07, inflation_ann 0.008635, remaining_to_cap_btc 8.955e+05

- Composite P0: 0.54. Phase 6 found it carries no information at the pre-registered bar.

- ETF buyers: no data (add data/etf_flows.csv)
- Leveraged traders: not covered (exchange APIs unreachable).

## 12-month scenario ranges (not a forecast)

Vol anchor 44%. Assumptions in btc/scenarios.py and outputs/SCENARIOS.md.

| p5_price | p50_price | p95_price | prob_dd_30 | prob_dd_50 | prob_dd_70 |
|---|---|---|---|---|---|
| 18980.47 | 49279.19 | 139350.15 | 0.97 | 0.68 | 0.24 |
| 44003.89 | 94400.93 | 216836.00 | 0.66 | 0.17 | 0.01 |
| 62444.49 | 133961.30 | 307704.93 | 0.47 | 0.06 | 0.00 |

## What the tests say

- Strategies: {'S1': 'FAIL', 'S2': 'FAIL', 'S3': 'FAIL'}
- Calibrated VaR methods: none
- Risk score informative: False
- Participant signals: {'M1 30d': 'NONE', 'M1 90d': 'NONE', 'M2 30d': 'NONE', 'M2 90d': 'NONE', 'E1 30d': 'NONE', 'E1 90d': 'NONE', 'H1 30d': 'NONE', 'H1 90d': 'NONE', 'N1 30d': 'NONE', 'N1 90d': 'WEAK', 'N2 30d': 'WEAK', 'N2 90d': 'WEAK', 'P0 30d': 'NONE', 'P0 90d': 'NONE'}

