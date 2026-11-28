# Phase 6: participant engine

On-chain data through 2026-10-28 (CoinMetrics community). Tests use 2015-09-17 to 2025-10-24; the holdout (2025-10-25 on) is descriptive only. Pre-registered design: docs/BACKTEST_SPEC.md section 10.

## Verdict

No signal clears the pre-registered bar (CI below zero and Bonferroni-adjusted Spearman p < 0.05). WEAK: N1 (90d), N2 (30d), N2 (90d).

## Current state by participant group

As of 2026-10-28 (a one-day publication lag is applied).

| group | reading | label |
|---|---|---|
| miners | Puell 1.15 (55% pct); hash expanding; fees 0.6% of revenue | revenue near its yearly norm |
| exchanges | 2,678,007 BTC on exchanges (13.3% of supply); 30d change -0.02% of supply (34% pct) | coins leaving exchanges over 30 days (accumulation) |
| holders | MVRV 1.49 (38% pct); realized price 54,081; price +49% vs realized | moderate profit |
| network | active addresses -0.8% vs 365d avg; funded addresses +0.54% over 90d | activity below its yearly average |
| supply | 20,104,482 BTC mined; inflation 0.86%/yr; 895,518 BTC left to issue | fixed schedule |
| composite P0 | 0.54 (0 = lowest risk in history, 1 = highest) | descriptive; see verdicts before using |

![participants](07_participants.png)

## Signals

| id | participant | metric | higher_means |
|---|---|---|---|
| M1 | miners | Puell multiple (miner revenue / 365d mean) | miners flush, more selling |
| M2 | miners | minus hash ribbon (-(30d/60d hash rate SMA - 1)) | miner capitulation |
| E1 | exchanges | 30d change in exchange supply, share of total supply | coins moving to exchanges |
| H1 | holders | MVRV (market cap / realized cap) | holders in large profit |
| N1 | network | minus active-address growth (30d / 365d SMA - 1) | falling activity |
| N2 | network | minus 90d growth in addresses with a balance | slowing adoption |
| P0 | composite | mean of the six expanding percentile ranks | combined participant risk |

## Information tests (non-overlapping windows, 90% bootstrap CIs, Bonferroni x14)

Q5 is the highest (riskiest by hypothesis) quintile. An informative signal has Q5 minus Q1 forward return below zero with a CI that excludes zero.

| signal | participant | horizon | windows | q1_fwd_ret | q5_fwd_ret | q5_minus_q1_ret | ci_lo | ci_hi | spearman | p_bonf | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 | miners | 30 | 123 | 0.036 | 0.128 | 0.092 | -0.026 | 0.204 | 0.070 | 1.000 | NONE |
| M1 | miners | 90 | 41 | 0.227 | 0.253 | 0.027 | -0.417 | 0.486 | 0.014 | 1.000 | NONE |
| M2 | miners | 30 | 123 | 0.100 | 0.058 | -0.042 | -0.153 | 0.069 | -0.107 | 1.000 | NONE |
| M2 | miners | 90 | 41 | 0.283 | 0.280 | -0.004 | -0.481 | 0.526 | 0.078 | 1.000 | NONE |
| E1 | exchanges | 30 | 123 | 0.103 | 0.003 | -0.100 | -0.199 | 0.001 | -0.086 | 1.000 | NONE |
| E1 | exchanges | 90 | 41 | 0.433 | 0.435 | 0.001 | -0.531 | 0.557 | -0.152 | 1.000 | NONE |
| H1 | holders | 30 | 123 | 0.076 | 0.127 | 0.051 | -0.065 | 0.172 | 0.012 | 1.000 | NONE |
| H1 | holders | 90 | 41 | 0.378 | 0.628 | 0.251 | -0.309 | 0.826 | 0.028 | 1.000 | NONE |
| N1 | network | 30 | 123 | 0.124 | 0.054 | -0.070 | -0.177 | 0.037 | -0.200 | 0.375 | NONE |
| N1 | network | 90 | 41 | 0.416 | 0.108 | -0.308 | -0.622 | -0.013 | -0.339 | 0.422 | WEAK |
| N2 | network | 30 | 123 | 0.165 | 0.020 | -0.145 | -0.243 | -0.046 | -0.237 | 0.117 | WEAK |
| N2 | network | 90 | 41 | 0.476 | 0.001 | -0.475 | -0.818 | -0.148 | -0.300 | 0.798 | WEAK |
| P0 | composite | 30 | 123 | 0.104 | 0.037 | -0.066 | -0.158 | 0.022 | -0.087 | 1.000 | NONE |
| P0 | composite | 90 | 41 | 0.385 | 0.219 | -0.167 | -0.560 | 0.260 | -0.188 | 1.000 | NONE |

