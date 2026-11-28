# Phase 1: risk module validation

Sample: 2015-09-17 to 2025-10-24 (holdout from 2025-10-25 excluded).
Every forecast uses data up to the prior close only.

## Verdict

- Calibrated VaR methods (Kupiec and Christoffersen p > 0.05 at 95% and 99%): none.
- Best volatility forecast by QLIKE: naive_expanding.
- Risk score: No evidence of information: no Q5 minus Q1 difference has a 90% CI that excludes zero in the direction of higher score, worse outcome.

## 1. VaR backtest (next-day log return)

- **historical**: not calibrated. 95%: 189 hits vs 185 expected, 99%: 43 hits vs 37 expected. Fails: 95% independence (Christoffersen), 99% independence (Christoffersen).
- **ewma_normal**: not calibrated. 95%: 179 hits vs 185 expected, 99%: 78 hits vs 37 expected. Fails: 99% coverage (Kupiec).
- **cornish_fisher**: not calibrated. 95%: 182 hits vs 185 expected, 99%: 27 hits vs 37 expected. Fails: 95% independence (Christoffersen).

| method | level | days | exceedances | expected | rate | kupiec_p | christoffersen_p | adequate |
|---|---|---|---|---|---|---|---|---|
| historical | 0.9500 | 3690 | 189 | 184.5000 | 0.0512 | 0.7349 | 0.0108 | False |
| historical | 0.9900 | 3690 | 43 | 36.9000 | 0.0117 | 0.3254 | 0.0140 | False |
| ewma_normal | 0.9500 | 3691 | 179 | 184.5500 | 0.0485 | 0.6736 | 0.1487 | True |
| ewma_normal | 0.9900 | 3691 | 78 | 36.9100 | 0.0211 | 0.0000 | 0.1113 | False |
| cornish_fisher | 0.9500 | 3690 | 182 | 184.5000 | 0.0493 | 0.8499 | 0.0248 | False |
| cornish_fisher | 0.9900 | 3690 | 27 | 36.9000 | 0.0073 | 0.0854 | 0.5280 | True |

## 2. Volatility forecast vs realized vol over the next 30 days

Lower QLIKE is better. naive_expanding is the std of all returns seen so far (a literal full-sample forecast would use the future, so it is replaced with the expanding version).

| forecast | days | corr | qlike | mean_forecast | mean_realized |
|---|---|---|---|---|---|
| ewma | 3661 | 0.4478 | 0.5698 | 0.6241 | 0.6150 |
| trailing_30d | 3661 | 0.3949 | 0.7140 | 0.6144 | 0.6150 |
| naive_expanding | 3661 | 0.0753 | 0.4060 | 0.7168 | 0.6150 |

Best correlation with realized vol: ewma. If QLIKE and correlation disagree, the low-QLIKE forecast is winning on level (it rarely under-forecasts, which QLIKE punishes), not on tracking changes in vol.

## 3. Risk score information (non-overlapping 30-day windows)

Quintile 5 is the highest (riskiest) score. CIs are 90% iid bootstrap over non-overlapping windows (5000 resamples). Quintile breakpoints use the whole sample, so this is descriptive.

| quintile | windows | score_min | score_max | mean_fwd_ret | ret_ci_lo | ret_ci_hi | mean_fwd_dd | dd_ci_lo | dd_ci_hi | share_dd20 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 25 | 2.1828 | 22.1175 | 0.0860 | 0.0142 | 0.1669 | -0.1243 | -0.1503 | -0.0983 | 0.2400 |
| 2 | 24 | 22.8007 | 33.3333 | 0.1258 | 0.0693 | 0.1871 | -0.1495 | -0.1773 | -0.1212 | 0.2500 |
| 3 | 25 | 33.5172 | 44.8570 | 0.0833 | -0.0007 | 0.1695 | -0.1440 | -0.1869 | -0.1066 | 0.1600 |
| 4 | 24 | 45.0766 | 73.4666 | 0.0357 | -0.0481 | 0.1229 | -0.1623 | -0.2007 | -0.1260 | 0.2917 |
| 5 | 25 | 73.8844 | 100.0000 | 0.0444 | -0.0136 | 0.1056 | -0.1443 | -0.1674 | -0.1218 | 0.2000 |

| metric | estimate | ci_lo | ci_hi | p_value |
|---|---|---|---|---|
| Q5 minus Q1: fwd_ret | -0.0416 | -0.1391 | 0.0534 |  |
| Q5 minus Q1: fwd_dd | -0.0200 | -0.0551 | 0.0141 |  |
| Q5 minus Q1: dd20 | -0.0400 | -0.2400 | 0.1600 |  |
| Spearman score vs fwd_ret | -0.0855 |  |  | 0.3470 |
| Spearman score vs fwd_dd | -0.0987 |  |  | 0.2777 |

Reading the table: if higher scores precede worse outcomes, Q5 minus Q1 fwd_ret and fwd_dd are negative and dd20 is positive, with CIs that exclude zero.

## Limits

- About 123 non-overlapping windows. Wide CIs are expected.
- The score's trend and drawdown parts are slow, so neighboring windows are still correlated. The iid bootstrap on non-overlapping windows may understate uncertainty.
- One asset, daily data, three halving cycles.
