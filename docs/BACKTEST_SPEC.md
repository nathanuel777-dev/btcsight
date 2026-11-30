# Backtest and validation spec

Locked before any result is seen. Do not edit thresholds after running.
Any change goes in outputs/TRIAL_LOG.md with date and reason and counts as one more trial.

## 1. Data

- BTC-USD daily close, 2014-09-17 to the latest complete UTC day. Source: Yahoo Finance via yfinance.
- Fallback if Yahoo fails: Binance public daily klines (BTCUSDT) or CoinGecko market chart. Record the source in outputs/DATA_MANIFEST.md.
- Warmup: the first 365 days feed indicators only. Evaluation starts 2015-09-17.
- Holdout: the final 365 days. Not used for any choice, plot, or tuning until step 7 of section 6.

## 2. Execution model

- Signal is computed from data up to the close of day t.
- Fill at the close of day t+1. The first return earned is close t+1 to close t+2. In code: weight applied to the return on day s equals signal at day s-2.
- Optimistic reference variant with a 1-day shift is reported for comparison only. Never headline it.
- Long or flat only. Weight between 0 and 1. No leverage. No shorting.
- Cost: 10 bps of traded notional per unit of turnover in the base case (fee plus slippage). Sensitivity: 0, 30, 50 bps. Deduct on the fill day.
- Returns: simple returns for compounding. Log returns only for the risk module.

## 3. Strategies (maximum 3, fixed)

S1 Trend. Long when close is above its 200-day simple moving average, else flat.
S2 Risk-score de-risk. Long when risk_score (btc/risk.py) is below 60, else flat. Note: the score includes a trend component, so S1 and S2 are correlated. Report their correlation.
S3 Volatility target. Weight = min(1, 0.40 / EWMA vol), EWMA vol lagged one day inside the function, then the 2-day execution shift applies on top.

Benchmarks:
- B0 Buy and hold.
- B1 Constant exposure. Weight equals the strategy's own average exposure over the same sample, held constant. Costs apply. This is the fair comparison, because lower exposure cuts drawdown by arithmetic.

## 4. Parameters

- Primary results use the fixed values above. They are set a priori.
- Sensitivity grids, reported as tables only and never used to pick the headline:
  S1 moving average length in {100, 150, 200, 250}
  S2 threshold in {50, 60, 70}
  S3 target vol in {0.30, 0.40, 0.50}
- Walk-forward variant: expanding window, refit once per year on the grid by maximum Calmar on the training window, apply to the next 12 months, stitch the out-of-sample segments. Compare against the fixed-parameter result. If walk-forward is worse, say tuning does not help.

## 5. Metrics

CAGR, annualized volatility, Sharpe, Sortino, Calmar, maximum drawdown, longest drawdown in days, fraction of time in market, annual turnover, number of trades, worst calendar month, CVaR 95 (daily).

## 6. Statistical tests and procedure

1. Stationary block bootstrap, mean block length 30 days, 5000 resamples. Apply to daily strategy return minus B1 return. Report 90% confidence intervals for the annualized excess return and the Sharpe difference.
2. Circular-shift null. Shift the strategy's position series by a random offset (at least 30 days), 2000 times, recompute Sharpe and Calmar on the real returns. This keeps time in market, turnover, and autocorrelation. p-value = share of shifted runs at least as good as the real run.
3. Cost sensitivity at 0, 10, 30, 50 bps.
4. Subperiods by halving cycle: 2015-09 to 2016-07, 2016-07 to 2020-05, 2020-05 to 2024-04, 2024-04 to latest. Report each metric per subperiod.
5. Multiple testing. Count every specification run (3 strategies, grid points, walk-forward, cost and shift variants that were used for decisions). Log them in outputs/TRIAL_LOG.md. Report the deflated Sharpe ratio using that trial count, and Bonferroni-adjusted null p-values.
6. Walk-forward comparison from section 4.
7. Holdout. Run the final chosen specs on the last 365 days once. Record the numbers in the report without re-tuning.

## 7. Pass criteria (fixed)

A strategy is PASS only if all hold on the full evaluation period with base costs:
a. Circular-shift null p-value for Sharpe is below 0.05 before adjustment.
b. Bootstrap 90% CI lower bound for excess return over B1 is above 0.
c. Maximum drawdown is at least 30% smaller (relative) than B0.
d. Sharpe still exceeds B1 at 30 bps cost.
e. It beats B1 on Sharpe in at least 3 of the 4 subperiods.

PARTIAL: c and d hold but a or b fails. Meaning: works as a drawdown control, no evidence of timing skill.
FAIL: anything else.

Also report whether the result survives the multiple-testing adjustment. A PASS that fails the adjustment is labeled PASS (unadjusted).

## 8. Risk module validation

Use only information available at each date.