Forward max drawdown, Q5 minus Q1 (negative means deeper drawdowns after high readings):

| signal | horizon | q5_minus_q1_dd | dd_ci_lo | dd_ci_hi |
|---|---|---|---|---|
| M1 | 30 | -0.077 | -0.123 | -0.032 |
| M1 | 90 | -0.062 | -0.175 | 0.045 |
| M2 | 30 | 0.036 | -0.009 | 0.083 |
| M2 | 90 | 0.075 | -0.007 | 0.157 |
| E1 | 30 | -0.097 | -0.145 | -0.050 |
| E1 | 90 | -0.079 | -0.187 | 0.029 |
| H1 | 30 | -0.055 | -0.099 | -0.012 |
| H1 | 90 | -0.155 | -0.254 | -0.063 |
| N1 | 30 | 0.018 | -0.025 | 0.062 |
| N1 | 90 | 0.041 | -0.057 | 0.144 |
| N2 | 30 | 0.016 | -0.029 | 0.061 |
| N2 | 90 | 0.021 | -0.099 | 0.137 |
| P0 | 30 | -0.067 | -0.110 | -0.025 |
| P0 | 90 | -0.084 | -0.157 | -0.011 |

## Redundancy (Spearman correlation between signals, in sample)

| M1 | M2 | E1 | H1 | N1 | N2 | P0 |
|---|---|---|---|---|---|---|
| 1.00 | -0.38 | 0.22 | 0.66 | -0.43 | -0.45 | 0.47 |
| -0.38 | 1.00 | -0.15 | -0.14 | 0.28 | 0.29 | 0.21 |
| 0.22 | -0.15 | 1.00 | 0.03 | -0.06 | -0.17 | 0.48 |
| 0.66 | -0.14 | 0.03 | 1.00 | -0.15 | -0.15 | 0.60 |
| -0.43 | 0.28 | -0.06 | -0.15 | 1.00 | 0.73 | 0.28 |
| -0.45 | 0.29 | -0.17 | -0.15 | 0.73 | 1.00 | 0.16 |
| 0.47 | 0.21 | 0.48 | 0.60 | 0.28 | 0.16 | 1.00 |

## Holdout (descriptive)

BTC from 2025-10-25 to 2026-10-28: return -27.2%, max drawdown -48.8%. Signal percentiles on the first holdout day:

| M1 | M2 | E1 | H1 | N1 | N2 | P0 |
|---|---|---|---|---|---|---|
| 0.65 | 0.63 | 0.09 | 0.64 | 0.82 | 0.75 | 0.60 |

## Known gaps (not modelled, no guessing)

- Spot ETF buyers: no free API; Farside blocks automated requests. Drop a CSV at data/etf_flows.csv (columns date, net_flow_usd_m) and the engine will include it.
- Leveraged traders (funding rates, open interest, basis): exchange APIs are unreachable from this machine. Not included.
- Holder age cohorts (long-term vs short-term holders, coin days destroyed, whale cohorts): paid data only on CoinMetrics and Glassnode.
- Exchange balances depend on address labelling. Coverage changes create jumps, and labels are applied to history, so E1 has hidden lookahead.

## Limits

- About 120 non-overlapping 30-day windows and 40 90-day windows in sample. Power is low; NONE means no evidence, not evidence of no effect.
- N1 and N2 (network growth) carry a secular confound: address growth and BTC returns have both declined over the years as the asset matured. A WEAK result there may be the time trend, not information about the next 30 to 90 days.
- MVRV and Puell are highest near cycle tops, of which the sample has two or three.
- Quintile breakpoints use the whole sample (descriptive, not a trading rule).
