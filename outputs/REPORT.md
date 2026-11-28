# Backtest report

Data: BTC-USD daily close (see outputs/DATA_MANIFEST.md). Evaluation 2015-09-17 to 2025-10-24; holdout from 2025-10-25 (run on 2026-10-25 11:48 UTC, window 2025-10-25 to 2026-10-24).
Execution: signal at close t, fill at close t+1, 10 bps per unit turnover, long or flat, 365-day annualization. Spec: docs/BACKTEST_SPEC.md. A backtest can fail to reject a strategy; it cannot show that it works.

## 1. Verdict

| strategy | verdict | reason |
|---|---|---|
| S1 Trend (close > 200d SMA) | FAIL | shift-null p 0.070; excess vs B1 17.2%/yr, 90% CI [0.9%, 34.3%]; MaxDD -64.3% vs B0 -83.4%; beats B1 in 2/4 cycles. Failed: a_shift_p<0.05, c_dd_30pct_smaller, e_beats_B1_3of4. |
| S2 Risk score < 60 | FAIL | shift-null p 0.080; excess vs B1 13.7%/yr, 90% CI [-2.7%, 30.9%]; MaxDD -69.8% vs B0 -83.4%; beats B1 in 2/4 cycles. Failed: a_shift_p<0.05, b_boot_lo>0, c_dd_30pct_smaller, e_beats_B1_3of4. |
| S3 Vol target 40% | FAIL | shift-null p 0.141; excess vs B1 -3.7%/yr, 90% CI [-13.3%, 5.3%]; MaxDD -63.8% vs B0 -83.4%; beats B1 in 2/4 cycles. Failed: a_shift_p<0.05, b_boot_lo>0, c_dd_30pct_smaller, e_beats_B1_3of4. |

Criteria (all on the full evaluation period, base cost):

| strategy | a_shift_p<0.05 | b_boot_lo>0 | c_dd_30pct_smaller | d_beats_B1_at_30bps | e_beats_B1_3of4 |
|---|---|---|---|---|---|
| S1 | False | True | False | True | False |
| S2 | False | False | False | True | False |
| S3 | False | False | False | True | False |

## 2. Headline metrics (10 bps, 2-day execution lag)

| series | CAGR | Vol | Sharpe | Sortino | Calmar | MaxDD | LongestDD_days | TimeInMarket | AnnTurnover | Trades | WorstMonth | CVaR95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 0.784 | 0.551 | 1.325 | 1.492 | 1.219 | -0.643 | 1036.000 | 0.665 | 6.823 | 69.000 | -0.291 | 0.070 |
| B1 for S1 (w=0.66) | 0.581 | 0.448 | 1.247 | 1.669 | 0.865 | -0.671 | 1054.000 | 1.000 | 0.000 | 0.000 | -0.265 | 0.054 |
| S2 | 0.744 | 0.548 | 1.288 | 1.467 | 1.067 | -0.698 | 1311.000 | 0.677 | 7.021 | 71.000 | -0.291 | 0.069 |
| B1 for S2 (w=0.68) | 0.591 | 0.457 | 1.247 | 1.669 | 0.870 | -0.679 | 1054.000 | 1.000 | 0.000 | 0.000 | -0.269 | 0.055 |
| S3 | 0.593 | 0.426 | 1.308 | 1.760 | 0.929 | -0.638 | 823.000 | 1.000 | 6.740 | 3005.000 | -0.289 | 0.050 |
| B1 for S3 (w=0.71) | 0.616 | 0.476 | 1.247 | 1.669 | 0.884 | -0.697 | 1054.000 | 1.000 | 0.000 | 0.000 | -0.279 | 0.057 |
| B0 buy and hold | 0.843 | 0.674 | 1.247 | 1.669 | 1.011 | -0.834 | 1079.000 | 1.000 | 0.000 | 0.000 | -0.378 | 0.081 |

S1 and S2 are correlated by construction: position correlation 0.96, daily net return correlation 0.98.

## 3. Equity and drawdown

![equity and drawdown](05_equity_drawdown.png)

## 4. Tests

### Stationary block bootstrap vs B1 (mean block 30 days, 5000 resamples, 90% CI)

