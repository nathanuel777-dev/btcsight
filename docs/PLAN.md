# Build plan

Each phase has a gate. Do not start the next phase until the gate passes or the failure is reported.

## Phase 0: Real data and baseline

- [x] `pip install -r requirements.txt` and `python3 -m pytest -q` pass
- [x] `python3 scripts/week1_risk_baseline.py --refresh` runs on real data
- [x] Data checks pass: first date 2014-09-17 (BTC close near 457), last date within 2 days of today, no gap longer than 1 day, no zero or negative prices, row count matches calendar days
- [x] outputs/DATA_MANIFEST.md written: source, first and last date, row count, SHA256 of data/btc_usd_daily.csv
- [x] If Yahoo fails, use the fallback in the spec and record it in the manifest (not needed: Yahoo worked; Binance fallback is implemented in btc/data.py)

Gate: manifest exists and every data check is ticked.

## Phase 1: Validate the risk module

Build btc/validation.py and scripts/phase1_validate_risk.py. Follow section 8 of docs/BACKTEST_SPEC.md.

- [x] Rolling out-of-sample VaR at 95% and 99% for historical, EWMA-normal, and Cornish-Fisher
- [x] Kupiec and Christoffersen tests with p-values
- [x] Volatility forecast accuracy: EWMA vs trailing 30-day vs naive
- [x] Risk score information test: forward return and forward drawdown by score quintile, with block-bootstrap confidence intervals
- [x] Tests for every new function, including a no-lookahead test
- [x] outputs/validation_report.md with a plain verdict per method

Gate: report written. State which VaR method is calibrated and whether the risk score carries information. Both answers are allowed to be "no".

## Phase 2: Backtest engine

Build btc/backtest.py and btc/stats.py. Follow sections 2, 5, and 6 of the spec.

- [x] Execution model with 2-day shift, long or flat, costs on turnover
- [x] Metrics: CAGR, vol, Sharpe, Sortino, Calmar, max drawdown, longest drawdown, time in market, turnover, trades, worst month, CVaR 95
- [x] Stationary block bootstrap, circular-shift null, deflated Sharpe
- [x] Tests: weight 1 and zero cost reproduces buy-and-hold, future perturbation leaves past positions unchanged, higher cost lowers return, circular shift preserves time in market and turnover

Gate: all engine tests green before any strategy result is produced.

## Phase 3: Run the pre-registered backtest

Build scripts/phase3_backtest.py. Follow the spec exactly.

- [x] S1, S2, S3 with fixed parameters, benchmarks B0 and B1
- [x] Parameter grids as sensitivity tables only
- [x] Walk-forward variant compared to fixed parameters
- [x] Bootstrap, circular-shift null, cost sensitivity, cycle subperiods, multiple-testing adjustment
- [x] Holdout run once, last
- [x] outputs/TRIAL_LOG.md lists every spec tested
- [x] outputs/REPORT.md with verdict per strategy: PASS, PARTIAL, or FAIL

Gate: REPORT.md exists, numbers match the CSVs, tests green.

## Phase 4: Scenario model

Build btc/scenarios.py and scripts/phase4_scenarios.py.

- [x] Block-bootstrap Monte Carlo of 12-month paths, conditioned on the current volatility regime
- [x] Three explicit overlays (bear, base, bull) with every assumption written in a config dict and the report
- [x] Output: fan chart, probability of a drawdown of 30%, 50%, and 70% within 12 months, and median and 5th and 95th percentile price
- [x] State clearly that the output is a range of outcomes, not a forecast

## Phase 5: Dashboard and write-up

- [x] Streamlit page: risk score, regime, cycle position, scenario fan, backtest verdict (dashboard.py; also participants and evidence tabs)
- [x] README updated with results, limits, and how to reproduce
- [x] One-page write-up of method and findings, including what did not work (docs/WRITEUP.md)

## Phase 6: Participant engine (miners, exchanges, holders, network)

Build btc/onchain.py, btc/participants.py, btc/engine.py, scripts/phase6_participants.py, scripts/btc_state.py. Follow section 10 of the spec.

- [x] CoinMetrics community loader with cache, pagination, and a data manifest entry
- [x] Participant metrics M1, M2, E1, H1, N1, N2, P0 with past-only percentiles and a state label per participant
- [x] Tests for every metric, including a no-lookahead test
- [x] Information test per metric at 30 and 90 days with Bonferroni over 14 tests
- [x] outputs/PARTICIPANTS.md with a verdict per metric and the current state of each participant group
- [x] One-call engine snapshot (price, risk, regime, cycle, participants, scenarios, backtest verdicts) and outputs/STATE.md
- [x] Known gaps written down: ETF flows (no free API), derivatives funding and open interest (exchange APIs unreachable here), holder age cohorts (paid data)

Gate: PARTICIPANTS.md exists, tests green, every verdict follows section 10 without changes.

## Phase 7: Cycle valuation (MVRV Z-score, CVDD)

Build btc/bitview.py, btc/valuation.py, scripts/phase7_valuation.py and the Cycle valuation panel. Follow section 11 of the spec.

- [x] Bitview loader with cache, unfinished-day drop, local recompute check, stale fallback and a data manifest (outputs/DATA_MANIFEST_BITVIEW.md)
- [x] MVRV Z-score and CVDD with past-only percentiles and a no-lookahead test
- [x] Section 11 committed before any forward-return statistic (commit 1143fa3); script committed before its one run (commit 993c7ff)
- [x] Information test of V1 and V2 at 30 and 90 days with Bonferroni over 18 tests, run once
- [x] outputs/VALUATION.md: all four tests NONE; descriptive split at 2019-04-09 and correlation with H1
- [x] Panel shows each reading's percentile against its own history, its verdict chip and the Bitview credit; no fixed zones, no combined score

Gate: VALUATION.md exists, tests green, credit visible, no banned words.
