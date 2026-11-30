# BTCSIGHT

**Live:** https://nathanuel777-dev.github.io/btcsight/ (rebuilt every 30 minutes by GitHub Actions; not investment advice)

How it stays up to date: `.github/workflows/btcsight.yml` runs `scripts/build_site.py` every 30 minutes. It downloads fresh prices (Yahoo, with CoinMetrics and Binance as fallbacks), on-chain data and news, checks the result, and publishes `web/` to GitHub Pages only if the checks pass. Add a repository secret `ANTHROPIC_API_KEY` to switch the analyst panel from rules to Claude (one call per daily close).

### Reliable scheduling (external trigger)

GitHub's own cron is best-effort: between 2026-11-28 and 2026-11-30 it ran 6 builds where about 90 were due, and the page went 8 hours without an update. The page shows its build age and turns the badge red after 120 minutes, but the fix is an external trigger:

- An external cron service (or any server you run) calls this every 30 minutes:
  `POST https://api.github.com/repos/nathanuel777-dev/btcsight/actions/workflows/btcsight.yml/dispatches`
  with headers `Accept: application/vnd.github+json` and `Authorization: Bearer <token>`, and body `{"ref":"main"}`.
- The token is a fine-grained personal access token for this one repository with **Actions: read and write** and nothing else. Store it only in the cron service. Never commit it and never paste it into chat.
- Check after 24 hours: `gh run list --workflow btcsight.yml --limit 60` should show at least 40 successful runs, and the page's build age should stay under 120 minutes.

The workflow keeps `workflow_dispatch` for this, and its own schedule stays as a backup.

Bitcoin-only risk, participant, scenario, and backtest engine. Built around BTC specifics: 365-day annualization, halving cycles, fat tails, on-chain data.

It describes the present and gives ranges of outcomes. It does not predict price. Every signal in it has been tested out of sample against a pre-registered bar, and the results are reported whether they help or not.

## What it covers

| Area | What you get | Module |
|---|---|---|
| Price risk | realized and EWMA vol, drawdown, VaR, CVaR, Cornish-Fisher VaR, Sharpe, Sortino, regime, risk score, vol-target sizing | `btc/risk.py` |
| Halving cycles | rebased cycle paths, per-cycle stats, where today sits versus past cycles | `btc/cycles.py` |
| Miners (structural sellers) | revenue, Puell multiple, hash ribbon, hashprice, fee share | `btc/participants.py` |
| Exchange balances (accumulation vs distribution) | supply on exchanges, 30-day change, net flows | `btc/participants.py` |
| Holders | MVRV, realized price (average cost basis), profit state | `btc/participants.py` |
| Network demand | active-address growth, funded-address growth | `btc/participants.py` |
| Supply | issuance, inflation rate, BTC left to mine | `btc/participants.py` |
| Spot ETF buyers | optional, from a CSV you provide (`data/etf_flows.csv`: date, net_flow_usd_m) | `btc/onchain.py` |
| Scenarios | 12-month bear, base, bull ranges and drawdown probabilities from a regime-conditioned block bootstrap | `btc/scenarios.py` |
| Backtests | execution model with costs and a 2-day lag, block bootstrap, circular-shift null, deflated Sharpe, walk-forward | `btc/backtest.py`, `btc/stats.py` |
| Validation | VaR coverage tests, vol forecast accuracy, signal information tests | `btc/validation.py` |
| One-call state | everything above in one dict, plus what the tests concluded | `btc/engine.py` |
| Web dashboard | terminal-style front end: price, quote, analyst view, news and macro with a scrolling tape, participants, Monte Carlo with a fundamentals case, risk, cycles, evidence | `web/`, `btc/web_export.py`, `scripts/serve_dashboard.py` |
| News | real headlines from CoinDesk, Cointelegraph, Decrypt, Bitcoin Magazine, Yahoo Finance, the Federal Reserve and Google News; topic tags and a note on why each topic matters | `btc/news.py` |
| Analyst view | Claude reads the dashboard numbers and headlines and writes a structured view; without Claude, a clearly labelled rule-based summary | `btc/ai_analyst.py` |
| Fundamentals case | base Monte Carlo case with its trend tilted by MVRV valuation, new supply, exchange flows and miner stress (judgment weights, capped) | `btc/scenarios.py` |
| Streamlit dashboard | older quick-look version of the same | `dashboard.py` |