| strategy | boot_excess_ann | boot_excess_ci_lo | boot_excess_ci_hi | boot_sharpe_diff | boot_sharpe_diff_ci_lo | boot_sharpe_diff_ci_hi |
|---|---|---|---|---|---|---|
| S1 | 0.172 | 0.009 | 0.343 | 0.078 | -0.224 | 0.394 |
| S2 | 0.137 | -0.027 | 0.309 | 0.042 | -0.257 | 0.350 |
| S3 | -0.037 | -0.133 | 0.053 | 0.061 | -0.130 | 0.256 |

### Circular-shift null (2000 shifts, offset >= 30 days)

| strategy | shift_sharpe | shift_null_median_sharpe | shift_p_sharpe | shift_p_calmar |
|---|---|---|---|---|
| S1 | 1.325 | 0.967 | 0.070 | 0.045 |
| S2 | 1.288 | 0.980 | 0.080 | 0.066 |
| S3 | 1.308 | 1.158 | 0.141 | 0.200 |

### Cost sensitivity

| strategy | cost_bps | CAGR | Sharpe | B1_Sharpe | Sharpe_minus_B1 | MaxDD |
|---|---|---|---|---|---|---|
| S1 | 0 | 0.796 | 1.337 | 1.247 | 0.091 | -0.643 |
| S1 | 10 | 0.784 | 1.325 | 1.247 | 0.078 | -0.643 |
| S1 | 30 | 0.760 | 1.300 | 1.247 | 0.054 | -0.643 |
| S1 | 50 | 0.736 | 1.275 | 1.247 | 0.029 | -0.643 |
| S2 | 0 | 0.757 | 1.301 | 1.247 | 0.055 | -0.686 |
| S2 | 10 | 0.744 | 1.288 | 1.247 | 0.042 | -0.698 |
| S2 | 30 | 0.720 | 1.263 | 1.247 | 0.016 | -0.718 |
| S2 | 50 | 0.696 | 1.237 | 1.247 | -0.010 | -0.738 |
| S3 | 0 | 0.604 | 1.323 | 1.247 | 0.077 | -0.635 |
| S3 | 10 | 0.593 | 1.308 | 1.247 | 0.061 | -0.638 |
| S3 | 30 | 0.572 | 1.276 | 1.247 | 0.029 | -0.644 |
| S3 | 50 | 0.551 | 1.244 | 1.247 | -0.002 | -0.649 |

Optimistic 1-day-shift reference (not a headline):

| strategy | lag_days | CAGR | Sharpe | MaxDD |
|---|---|---|---|---|
| S1 | 1 | 0.722 | 1.264 | -0.702 |
| S1 | 2 | 0.784 | 1.325 | -0.643 |
| S2 | 1 | 0.705 | 1.249 | -0.777 |
| S2 | 2 | 0.744 | 1.288 | -0.698 |
| S3 | 1 | 0.588 | 1.306 | -0.646 |
| S3 | 2 | 0.593 | 1.308 | -0.638 |

The 1-day shift does not beat the 2-day shift here (checked with an independent calculation). The timing edge is small enough that a one-day change in fill moves it either way, which is itself a sign of fragility.

### Halving-cycle subperiods (B1 weight recomputed per subperiod)