- Rolling VaR at 95% and 99% for the next-day return. Methods: historical over trailing 365 days, EWMA-normal (lambda 0.94), Cornish-Fisher over trailing 365 days. Start 2015-09-17.
- Count exceedances. Kupiec proportion-of-failures test and Christoffersen independence test. Report counts, expected counts, p-values. Adequate coverage means p above 0.05 on both.
- Volatility forecast: compare EWMA, trailing 30-day, and a naive full-sample forecast against realized volatility over the next 30 days. Report correlation and QLIKE loss.
- Risk score information: bucket the score at date t into quintiles. For each bucket report mean forward 30-day return, mean forward 30-day maximum drawdown, and the share of windows with a drawdown of 20% or more. Use non-overlapping 30-day windows or a block bootstrap for confidence intervals. State whether higher scores precede worse outcomes with a confidence interval that excludes zero.

## 9. Report format (outputs/REPORT.md)

1. Verdict table: strategy, PASS or PARTIAL or FAIL, one-line reason.
2. Headline metrics table for S1, S2, S3, B0, B1.
3. Equity and drawdown chart.
4. Test results: bootstrap, shift null, cost sensitivity, subperiods, multiple testing, walk-forward.
5. Holdout result.
6. Limits: three halving cycles, one asset, daily data, price source quirks.
7. One plain sentence per strategy: what it does and does not show.

## 10. Participant signals (added 2026-10-29, written before the on-chain data was downloaded)

Goal: describe what each market participant group is doing, then test whether any of it carries information about forward returns. Same honesty rules as above.

Data: CoinMetrics community API (free tier), daily. A value dated t is treated as known at the close of t+1 (shift by one day). Exchange-flow metrics carry "flash" status and exchange address labels are applied retroactively, so they are not point-in-time. Report this as a lookahead risk.

Metrics (signed so that a higher value is the hypothesized higher risk):

| id | participant | metric | hypothesis (higher value means) |
|---|---|---|---|
| M1 | miners | Puell multiple: miner revenue USD / its 365-day mean | miners flush, more selling, higher risk |
| M2 | miners | minus hash ribbon: -(30d SMA hash rate / 60d SMA hash rate - 1) | miner capitulation, higher near-term risk |
| E1 | exchange balances | 30-day change in exchange-held supply, as a share of total supply | coins moving to exchanges (distribution), higher risk |
| H1 | holders | MVRV (market cap / realized cap) | holders in large profit, higher risk |
| N1 | network demand | minus (30d SMA active addresses / 365d SMA - 1) | falling activity, higher risk |
| N2 | network demand | minus 90-day growth in addresses with a balance | slowing adoption, higher risk |
| P0 | composite | mean of the six expanding percentile ranks above | combined participant risk |

Percentile ranks use only past data (expanding, minimum 365 days).

Test: same as section 8 risk-score test. Sample 2015-09-17 to the day before the holdout. Non-overlapping windows at horizons 30 and 90 days. Quintiles of the metric. Report mean forward return, mean forward max drawdown, share of windows with a 20% drawdown, Q5 minus Q1 with 90% bootstrap CIs (5000 resamples), and Spearman correlation with forward return.

Verdict per metric and horizon (7 metrics x 2 horizons = 14 tests):
- INFORMATIVE: Q5 minus Q1 forward return has a 90% CI entirely below zero AND Spearman correlation with forward return is negative with Bonferroni-adjusted p (x14) below 0.05.
- WEAK: the CI condition holds but the Bonferroni condition fails, or the reverse.
- NONE: neither holds, or the sign is opposite to the hypothesis.

The holdout year is reported descriptively only (current metric values and what followed). No trading rule is built from these metrics in this phase; any rule would need its own pre-registered backtest under sections 2 to 7.

## 11. Valuation readings (added 2026-11-30, written before any forward-return statistic for these readings)

Data: Bitview (bitview.space), daily. A value dated t is treated as known at the close of t+1. Prices for returns: the same series as section 10.

| id | metric | hypothesis (higher value means) |
|---|---|---|
| V1 | MVRV Z-score, expanding population std from the first priced day | higher risk |
| V2 | price / CVDD | higher risk |

MVRV itself is H1 in section 10 and is not retested.

Test: as section 10. Sample 2015-09-17 to 2025-10-24. Horizons 30 and 90 days, non-overlapping windows, quintiles, Q5 minus Q1 forward return with 90% bootstrap CI (5000 resamples), Spearman correlation with forward return. Four new tests, 18 participant and valuation tests in total, so Bonferroni uses x18 for the new ones. Section 10 verdicts stay as published.

Verdicts: the INFORMATIVE, WEAK, NONE rules of section 10.

Also report, without changing verdicts: rank correlation of V1 and V2 with H1, and the same statistics before and after 2019-04-09 (the CVDD constant was chosen then).

Limits: the holdout was already used once, so it is descriptive only. Bitview series are not point-in-time and methods change. Horizons of one year or more are not tested because the sample holds about ten non-overlapping windows. No trading rule is built from V1 or V2.
