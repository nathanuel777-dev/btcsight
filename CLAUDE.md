# btc-risk-lab

Bitcoin-only risk, halving-cycle, and backtest toolkit.
Stack: Python 3.11+, pandas, numpy, scipy, matplotlib, yfinance, pytest.

## Mission

Build a Bitcoin risk and scenario model, then test whether its signals hold up out of sample.
The goal is an honest answer, not a good-looking one. A clean negative result is a valid deliverable.
A backtest cannot prove a strategy works. It can only fail to reject it. Never write "proves" or "predicts" in code, docs, or reports.

## Hard rules

1. No lookahead. A signal computed from the close of day t is filled at the close of day t+1. Every new rolling or expanding function needs a test that perturbs future data and checks past outputs do not change.
2. Pre-registration. The strategies, parameters, metrics, and pass criteria live in docs/BACKTEST_SPEC.md and are fixed before any result is seen. Do not edit them after running. Any change after seeing results goes in outputs/TRIAL_LOG.md with date and reason, and counts as one more trial.
3. Holdout. The last 365 days of data are untouched until the final run. Run it once. Never tune on it.
4. Costs are always on. Base case 10 bps per unit of turnover. Report 0, 30, and 50 bps as sensitivity.
5. BTC trades every day. Annualize with 365, never 252.
6. Real data only in reported results. If a download fails, try the fallback in the spec. If that fails, stop and tell the user. Never fabricate or synthesize data for a report. Synthetic data is allowed in tests only.
7. pytest must pass before and after every change. Run `python3 -m pytest -q`.
8. Keep dependencies to requirements.txt. Ask before adding any.
9. Report the benchmark that matters. Compare against buy-and-hold AND a constant-exposure benchmark with the same average exposure. Less exposure lowers drawdown by arithmetic alone.

## Commands

```
pip install -r requirements.txt
python3 -m pytest -q
python3 scripts/week1_risk_baseline.py --refresh
```

## Layout

- btc/data.py: loaders, halving dates (exists)
- btc/risk.py: volatility, VaR, CVaR, regime, risk score, vol-target sizing (exists)
- btc/cycles.py: halving-cycle paths and stats (exists)
- btc/validation.py: VaR backtests, vol forecast checks, risk-score information tests (build in Phase 1)
- btc/backtest.py: execution model, costs, metrics (build in Phase 2)
- btc/stats.py: block bootstrap, circular-shift null, deflated Sharpe (build in Phase 2)
- btc/scenarios.py: scenario ranges (Phase 4)
- scripts/: runnable entry points, one per phase
- outputs/: generated charts, CSVs, reports. TRIAL_LOG.md and REPORT.md live here.
- docs/PLAN.md: phases and gates. docs/BACKTEST_SPEC.md: locked test design.

## Workflow

Read docs/PLAN.md and docs/BACKTEST_SPEC.md before writing code.
Work phase by phase. Tick the checkboxes in docs/PLAN.md as gates pass.
If a gate fails, fix the cause or report it. Do not loosen the gate.
If git is initialized, commit at the end of each phase with a plain message.

## How to talk to the user

The user goes by ENEN and calls you Kiro. Direct answer first, then what is good, what is weak or risky, and what to fix.
Short sentences. No filler. No praise for results. Flag problems early.
