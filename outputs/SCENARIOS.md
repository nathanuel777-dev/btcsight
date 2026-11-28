# Phase 4: 12-month scenario ranges

**This is a range of outcomes under stated assumptions. It is not a forecast.** The drift in each overlay is chosen, not estimated. Change the assumptions and the numbers move one for one.

- As of: 2026-10-28 close, BTC-USD 81,268
- Current regime: trend up, volatility normal (30-day vol at the 3% percentile of the past two years)
- Paths: 10,000 per scenario, 365 days, stationary block bootstrap, mean block 30 days, seed 0
- Conditioning: the first block of each path starts on one of 3,544 past days in the same 'normal' vol regime; later blocks come from all history (2014-09-17 to 2026-10-28).
- All overlays reuse the same bootstrap draws, so differences between them come only from the assumptions.
- Vol anchor: realized vol of the last 365 days, 44% a year. Full-history vol is 66%, driven by 2017-2021; replaying it would inflate every range and drawdown probability. Both versions are shown below.

## Results

Drawdown probability: share of paths whose running drawdown from the 12-month high (starting at today's price) reaches the level at any point within 12 months.

| scenario | annual_log_drift | target_vol | p5_price | p50_price | p95_price | p5_return | p50_return | p95_return | prob_dd_30 | prob_dd_50 | prob_dd_70 | prob_below_start |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bear | -0.50 | 55.2% | 18,776 | 48,282 | 134,595 | -76.9% | -40.6% | 65.6% | 97.4% | 69.0% | 23.4% | 80.5% |
| base | 0.15 | 44.2% | 43,624 | 92,870 | 210,897 | -46.3% | 14.3% | 159.5% | 66.1% | 16.8% | 0.7% | 38.9% |
| bull | 0.50 | 44.2% | 61,905 | 131,789 | 299,277 | -23.8% | 62.2% | 268.3% | 47.3% | 5.7% | 0.1% | 15.1% |
| historical (reference) | 0.43 | 66.4% | 39,089 | 121,545 | 416,405 | -51.9% | 49.6% | 412.4% | 86.8% | 38.4% | 5.8% | 28.4% |

![scenario fan](06_scenario_fan.png)

### Sensitivity: same overlays with full-history vol as the anchor

| scenario | annual_log_drift | target_vol | p5_price | p50_price | p95_price | p5_return | p50_return | p95_return | prob_dd_30 | prob_dd_50 | prob_dd_70 | prob_below_start |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bear | -0.50 | 82.9% | 11,573 | 47,784 | 222,719 | -85.8% | -41.2% | 174.1% | 99.7% | 85.6% | 47.9% | 72.1% |
| base | 0.15 | 66.4% | 29,621 | 92,103 | 315,538 | -63.6% | 13.3% | 288.3% | 92.4% | 49.3% | 10.7% | 42.9% |
| bull | 0.50 | 66.4% | 42,034 | 130,700 | 447,769 | -48.3% | 60.8% | 451.0% | 85.3% | 36.0% | 5.0% | 24.9% |

The gap between the two tables is the size of the vol assumption. Medians barely move, but for drawdown probabilities and tail prices the vol anchor matters more than the choice between base and bull.

## Assumptions (config: OVERLAYS in btc/scenarios.py)

Each overlay demeans the historical daily log returns, rescales them to target vol = vol_mult x anchor vol, and adds annual_log_drift / 365 per day.

| scenario | annual_log_drift | median_12m_move_implied | vol_mult | story |
|---|---|---|---|---|
| bear | -0.50 | -39% | 1.25 | Post-peak cycle bear like 2018 and 2022: ETF net outflows, risk-off macro, tighter liquidity, miner selling. Volatility 25% above the anchor. |
| base | 0.15 | +16% | 1.00 | Muddle-through: modest ETF inflows, neutral macro liquidity, issuance already halved in 2024 and priced in. Volatility at the anchor. |
| bull | 0.50 | +65% | 1.00 | Renewed demand: strong ETF and corporate treasury inflows, easing liquidity, fixed supply meeting rising demand. Volatility at the anchor. |

The 'historical (reference)' row keeps the raw historical drift (0.43 log per year, about +53%). It is shown to make one point: replaying BTC's past drift is itself a bullish assumption, because the early years of tiny market cap dominate that mean.

## Limits

- The vol anchor is the largest single assumption. Recent vol has been the lowest in BTC's history; if that regime ends, the full-history table is closer to the truth.
- The regime filter is coarse. 'normal' covers about 80% of history, so conditioning on it changes little. A 30-day vol near the bottom of its 2-year range has historically tended to be followed by higher vol, and the bootstrap only partly captures that.
- Block bootstrap keeps fat tails and volatility clustering inside a block, not across blocks. Regime shifts longer than about a month are under-represented.
- Daily closes only. Intraday wicks would make drawdown probabilities higher.
- Narratives (ETF flows, supply, macro liquidity) are labels on the drift numbers. They are not modelled from data.
- Three halving cycles of history. Tail events larger than anything in 2014-2026 cannot appear in a bootstrap.
