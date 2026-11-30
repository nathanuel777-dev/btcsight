# Phase 7: valuation readings

Bitview data through 2026-11-29. Tests use 2015-09-17 to 2025-10-24, run once on 2026-11-30. Pre-registered design: docs/BACKTEST_SPEC.md section 11 (committed before this run). The score is the raw reading, known one day after its date.

## Verdict

Neither reading clears the pre-registered bar (CI below zero and Bonferroni-adjusted Spearman p < 0.05).

A test that fails means no evidence of a link to forward returns at this bar, not proof that none exists.

## Information tests (non-overlapping windows, 90% bootstrap CIs, Bonferroni x18)

Q5 is the highest quintile (riskiest by hypothesis). An informative reading has Q5 minus Q1 forward return below zero with a CI that excludes zero.

| signal | metric | horizon | windows | q1_fwd_ret | q5_fwd_ret | q5_minus_q1_ret | ci_lo | ci_hi | spearman | p_bonf | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V1 | MVRV Z-score | 30 | 123 | 0.071 | 0.123 | 0.053 | -0.065 | 0.175 | -0.003 | 1.000 | NONE |
| V1 | MVRV Z-score | 90 | 41 | 0.378 | 0.628 | 0.251 | -0.309 | 0.826 | -0.003 | 1.000 | NONE |
| V2 | price / CVDD | 30 | 123 | 0.106 | 0.118 | 0.012 | -0.110 | 0.131 | -0.048 | 1.000 | NONE |
| V2 | price / CVDD | 90 | 41 | 0.350 | 0.229 | -0.121 | -0.536 | 0.345 | -0.112 | 1.000 | NONE |

Forward max drawdown, Q5 minus Q1 (negative means deeper drawdowns after high readings):

| signal | horizon | q5_minus_q1_dd | dd_ci_lo | dd_ci_hi |
|---|---|---|---|---|
| V1 | 30 | -0.053 | -0.097 | -0.011 |
| V1 | 90 | -0.155 | -0.254 | -0.063 |
| V2 | 30 | -0.095 | -0.136 | -0.057 |
| V2 | 90 | -0.200 | -0.284 | -0.122 |

## Rank correlation with H1 (MVRV, section 10), 2015-09-17 to 2025-10-24

| V1 | V2 | H1 |
|---|---|---|
| 1.000 | 0.929 | 0.995 |
| 0.929 | 1.000 | 0.905 |
| 0.995 | 0.905 | 1.000 |

## Before and after 2019-04-09 (descriptive, no verdicts)

The CVDD constant was chosen on 2019-04-09 with the earlier history visible.

| signal | horizon | period | windows | q5_minus_q1_ret | ci_lo | ci_hi | spearman | p |
|---|---|---|---|---|---|---|---|---|
| V1 | 30 | before 2019-04-09 | 43 | 0.208 | -0.018 | 0.430 | 0.107 | 0.493 |
| V1 | 30 | from 2019-04-09 | 79 | -0.045 | -0.152 | 0.068 | -0.092 | 0.421 |
| V1 | 90 | before 2019-04-09 | 14 | 0.191 | -0.564 | 0.975 | 0.165 | 0.573 |
| V1 | 90 | from 2019-04-09 | 26 | -0.307 | -0.817 | 0.226 | -0.316 | 0.116 |
| V2 | 30 | before 2019-04-09 | 43 | 0.053 | -0.172 | 0.281 | 0.095 | 0.546 |
| V2 | 30 | from 2019-04-09 | 79 | -0.036 | -0.148 | 0.082 | -0.138 | 0.225 |
| V2 | 90 | before 2019-04-09 | 14 | 0.191 | -0.564 | 0.975 | 0.103 | 0.725 |
| V2 | 90 | from 2019-04-09 | 26 | -0.112 | -0.519 | 0.332 | -0.320 | 0.111 |

## Limits

- The holdout was already used once, so it is not part of this test.
- Bitview series are not point-in-time and methods can change.
- Horizons of one year or more are not tested (about ten non-overlapping windows).
- The three readings move together; MVRV itself failed in section 10 (H1).
- No trading rule is built from V1 or V2.
