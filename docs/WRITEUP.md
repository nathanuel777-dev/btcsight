# btc-risk-lab: method and findings

## Question

Can a transparent Bitcoin risk model, or simple signals built from price and on-chain participant behaviour, improve on holding BTC once costs, execution lag, and multiple testing are accounted for?

## Method

- **Data.** Daily BTC-USD closes from Yahoo (2014-09-17 on) and CoinMetrics community on-chain metrics. Checks and SHA256 hashes are in the manifests.
- **Split.** A 365-day warmup, in-sample evaluation from 2015-09-17 to 2025-10-24, and a one-year holdout (2025-10-25 to 2026-10-24) run once and frozen.
- **Pre-registration.** Strategies, parameters, metrics, and pass criteria were written in `docs/BACKTEST_SPEC.md` before any result was seen. The participant signals (section 10) were written down before the on-chain data was downloaded.
- **Execution.** A signal at close t is filled at close t+1, so the first return earned is from t+1 to t+2. Long or flat. 10 bps per unit of turnover, with 0, 30, and 50 bps as sensitivity.
- **Benchmarks.** Buy and hold (B0), plus a constant-exposure twin (B1) with the same average exposure as the strategy. B1 is the fair comparison, because holding less BTC cuts drawdown by arithmetic alone.
- **Tests.**
  - Stationary block bootstrap of excess return over B1.
  - Circular-shift null: same positions, random time offset.
  - Cost sensitivity.
  - Halving-cycle subperiods.
  - Walk-forward refits.
  - Deflated Sharpe and Bonferroni over 25 logged trials.
- **Risk validation.** Kupiec and Christoffersen VaR tests; vol forecasts scored by QLIKE.
- **Signal information.** Quintile tests on non-overlapping windows, with bootstrap CIs.

## Findings

1. **No strategy passed.**
   - S1 (200-day trend) came closest. It beat B1 by 17% a year, with a 90% CI of [0.9%, 34%], but the shift-null p was 0.07.
   - S1 cut max drawdown from 83% to 64%, short of the 30% relative cut required.
   - S1 lost to B1 in the 2024 cycle.
   - Filling one day earlier made S1 worse, not better. That is a sign the edge is noise around crossover days.
2. **S2 (risk score) is S1 in disguise.** Their positions correlate at 0.96, and S2 is slightly worse.
3. **Volatility targeting (S3) smooths the ride but earns less.** Its Sharpe edge over B1 is inside the noise.
4. **No VaR method is calibrated at both 95% and 99%.** BTC's fat tails and volatility clustering break the normal model at 99%, and clustering breaks historical VaR.
5. **The risk score carries no measurable information** about forward 30-day returns or drawdowns.
6. **No on-chain participant signal is informative at the pre-registered bar.** That covers Puell, hash ribbon, exchange-balance change, MVRV, and the composite. Address-growth signals look WEAK, but adoption growth and returns both declined over the years, so the link is plausibly a time trend.
7. **Holdout year.** BTC fell 27%. S1 stayed near flat with 21% average exposure. S2 lost 37%, worse than its own benchmark.

## What this does and does not show

- It does not show these signals are useless. With three halving cycles and about 120 independent monthly windows, statistical power is low. "No evidence" is not "evidence of nothing".
- It does show that the familiar BTC signals do not clear an honest bar once costs, lag, a fair benchmark, and the number of trials are counted.
- The participant engine is most useful as a description of who is doing what now: miners, exchanges, holders, network. It is not a timing tool.
- The scenario ranges are driven mostly by the volatility assumption. Today's volatility is near a record low.

## What did not work or is missing

- Exchange-balance data is not point-in-time (labels are applied retroactively).
- No free source for derivatives positioning, holder age cohorts, or automated ETF flows was reachable.
- Drift-rebalancing costs for fractional weights are not charged.
- No cash yield is earned while flat.

## Next steps worth doing

1. Add funding, open-interest, and ETF data from a reachable or paid source, then pre-register tests for them.
2. Test S1 as a drawdown-control overlay against B1 over more assets, not as alpha.
3. Re-run the participant tests in a year on new data, untouched, as a second holdout.