| strategy | subperiod | days | CAGR | Sharpe | B1_Sharpe | MaxDD | B1_MaxDD | B0_MaxDD | Sortino | Calmar | TimeInMarket | B1_weight | beats_B1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 2015-09 to 2016-07 | 296 | 2.356 | 2.317 | 2.485 | -0.244 | -0.224 | -0.244 | 2.809 | 9.651 | 0.912 | 0.912 | False |
| S1 | 2016-07 to 2020-05 | 1402 | 1.033 | 1.415 | 1.245 | -0.643 | -0.631 | -0.834 | 1.481 | 1.607 | 0.603 | 0.603 | True |
| S1 | 2020-05 to 2024-04 | 1440 | 0.745 | 1.393 | 1.119 | -0.548 | -0.573 | -0.766 | 1.599 | 1.359 | 0.622 | 0.622 | True |
| S1 | 2024-04 to latest | 553 | -0.032 | 0.112 | 1.021 | -0.342 | -0.228 | -0.281 | 0.156 | -0.094 | 0.799 | 0.799 | False |
| S2 | 2015-09 to 2016-07 | 296 | 2.412 | 2.344 | 2.485 | -0.244 | -0.227 | -0.244 | 2.846 | 9.880 | 0.922 | 0.922 | False |
| S2 | 2016-07 to 2020-05 | 1402 | 1.000 | 1.408 | 1.245 | -0.624 | -0.626 | -0.834 | 1.473 | 1.603 | 0.596 | 0.596 | True |
| S2 | 2020-05 to 2024-04 | 1440 | 0.576 | 1.172 | 1.119 | -0.698 | -0.583 | -0.766 | 1.354 | 0.826 | 0.638 | 0.638 | True |
| S2 | 2024-04 to latest | 553 | 0.122 | 0.485 | 1.021 | -0.287 | -0.242 | -0.281 | 0.700 | 0.424 | 0.852 | 0.852 | False |
| S3 | 2015-09 to 2016-07 | 296 | 2.390 | 3.130 | 2.485 | -0.159 | -0.190 | -0.244 | 4.321 | 15.029 | 1.000 | 0.764 | True |
| S3 | 2016-07 to 2020-05 | 1402 | 0.530 | 1.177 | 1.245 | -0.589 | -0.644 | -0.834 | 1.462 | 0.899 | 1.000 | 0.623 | False |
| S3 | 2020-05 to 2024-04 | 1440 | 0.529 | 1.222 | 1.119 | -0.638 | -0.629 | -0.766 | 1.716 | 0.829 | 1.000 | 0.714 | True |
| S3 | 2024-04 to latest | 553 | 0.310 | 0.888 | 1.021 | -0.253 | -0.246 | -0.281 | 1.377 | 1.223 | 1.000 | 0.865 | False |

Note: the first subperiod is about 10 months long.

### Multiple testing

25 trials logged in outputs/TRIAL_LOG.md. A result survives if the Bonferroni-adjusted shift-null p is below 0.05 and the deflated Sharpe probability is above 0.95.

| strategy | n_trials | bonferroni_p_sharpe | deflated_sharpe | dsr_sr0_ann | survives_multiple_testing |
|---|---|---|---|---|---|
| S1 | 25 | 1.000 | 1.000 | 0.180 | False |
| S2 | 25 | 1.000 | 1.000 | 0.180 | False |
| S3 | 25 | 1.000 | 1.000 | 0.180 | False |

Read the deflated Sharpe with care: it tests the absolute Sharpe against zero skill, and BTC's own drift gives any long-biased rule a high absolute Sharpe (B0 has 1.25). A value near 1 says the return stream is not noise. It says nothing about timing skill over B1. The Bonferroni-adjusted shift-null p is the relevant multiple-testing number.

### Parameter sensitivity (table only, never used to pick the headline)

| strategy | param | primary | CAGR | Sharpe | B1_Sharpe | Calmar | MaxDD | AvgExposure |
|---|---|---|---|---|---|---|---|---|
| S1 | 100.000 | False | 0.850 | 1.423 | 1.247 | 1.315 | -0.646 | 0.623 |
| S1 | 150.000 | False | 0.899 | 1.458 | 1.247 | 1.412 | -0.637 | 0.653 |
| S1 | 200.000 | True | 0.784 | 1.325 | 1.247 | 1.219 | -0.643 | 0.665 |
| S1 | 250.000 | False | 0.739 | 1.258 | 1.247 | 1.084 | -0.681 | 0.716 |
| S2 | 50.000 | False | 0.731 | 1.316 | 1.247 | 1.107 | -0.661 | 0.621 |
| S2 | 60.000 | True | 0.744 | 1.288 | 1.247 | 1.067 | -0.698 | 0.677 |
| S2 | 70.000 | False | 0.850 | 1.357 | 1.247 | 1.163 | -0.731 | 0.752 |
| S3 | 0.300 | False | 0.489 | 1.359 | 1.247 | 0.930 | -0.526 | 0.561 |
| S3 | 0.400 | True | 0.593 | 1.308 | 1.247 | 0.929 | -0.638 | 0.706 |
| S3 | 0.500 | False | 0.668 | 1.276 | 1.247 | 0.942 | -0.709 | 0.815 |