Not covered, because there is no free data source reachable here: leveraged traders (funding rates, open interest, basis), holder age cohorts (long-term vs short-term holders, whales), automated ETF flows.

## Setup and reproduce

```
cd btc-risk-lab
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q

python scripts/phase0_data.py --refresh        # prices + data checks -> outputs/DATA_MANIFEST.md
python scripts/phase1_validate_risk.py         # -> outputs/validation_report.md
python scripts/phase3_backtest.py              # -> outputs/REPORT.md (holdout already run and frozen)
python scripts/phase4_scenarios.py             # -> outputs/SCENARIOS.md
python scripts/phase6_participants.py --refresh  # on-chain -> outputs/PARTICIPANTS.md
python scripts/btc_state.py                    # everything now -> outputs/STATE.md

python scripts/serve_dashboard.py --refresh    # web dashboard at http://127.0.0.1:8600
streamlit run dashboard.py                     # older Streamlit version at http://localhost:8501
```

The web dashboard uses only the Python standard library to serve it and hand-drawn SVG charts. It runs on this machine only (127.0.0.1). Headlines refresh on their own every 15 minutes (`--news-every MIN`, `0` to turn off); that only reads the RSS feeds and never calls Claude, and the page picks up new stories within a minute and marks them NEW. Every headline credits the outlet that published it and its website, plus the feed it came through. The "Update data" button downloads fresh prices, on-chain data and news, rebuilds the analyst view and `web/data.json`; the phase reports in `outputs/` are not re-run by it.

To turn on the Claude analyst view: `pip install anthropic`, set `ANTHROPIC_API_KEY` (or run `ant auth login`), then press "Update data". It uses `claude-opus-5-5` with structured output and costs roughly a few cents per update; the result is cached in `data/ai_analysis.json` until the next update. Without it, the panel shows a rule-based summary and says so.

Data sources: Yahoo Finance (BTC-USD, Binance fallback) and the CoinMetrics community API. Both are cached in `data/` with SHA256 hashes in the manifests.

## Results so far (in sample 2015-09-17 to 2025-10-24, holdout 2025-10-25 to 2026-10-24)

- **Backtests: S1 trend, S2 risk score, S3 vol target all FAIL** the pre-registered criteria. None beats a constant-exposure benchmark with the same average exposure by a margin that survives the shift null, and none cuts max drawdown by 30% versus buy and hold. S1 has a bootstrap excess return CI above zero but a shift-null p of 0.07 and lost to its benchmark in the current cycle.
- **VaR:** no method is calibrated at both 95% and 99%. Historical VaR has the right breach count but clustered breaches; EWMA-normal breaches about twice as often as it should at 99%.
- **Risk score:** no measurable information about forward 30-day returns or drawdowns.
- **Participant signals (Puell, hash ribbon, exchange balance change, MVRV, address growth, composite):** none is INFORMATIVE at the pre-registered bar. Network growth shows a WEAK pattern that is likely a secular trend (adoption growth and returns both fell over time).
- **Scenarios:** ranges depend more on the volatility assumption than on bear vs base vs bull.

Full detail: `outputs/REPORT.md`, `outputs/validation_report.md`, `outputs/PARTICIPANTS.md`, `outputs/SCENARIOS.md`, and the one-page write-up in `docs/WRITEUP.md`.

## Rules the code follows

No lookahead (every signal has a test that perturbs future data). Pre-registered tests in `docs/BACKTEST_SPEC.md`. Costs always on. 365-day annualization. Real data only in reports. The holdout was run once and is frozen in `outputs/holdout.csv`. See `CLAUDE.md`.

## Known limits

- Yahoo history starts 2014-09-17, so only the 2016, 2020, and 2024 halvings are covered. Three cycles is a tiny sample.
- Daily data only. No intraday path.
- Exchange balance data depends on address labels applied retroactively, so it is not point-in-time.
- The risk score and composite participant score are transparent heuristics, not forecasts.