### Walk-forward vs fixed parameters

| strategy | window | WF_Sharpe | Fixed_Sharpe | WF_Calmar | Fixed_Calmar | WF_CAGR | Fixed_CAGR | tuning_helps |
|---|---|---|---|---|---|---|---|---|
| S1 | 2016-09-17 to 2025-10-24 | 1.386 | 1.265 | 1.297 | 1.127 | 0.834 | 0.725 | True |
| S2 | 2016-09-17 to 2025-10-24 | 1.073 | 1.221 | 0.797 | 0.975 | 0.548 | 0.680 | False |
| S3 | 2016-09-17 to 2025-10-24 | 1.029 | 1.186 | 0.604 | 0.808 | 0.427 | 0.516 | False |

- S1: tuning helps on both Sharpe and Calmar.
- S2: tuning does not help.
- S3: tuning does not help.

## 5. Holdout

Frozen result (run on 2026-10-25 11:48 UTC, window 2025-10-25 to 2026-10-24). Run once with the fixed primary parameters. No re-tuning. Prices after that window are not part of this result.

| series | CAGR | Vol | Sharpe | Sortino | Calmar | MaxDD | LongestDD_days | TimeInMarket | AnnTurnover | Trades | WorstMonth | CVaR95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 0.003 | 0.178 | 0.107 | 0.084 | 0.028 | -0.120 | 329.000 | 0.205 | 4.000 | 4.000 | -0.079 | 0.023 |
| B1 for S1 (w=0.21) | -0.048 | 0.091 | -0.499 | -0.718 | -0.409 | -0.118 | 363.000 | 1.000 | 0.000 | 0.000 | -0.045 | 0.010 |
| S2 | -0.368 | 0.252 | -1.689 | -1.549 | -0.825 | -0.445 | 363.000 | 0.405 | 10.000 | 10.000 | -0.234 | 0.037 |
| B1 for S2 (w=0.41) | -0.100 | 0.179 | -0.499 | -0.718 | -0.447 | -0.224 | 363.000 | 1.000 | 0.000 | 0.000 | -0.087 | 0.020 |
| S3 | -0.257 | 0.390 | -0.566 | -0.803 | -0.543 | -0.473 | 363.000 | 1.000 | 5.186 | 193.000 | -0.207 | 0.045 |
| B1 for S3 (w=0.90) | -0.243 | 0.399 | -0.499 | -0.718 | -0.540 | -0.450 | 363.000 | 1.000 | 0.000 | 0.000 | -0.186 | 0.045 |
| B0 buy and hold | -0.272 | 0.442 | -0.499 | -0.718 | -0.558 | -0.488 | 363.000 | 1.000 | 0.000 | 0.000 | -0.204 | 0.050 |

One year is too short to confirm or reject anything. It is a sanity check that the rules behave out of sample the way they did in sample, not a test.

## 6. Limits

- Three halving cycles in the data. Every cycle-level statement is an anecdote.
- One asset. Daily closes only. No intraday path, so stops and gaps inside a day are invisible.
- Price source: Yahoo BTC-USD is a composite index, not a tradable venue price. Real fills, spreads, and fees differ by venue and size.
- Costs: drift rebalancing for fractional weights (S3, B1) is not charged.
- No cash yield while flat. Including T-bill income would raise the flat-heavy strategies a little.
- The risk score and the trend rule share the 200-day MA, so S1 and S2 are not independent tests.

## 7. Plain reading

- S1 (Trend (close > 200d SMA)) does not cut max drawdown by at least 30% versus buy and hold; against a constant-exposure twin it shows weak, mixed evidence of timing skill (shift-null p 0.070, bootstrap excess CI lower bound 0.9%).
- S2 (Risk score < 60) does not cut max drawdown by at least 30% versus buy and hold; against a constant-exposure twin it shows no evidence of timing skill (shift-null p 0.080, bootstrap excess CI lower bound -2.7%).
- S3 (Vol target 40%) does not cut max drawdown by at least 30% versus buy and hold; against a constant-exposure twin it shows no evidence of timing skill (shift-null p 0.141, bootstrap excess CI lower bound -13.3%).
