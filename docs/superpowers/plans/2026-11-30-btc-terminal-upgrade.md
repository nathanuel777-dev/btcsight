# BTC Terminal Upgrade Implementation Plan

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking. Without those skills, follow the tasks in order and stop at every "Owner decision".

Date: 2026-11-30. Repo: `nathanuel777-dev/btcsight` at commit `a9a2c31`. Live: https://nathanuel777-dev.github.io/btcsight/

Goal: Fix wrong numbers on the public page, add MVRV Z-score and CVDD as a "Cycle valuation" view, then make the product safe to sell.

Architecture: Keep the Python package, static front end, and GitHub Actions build. Add one data module (`btc/bitview.py`) and one pure maths module (`btc/valuation.py`). Paid features need a backend later and get their own plan.

Tech stack: Python 3.11, pandas, numpy, scipy, matplotlib, yfinance, pytest, vanilla JS, lightweight-charts 4.2.0. Phase 1 and 2 add no dependency.

Spec: `CLAUDE.md`, `docs/BACKTEST_SPEC.md`, `docs/PLAN.md`, and this file. Save this file as `docs/superpowers/plans/2026-11-30-btc-terminal-upgrade.md`.

Talk to the owner (ENEN) in the style set in `CLAUDE.md`.

## How to run this plan

1. Work on branch `upgrade/valuation`. Do not push to `main` without the owner's yes. A push to `main` deploys.
2. Read `CLAUDE.md`, `docs/PLAN.md`, `docs/BACKTEST_SPEC.md` first.
3. Run `python3 -m pytest -q` before the first change. Expected: 70 passed.
4. Phase 1, then Phase 2. Stop and report after each phase.
5. Phase 3 and 4 need owner decisions. Phase 5 is a feature spec, not a task list. Write a separate plan per feature before coding it.
6. Line numbers refer to commit `a9a2c31`. Search for the quoted text if lines moved.

## Verdict from the review

The foundation is strong. The product is not ready to sell. Three things block it: wrong numbers, data licences, and no reason to pay.

Keep these. Do not remove them while you redesign:
- Honest results on screen: 0 of 3 rules passed, 0 of 14 signal tests informative.
- Pre-registered criteria, trading costs, fill delay, frozen holdout.
- Build rejects stale or empty data. Price source fallbacks.
- Dark terminal look, IBM Plex, amber accent, news credits, "?" help, "Rules, not AI" label.

## Owner decisions

| ID | Question | Recommended default | Blocks |
|----|----------|---------------------|--------|
| D1 | Rename the product? | Plumbline, only after name checks pass | Task 13 |
| D2 | Move all on-chain data from CoinMetrics to Bitview? | Yes, before any paid feature | Task 11 |
| D3 | Which price feeds the public and paid pages? | Licensed feed, or Bitview with an "on-chain estimate" label | Task 12 |
| D4 | Keep the Binance live chart? | Remove from the paid product unless Binance gives written permission | Task 12 |
| D5 | Remove the public "Cautious / Constructive" stance? | Yes | Task 12 |
| D6 | Backend stack and payment provider? | Decide after a provider approves the product in writing | Phase 5 |

Tasks 1 to 10 need no decision. Start there.

Owner answers, 2026-11-30:
- D2: keep CoinMetrics. Task 11 is not done. The site must stay free (CC BY-NC) unless CoinMetrics agrees otherwise.
- D3: "use more data": the daily close stays Yahoo (named on screen); Bitview's on-chain estimated close is shown beside it as a cross-check with the gap.
- D4: keep the Binance live chart on the free site; remove it from any paid version without written permission.
- D5: keep the stance and add a conditions line (trend, volatility percentile, distance from highest close) computed from the numbers.
- D1, D6: not decided yet.

## Verified state on 2026-11-30

- 70 tests pass.
- GitHub shows 9 workflow runs in total. The cron says every 30 minutes. Scheduled runs happened at 2026-11-28 12:15 and 20:31, 2026-11-29 01:35, 09:23 and 18:13, 2026-11-30 00:42 UTC. That is 6 runs where about 90 were due. At 08:55 UTC the page was 8 hours old.
- Live build `2026-11-30 00:43 UTC`: close 2026-11-28 at 59,321, 30 day change -23.7%, risk score 86.9, MVRV 1.120.

## Global Constraints

From `CLAUDE.md`:
- Bitcoin only.
- No lookahead. Every new rolling or expanding function needs a test that changes future data and checks past output stays the same.
- Pre-registration. Parameters, metrics and pass criteria go into `docs/BACKTEST_SPEC.md` before any result. Later changes go into `outputs/TRIAL_LOG.md` with date and reason and count as a trial.
- Holdout 2025-10-25 to 2026-10-24 was run once. Never tune on it.
- Costs always on: 10 bps base, report 0, 30, 50. Annualize with 365.
- Real data only in reports. Synthetic data in tests only.
- `python3 -m pytest -q` passes before and after every change.
- Dependencies stay in `requirements.txt`. Ask before adding one.
- Compare against buy and hold and the constant-exposure twin.
- Never write "proves" or "predicts" in code, docs or reports.

Product wording (applies to UI, AI prompts, reports, marketing):
- Describe conditions. No buy, sell, hold, entry or target language.
- Banned on screen: "buy zone", "sell zone", "undervalued", "overvalued", "cheap", "cheaper", "richer", "top signal", "bottom signal".
- Allowed: "low versus its own history", "above its 200 day average", "not tested".
- One number format everywhere, for example `$59,590` and `-52.0%`.

Data:
- Every source shown on screen has a credit and a licence you have checked.
- Bitview data is CC BY 4.0. Show "Bitview (bitview.space)", "CC BY 4.0", both links, and that percentiles are computed by us.
- Never fill a missing value with a guess. Show "n/a" and the last good date.

## Review Focus

1. Bitview is down or changes its response shape. Expected: the site builds, the valuation panel says unavailable or shows the cached date. Test in Task 8.
2. The series includes the unfinished UTC day. Expected: dropped. Test in Task 7.
3. A downloaded series disagrees with our recompute. Expected: reject the download, keep the cache. Tests in Task 7 and 8.
4. A percentile is empty (under 365 days or missing). Expected: "n/a", never "0th". Test in Task 9.
5. An old build stays online. Expected: red age badge after 120 minutes. Test in Task 4.

---

# Phase 1: Fix wrong numbers and public bugs

### Task 1: Cycle table shows the worst fall inside each cycle

Problem: `btc/cycles.py:61` measures the fall after the cycle peak only. The 2020 cycle shows -16%. The worst fall inside that cycle was -77%.

Files:
- Modify: `btc/cycles.py:49-66`, `web/app.js:704-712`, `web/index.html` (`help-cycle` text), `outputs/cycle_stats.csv`
- Test: `tests/test_fixes.py` (create)

Interfaces:
- Produces: column `max_drawdown` replaces `drawdown_from_peak` in `cycles.cycle_stats`.

- [ ] Step 1: Create `tests/test_fixes.py` with the imports and this test.

```python
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import cycles, news, risk  # noqa: E402


def test_max_drawdown_counts_falls_before_the_cycle_peak():
    idx = pd.date_range("2020-05-11", periods=6)
    close = pd.Series([100.0, 200.0, 50.0, 120.0, 400.0, 380.0], index=idx)
    assert cycles.cycle_stats(close).iloc[0]["max_drawdown"] == pytest.approx(-0.75)
```

- [ ] Step 2: Run `python3 -m pytest -q tests/test_fixes.py`. Expected: FAIL, `KeyError: 'max_drawdown'`.
- [ ] Step 3: In `cycle_stats`, delete the `after` line and emit `"max_drawdown": float((seg / seg.cummax() - 1).min())`.
- [ ] Step 4: In `app.js`, read `s.max_drawdown`, rename header "Fall after" to "Worst fall". Keep the `*` note for the open cycle. Help text: "Worst fall is the largest drop from a high to a later low inside that cycle."
- [ ] Step 5: Regenerate one file only: `python3 -c "from btc import data, cycles; cycles.cycle_stats(data.load_btc()['Close']).to_csv('outputs/cycle_stats.csv')"`. Expected: 2020 row near -0.77.
- [ ] Step 6: Run all tests, then commit `fix: cycle table shows worst fall inside each cycle`.

### Task 2: Honest tail risk numbers

Problem: the page shows "Bad day, 1 in 100: -9.6%". That is a Cornish-Fisher estimate in log returns printed as a percent. As a price fall it is -9.1%. On the 2026-11-27 close, the 365 day historical 99% was -5.7% and 1 day was worse than the formula.

Files:
- Modify: `btc/risk.py`, `btc/engine.py:59-70` (risk block), `web/app.js` (`renderQuote`, `renderRisk` rows at 675-679), `btc/ai_analyst.py:163`, `web/index.html` (`help-risk`)
- Check: `dashboard.py:96-97` and `scripts/btc_state.py:35-38` read the same keys. Their labels must say the figures are price falls.
- Test: `tests/test_fixes.py`, `tests/test_engine.py`, `tests/test_ai_analyst.py:16` (add `var99_1d_hist_365` to the sample payload)

Interfaces:
- Produces: `risk.to_simple_loss(log_loss: float) -> float`, `risk.exceedances(r: pd.Series, var_log: float) -> int`. Snapshot risk keys: existing VaR and CVaR keys now hold simple price falls. New keys `var99_1d_hist_365`, `var99_breaches_365`.

- [ ] Step 1: Add the failing test.

```python
def test_simple_loss_and_exceedances():
    assert risk.to_simple_loss(0.095704) == pytest.approx(0.091267, abs=1e-6)
    r = pd.Series([-0.2, -0.05, 0.01, np.nan])
    assert risk.exceedances(r, 0.1) == 1
```

- [ ] Step 2: Run it. Expected: FAIL, missing attribute.
- [ ] Step 3: Implement. `to_simple_loss` returns `1 - exp(-log_loss)`. `exceedances` counts `r < -var_log`.
- [ ] Step 4: In `engine.snapshot`, count breaches in log space first, then convert every VaR and CVaR with `to_simple_loss`. Add to `test_snapshot_on_synthetic_data`: `var99_1d_cf_365` equals `to_simple_loss(var_cornish_fisher(r.iloc[-365:], 0.99))`, and `var99_breaches_365` equals `exceedances(r.iloc[-365:], var_cornish_fisher(r.iloc[-365:], 0.99))`. Do not change `btc/validation.py`. Its backtests use log returns.
- [ ] Step 5: UI rows: "Bad day, 1 in 100 (past year)" and "Same, tail formula" with sub text "N day(s) worse". Rename "All-time high" to "Highest daily close". Remove the row "Size for 40% volatility, share of capital" from the public page.
- [ ] Step 6: Rewrite the analyst risk sentence to give both numbers.
- [ ] Step 7: Tests pass. Commit `fix: show tail risk as price falls with both methods`.

### Task 3: Volatility per scenario

Problem: the Monte Carlo header shows one volatility (about 44%) for all cases. Bear runs at 1.25 times that.

Files: `btc/engine.py` (`by_name`), `web/app.js` (`renderMC`), `tests/test_engine.py`

Interfaces: `scenarios.summary[name].target_vol` (float) in `data.json`.

- [ ] Step 1: Assert in the engine test: `s["scenarios"]["by_name"]["bear"]["target_vol"] == pytest.approx(1.25 * s["scenarios"]["vol_anchor"])`.
- [ ] Step 2: Run, expect FAIL. Build `by_name` as `{**v["summary"], "target_vol": v["target_vol"]}`.
- [ ] Step 3: Header reads `S.summary[scenario].target_vol`.
- [ ] Step 4: Tests pass. Commit `fix: show volatility used by each scenario`.

### Task 4: Public page shows data age and no developer messages

Problem: visitors read "AI is off: no Claude API key found. Set ANTHROPIC_API_KEY" and "Use Update data". The header claims "auto-updates every 30 min". `api/config` returns 404 on GitHub Pages.

Files: `web/app.js` (`renderTape` line 316, `renderAI`, `startAutoUpdate`, `load`, `renderTop`), `web/styles.css`, `scripts/build_site.py`, `tests/test_build_site.py`

Interfaces: JS `buildAgeMin(generated, now)` returns whole minutes. `isStale(minutes)` is true above 120.

```js
const buildAgeMin = (generated, now = Date.now()) =>
  Math.floor((now - Date.parse(generated.replace(" UTC", "Z").replace(" ", "T"))) / 60000);
const isStale = (minutes) => minutes > 120;
```

- [ ] Step 1: Check with node: `buildAgeMin("2026-11-30 00:43 UTC", Date.parse("2026-11-30T08:55:00Z"))` returns `492`. `isStale(120)` is false, `isStale(121)` is true.
- [ ] Step 2: Fetch `config.json` first. Call `api/config` only when mode is not `static`. Decide the mode before the first render.
- [ ] Step 3: In static mode show no "Update data", no "API key", no fallback reason. In `renderAI` the `fallback_reason` block (`app.js:445-453`) runs in server mode only. The `note` line stays. Empty states read "No data yet. Check back later."
- [ ] Step 4: Test in `test_build_site.py`. Point `build_site.WEB` at `tmp_path`. Replace `build_site.web_export.write_payload` with a fake that writes a `data.json` passing `validate` (today's dates, price above 0, 4000 price rows, one scenario fan, `news.items`, `analysis` with `source` and `fallback_reason`). Run `build_site.main(30)`. Assert it returns 0 and the file has no `analysis.fallback_reason`. Implement in `build_site.main`: read the reason for the build log, remove the key, rewrite with `web_export._write_json`.
- [ ] Step 5: Replace the auto-update claim with "Built 8h ago". Red when age is over 120 minutes. Re-check every minute.
- [ ] Step 6: Tests pass. Commit `fix: show build age and hide developer messages`.

### Task 5: Builds run on time

Problem: GitHub did not run the schedule as written (see Verified state).

Files: `.github/workflows/btcsight.yml`, `README.md`

- [ ] Step 1: Keep `workflow_dispatch`. Document an external trigger in `README.md`: an external cron service or the owner's server calls `POST https://api.github.com/repos/nathanuel777-dev/btcsight/actions/workflows/btcsight.yml/dispatches` with body `{"ref":"main"}` every 30 minutes.
- [ ] Step 2: Owner action. The owner creates a fine-grained token for this one repo with Actions read and write, and stores it in the cron service. Never ask for the token in chat. Never commit it.
- [ ] Step 3: Verify over 24 hours: `gh run list --workflow btcsight.yml --limit 60`. Pass: at least 40 successful runs and page age under 120 minutes at three spot checks.

### Task 6: Text, news, mobile and metadata

Files: `web/app.js`, `web/index.html`, `web/styles.css`, `btc/news.py`, `btc/ai_analyst.py`, `btc/web_export.py`, `scripts/build_site.py`, `outputs/criteria.csv` (create)

6a. Ordinals. The page prints "63th". Lines 413 and about 600.

```js
const ordinal = (n) => {
  const t = n % 100;
  return n + (t >= 11 && t <= 13 ? "th" : { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
};
```

- [ ] Node check: 1, 2, 3, 4, 11, 12, 13, 21, 63, 101, 111 give 1st, 2nd, 3rd, 4th, 11th, 12th, 13th, 21st, 63rd, 101st, 111th. Use it in both places.

6b. `ai_analyst.py:170` always says exchange balances "keep rising".

- [ ] Pick the sentence by the sign of `payload["participants"]["groups"]["exchanges"]["chg30_share_of_supply"]`. Negative: "Whether exchange balances keep falling (accumulation) or turn up (selling pressure)." Zero or positive keeps the current sentence. No on-chain data means no sentence. Add one test per case in `test_ai_analyst.py`. Task 11 removes this sentence later.

6c. News tags match inside words ("prohibits" gives ETF flows, "Urban" gives Regulation).

- [ ] Add to `tests/test_fixes.py`, run, expect FAIL:

```python
@pytest.mark.parametrize("title,topic", [
    ("Law prohibits public funds from buying", "ETF flows"),
    ("Urban mobility firm raises cash", "Regulation"),
    ("A new strategy for retirement savers", "Corporate treasuries"),
    ("Tech stock futures slide before the open", "Leverage and liquidations"),
])
def test_news_tags_skip_lookalikes(title, topic):
    assert topic not in news.tag({"title": title, "link": "x"})["topics"]


@pytest.mark.parametrize("title,topic", [
    ("IBIT sees record inflows", "ETF flows"),
    ("China bans bitcoin mining again", "Regulation"),
    ("New bill targets stablecoins", "Regulation"),
    ("Strategy buys 1,000 more bitcoin", "Corporate treasuries"),
    ("Michael Saylor hints at another purchase", "Corporate treasuries"),
    ("Bitcoin futures open interest jumps", "Leverage and liquidations"),
    ("Over $500M liquidated as bitcoin slides", "Leverage and liquidations"),
])
def test_news_tags_keep_real_matches(title, topic):
    assert topic in news.tag({"title": title, "link": "x"})["topics"]
```

- [ ] Replace four patterns in `TOPICS`:

```python
# ETF flows
r"\betfs?\b|blackrock|\bibit\b|fidelity|grayscale|spot fund|\binflows?\b|\boutflows?\b"
# Regulation
r"\bsec\b|\bregulat|lawsuit|congress|senate|\bbill\b|stablecoin law|\bcftc\b|\bban(s|ned|ning)?\b"
# Corporate treasuries
r"\bmicrostrategy\b|\bsaylor\b|\bmstr\b|\bstrategy(['’]s)? (buys?|bought|purchase|adds?|bitcoin|btc|stock|shares)|treasury compan|corporate (bitcoin|treasur)|bitcoin.{0,30}balance sheet"
# Leverage and liquidations
r"liquidat|\bleverag|open interest|funding rate|(bitcoin|btc|crypto) (futures|options)|options expir"
```

6d. Junk titles (a Yahoo title ended in Persian text) and off-topic stories (XRP, credit cards).

- [ ] Add `news.is_clean_title(title: str) -> bool`: false when any letter has `ord(c) >= 0x250`. Tests: "Bitcoin falls ادامه" false, "Société Générale buys bitcoin" true.
- [ ] In `relevant`, drop a title that names `xrp|ripple|solana|ethereum|credit card` and does not name `bitcoin|btc`. Test "XRP price jumps" false, "Bitcoin and XRP slide" true.

6e. Mobile at 375px: page is 433px wide, 27 of 27 buttons are under 40px, smallest text 9.2px.

- [ ] In the `max-width: 760px` block, wrap the header and chart toolbar, set button `min-height: 44px`, set smallest text to 12px.
- [ ] Verify in a 375px browser: `document.documentElement.scrollWidth <= 375`, no button under 44px tall, no computed font under 12px.

6f. Contrast.
- [ ] Change `--dim` from `#5c6674` (3.32:1 on panel) to `#7d8794` (5.31:1).

6g. Labels.
- [ ] Every non-live value says "Daily close, <date>". Live Binance values say "Live".
- [ ] Create `outputs/criteria.csv` by copying the table at `outputs/REPORT.md` lines 16 to 21 (columns `strategy,a_shift_p,b_boot_lo,c_dd,d_30bps,e_3of4`). Do not rerun the backtest. Add `web_export.failed_counts(path: Path) -> dict[str, int]` (count of False per strategy) and put `failed` on each strategy in the payload. Test against the real file: S1 gives 3, S2 gives 4, S3 gives 4.
- [ ] Chip reads "Failed 3 of 5". Show it beside any "extra return" number.

6h. Metadata.
- [ ] Add meta description, Open Graph title, description and image, and one `h1` (the brand). `build_site.py` draws a 1200x630 `web/og.png` with matplotlib: price, date, "0 of 3 rules passed". Add `web/og.png` to `.gitignore`. Use an absolute image URL.
- [ ] All tests pass. Commit per sub-item.

Phase 1 gate: all tests pass, the 375px check passes, owner sees screenshots. Report and stop.

---

# Phase 2: Cycle valuation (realized price, MVRV, MVRV Z-score, CVDD)

## Facts you need before coding

Definitions:
- MVRV Z-score = (market cap - realized cap) / standard deviation of market cap from the first priced day to that day. Past only.
- CVDD (Willy Woo, 2019-04-09) = sum(coin days destroyed x price) / (market age in days x 6,000,000). The author calls the 6,000,000 an arbitrary chart calibration and says the metric is not guaranteed to work in future cycles.

Source: Bitview public API, `https://bitview.space/api/series/<name>/day1`. No key. Data licence CC BY 4.0, commercial use allowed with credit (terms page dated 2026-11-23, https://bitview.space/terms/). No uptime promise. Series and values change without notice. No published rate limit, heavy use should run its own server (open source, needs a Bitcoin Core node and about 290 GiB for Bitview).

Response: `{"version", "index": "day1", "type", "start", "end", "data": [...]}`. Position 0 is 2009-01-01. The last item is the unfinished day.

Values for 2026-11-29 (percentile = rank among all readings since the first priced days):

| Reading | Value | 7 days earlier | Percentile |
|---|---|---|---|
| Price (Bitview close) | 59,191 | | |
| Realized price | 52,969 | | |
| CVDD | 48,957 | | |
| MVRV | 1.117 | 1.147 | about 16.7 |
| MVRV Z-score | 0.201 | 0.252 | about 17.5 |
| Price / CVDD | 1.209 | 1.249 | about 1.7 |

Cross-checks done on 2026-11-30:
- Native `mvrv_z` equals a recompute from `market_cap` and `realized_cap` (largest gap 0.000 since 2015-09-17).
- CVDD recomputed with daily close differs from native by at most 1.05% since 2015-09-17.
- Native CVDD 48,530 on 2026-11-02 against 48,571 on CoinGlass.

What the history looks like (descriptive only, not a test):

| MVRV Z by halving cycle | 2012 | 2016 | 2020 | 2024 so far |
|---|---|---|---|---|
| Highest | 10.5 | 9.71 | 7.16 | 3.36 |
| Lowest | -0.59 | -0.48 | -0.36 | 0.17 |
| Days above 7 | 25 | 14 | 2 | 0 |

| Lowest daily close / CVDD | Ratio | Date |
|---|---|---|
| 2012-01 to 2016-07 | 1.14 | 2015-01-14 |
| 2016-07 to 2019-04 | 1.10 | 2018-12-14 |
| 2019-04 to 2020-05 | 1.22 | 2020-03-16 |
| 2020-05 to 2024-04 | 1.04 | 2022-11-21 |
| 2024-04 to now | 1.21 | 2026-11-20 |

Three consequences:
1. Do not draw fixed "red zone 7" or "green zone" lines. The 2024 cycle never reached 7. Show percentiles against own history.
2. CVDD has no daily close below it since 2012, but the constant was chosen in 2019 with that history visible. Only the periods after 2019-04-09 are out of sample, and that is a handful of lows.
3. The three readings are mostly one signal. Rank correlation 2015-09-17 to 2025-10-24: MVRV with MVRV Z 0.995, MVRV with price/CVDD 0.906, MVRV Z with price/CVDD 0.929. MVRV already failed the signal test (H1: NONE). Never present "3 of 3 agree" and never build a combined score.

### Task 7: Data and maths modules

Files:
- Create: `btc/valuation.py`, `btc/bitview.py`, `tests/test_valuation.py`

Interfaces:
- Consumes: `participants.percentile_ranks`, `data.drop_incomplete_day`, `data.check_fresh`, `data.DATA_DIR`.
- Produces: `valuation.mvrv_z(market_cap, realized_cap)`, `valuation.cvdd(cdd, price)`, `valuation.readings(raw)`, `valuation.latest(frame)`, `bitview.parse_series(payload)`, `bitview.load_bitview(refresh, get)`, `bitview.SOURCE`.

The code below passed on a copy of `a9a2c31` on 2026-11-30. The loader has not run against the live API from Python.

- [ ] Step 1: Create `tests/test_valuation.py`.

```python
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import bitview, data, valuation as val  # noqa: E402


def raw_frame(end=None, n=1500):
    """Synthetic frame with the Bitview columns. Tests only."""
    end = end or "2026-01-01"
    idx = pd.date_range(end=end, periods=n, freq="D", name="date")
    rng = np.random.default_rng(1)
    price = 500 * np.exp(np.cumsum(rng.normal(0.001, 0.03, n)))
    supply = 13e6 + np.arange(n) * 900.0
    cdd = rng.uniform(1e6, 2e7, n)
    mc = price * supply
    rc = mc / (1.5 + 0.5 * np.sin(np.arange(n) / 100))
    df = pd.DataFrame({"price_close": price, "market_cap": mc, "realized_cap": rc,
                       "realized_price": rc / supply, "mvrv": mc / rc,
                       "coindays_destroyed_cumulative": np.cumsum(cdd)}, index=idx)
    df["mvrv_z"] = val.mvrv_z(df["market_cap"], df["realized_cap"])
    df["cvdd"] = val.cvdd(pd.Series(cdd, index=idx), df["price_close"])
    return df


def test_mvrv_z_formula():
    idx = pd.date_range("2020-01-01", periods=3)
    z = val.mvrv_z(pd.Series([100.0, 200.0, 300.0], idx), pd.Series([50.0, 100.0, 150.0], idx))
    assert np.isnan(z.iloc[0])
    assert z.iloc[1] == pytest.approx(2.0)
    assert z.iloc[2] == pytest.approx(150 / np.std([100, 200, 300]))


def test_mvrv_z_ignores_unpriced_days():
    idx = pd.date_range("2010-08-14", periods=4)
    z = val.mvrv_z(pd.Series([0.0, 0.0, 100.0, 200.0], idx), pd.Series([0.0, 0.0, 50.0, 100.0], idx))
    assert z.iloc[3] == pytest.approx(2.0)


def test_cvdd_formula():
    idx = pd.date_range("2009-01-03", periods=2)
    out = val.cvdd(pd.Series([6e6, 6e6], idx), pd.Series([2.0, 4.0], idx))
    assert list(out) == pytest.approx([2.0, 3.0])


def test_valuation_has_no_lookahead():
    raw = raw_frame()
    base = val.readings(raw)
    shocked = raw.copy()
    k = 1000
    shocked.iloc[k:] *= 3.0
    pd.testing.assert_frame_equal(base.iloc[:k], val.readings(shocked).iloc[:k])
    for fn, a, b in ((val.mvrv_z, "market_cap", "realized_cap"), (val.cvdd, "market_cap", "price_close")):
        pd.testing.assert_series_equal(fn(raw[a], raw[b]).iloc[:k], fn(shocked[a], shocked[b]).iloc[:k])


def test_latest_has_three_cards():
    out = val.latest(val.readings(raw_frame()))
    assert set(out["cards"]) == {"mvrv", "mvrv_z", "price_cvdd"}
    assert all(0 <= c["pct"] <= 1 for c in out["cards"].values())


def test_parse_series_maps_positions_to_dates():
    s = bitview.parse_series({"index": "day1", "start": 0, "data": [None, 1.0, 2.0]})
    assert s.index[0] == pd.Timestamp("2009-01-01") and s.index[-1] == pd.Timestamp("2009-01-03")
    assert np.isnan(s.iloc[0]) and s.iloc[2] == 2.0
    with pytest.raises(ValueError, match="day1"):
        bitview.parse_series({"index": "week1", "start": 0, "data": []})


def fake_api(df):
    def get(url):
        name = url.split("/")[-2]
        pad = (df.index[0] - bitview.EPOCH).days
        return {"index": "day1", "start": pad, "data": df[name].where(df[name].notna(), None).tolist()}
    return get


def test_load_drops_current_day_and_caches(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    df = raw_frame(end=today, n=4200)
    out = bitview.load_bitview(refresh=True, get=fake_api(df))
    assert out.index[-1] == today - pd.Timedelta(days=1)
    assert (tmp_path / bitview.CACHE).exists()


def test_load_rejects_series_that_disagree(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    df = raw_frame(end=today, n=4200)
    df["cvdd"] *= 1.05
    with pytest.raises(RuntimeError, match="cvdd"):
        bitview.load_bitview(refresh=True, get=fake_api(df))
    assert not (tmp_path / bitview.CACHE).exists()
```

- [ ] Step 2: Run `python3 -m pytest -q tests/test_valuation.py`. Expected: import error.
- [ ] Step 3: Create `btc/valuation.py`.

```python
"""Cycle valuation readings: realized price, MVRV, MVRV Z-score and CVDD.

Every value on day t uses data up to day t only. `readings` returns each value on its own
date; shift by one day before testing it against returns (see participants.known).
"""
from __future__ import annotations

import pandas as pd

from .participants import percentile_ranks

CVDD_GENESIS = pd.Timestamp("2009-01-03")
CVDD_CALIBRATION = 6_000_000  # Willy Woo's own chart calibration, chosen in 2019
RANKED = ("mvrv", "mvrv_z", "price_cvdd")


def mvrv_z(market_cap: pd.Series, realized_cap: pd.Series) -> pd.Series:
    """(market cap - realized cap) / population std of all priced market caps so far."""
    mc = market_cap.where(market_cap > 0)
    std = mc.expanding(min_periods=2).std(ddof=0)
    return (mc - realized_cap) / std.where(std > 0)


def cvdd(cdd: pd.Series, price: pd.Series) -> pd.Series:
    """sum(daily coin days destroyed x price) / (market age in days x 6,000,000)."""
    value = (cdd * price).fillna(0.0).cumsum()
    age = (cdd.index - CVDD_GENESIS).days + 1
    return (value / (age * CVDD_CALIBRATION)).where(age > 0)


def readings(raw: pd.DataFrame) -> pd.DataFrame:
    """Valuation readings plus expanding percentiles (past data only, minimum 365 days)."""
    out = pd.DataFrame(index=raw.index)
    out["price"] = raw["price_close"].where(raw["price_close"] > 0)
    out["realized_price"] = raw["realized_price"]
    out["mvrv"] = raw["mvrv"]
    out["mvrv_z"] = raw["mvrv_z"]
    out["cvdd"] = raw["cvdd"].where(raw["cvdd"] > 0)
    out["price_cvdd"] = out["price"] / out["cvdd"]
    ranks = percentile_ranks(out[list(RANKED)])
    for name in RANKED:
        out[f"{name}_pct"] = ranks[name]
    return out


def latest(frame: pd.DataFrame) -> dict:
    """Newest complete reading, with the change from seven days earlier."""
    f = frame.dropna(subset=list(RANKED))
    last, prev = f.iloc[-1], f.iloc[-8]
    cards = {n: {"value": float(last[n]), "chg7d": float(last[n] - prev[n]),
                 "pct": float(last[f"{n}_pct"])} for n in RANKED}
    return {"asof": f.index[-1], "price": float(last["price"]), "cvdd": float(last["cvdd"]),
            "realized_price": float(last["realized_price"]), "cards": cards}
```

- [ ] Step 4: Create `btc/bitview.py`.

```python
"""Daily on-chain series from the public Bitview API (https://bitview.space).

Data licence: CC BY 4.0. Any page that shows it must credit "Bitview (bitview.space)",
name the licence, link both, and say that values are derived from it.
Terms: no uptime promise, series and values can change without notice.
"""
from __future__ import annotations

import json
import urllib.request

import pandas as pd

from . import data
from .valuation import cvdd, mvrv_z

BASE = "https://bitview.space"
EPOCH = pd.Timestamp("2009-01-01")  # position 0 of the day1 index
SERIES = ("price_close", "market_cap", "realized_cap", "realized_price", "mvrv",
          "mvrv_z", "cvdd", "coindays_destroyed_cumulative")
CACHE = "bitview_btc.csv"
SOURCE = "Bitview (bitview.space), CC BY 4.0"


def _http_get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "btc-risk-lab"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def parse_series(payload: dict) -> pd.Series:
    if payload.get("index") != "day1":
        raise ValueError(f"expected a day1 series, got {payload.get('index')!r}")
    values = payload["data"]
    first = EPOCH + pd.Timedelta(days=payload["start"])
    idx = pd.date_range(first, periods=len(values), freq="D", name="date")
    return pd.Series(pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(), index=idx)


def validate(df: pd.DataFrame, since: str = "2015-09-17") -> None:
    """Reject a download whose own series disagree with a local recompute."""
    d = df.loc[since:]
    if d[list(SERIES)].isna().any().any():
        raise RuntimeError("missing values after " + since)
    z = mvrv_z(df["market_cap"], df["realized_cap"]).loc[since:]
    if (z - d["mvrv_z"]).abs().max() > 0.01:
        raise RuntimeError("mvrv_z differs from the local recompute by more than 0.01")
    daily = df["coindays_destroyed_cumulative"].diff()
    daily.iloc[0] = df["coindays_destroyed_cumulative"].iloc[0]
    local = cvdd(daily, df["price_close"]).loc[since:]
    # daily close instead of per-block price: largest gap seen on 2026-11-30 was 1.05%
    if (local / d["cvdd"] - 1).abs().max() > 0.02:
        raise RuntimeError("cvdd differs from the local recompute by more than 2%")


def load_bitview(refresh: bool = False, get=_http_get) -> pd.DataFrame:
    """Cached daily frame, one column per series. The unfinished UTC day is dropped."""
    data.DATA_DIR.mkdir(exist_ok=True)
    path = data.DATA_DIR / CACHE
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    cols = {name: parse_series(get(f"{BASE}/api/series/{name}/day1")) for name in SERIES}
    df = data.drop_incomplete_day(pd.DataFrame(cols))
    data.check_fresh(df, max_lag_days=2)
    validate(df)
    df.to_csv(path)
    return df
```

- [ ] Step 5: Run the file's tests. Expected: 8 passed. Run all tests.
- [ ] Step 6: Live check: `python3 -c "from btc import bitview, valuation as v; print(v.latest(v.readings(bitview.load_bitview(refresh=True))))"`. For 2026-11-29 compare with the table above (values within 1%). If validation fails or the request is refused, report to the owner. Do not loosen tolerances.
- [ ] Step 7: Commit `feat: add Bitview loader and valuation readings`.

### Task 8: Put valuation into the engine and the payload

Files: `btc/bitview.py`, `btc/engine.py`, `btc/web_export.py`, `scripts/build_site.py`, `outputs/DATA_MANIFEST_BITVIEW.md` (generated), tests

Interfaces:
- Produces: `bitview.load_with_fallback(refresh: bool, get=_http_get) -> tuple[pd.DataFrame, bool]` (frame, stale). If the cache ends yesterday (UTC) or later, return it without a network call. Otherwise call `load_bitview(refresh=True, get=get)`. On failure return the cache with `stale=True`, or raise when no cache exists.
- Produces in `data.json`: `valuation = {"asof", "stale", "price", "cvdd", "realized_price", "cards": {name: {"value","chg7d","pct"}}, "series": {"dates","mvrv_z"}}` or `{"error": str}`, and `market.cvdd` aligned to `market.dates`.

- [ ] Step 1: Tests in `test_valuation.py`: (a) cache ends yesterday: no network call. (b) cache older and `get` raises: returns the cache with `stale=True`. (c) no cache and `get` raises: raises.
- [ ] Step 2: Tests in `test_web_export.py`: monkeypatch the loader with `raw_frame` on the test index, assert `set(d["valuation"]["cards"]) == {"mvrv","mvrv_z","price_cvdd"}` and `len(d["market"]["cvdd"]) == n`. Second case: loader raises, assert `d["valuation"]["error"]` exists and `d["now"]["price"]` is still set. Existing web and engine tests must monkeypatch the loader so tests never touch the network.
- [ ] Step 3: Implement. Fetch at most once per new daily close. Wrap in `try` like the participant block in `engine.snapshot`.
- [ ] Step 4: Append `bitview.SOURCE` to `meta.sources` when data loaded. `build_site.validate` must not reject a build for a valuation error.
- [ ] Step 5: Write the manifest like `scripts/phase6_participants.py::write_manifest`: source, series names, series `version` values, first and last date, rows, SHA256.
- [ ] Step 6: Tests pass. Commit `feat: publish valuation data`.

### Task 9: "Cycle valuation" view

Files: `web/index.html`, `web/app.js`, `web/live.js`, `web/styles.css`, `btc/scenarios.py` (wording), `btc/ai_analyst.py`

Interfaces: Consumes the payload from Task 8 and `ordinal` from Task 6. Produces JS `pctLabel(p)`: `null` gives "n/a", a share from 0 to 1 gives `ordinal(Math.round(p * 100))`.

- [ ] Step 1: Chart overlay. Add button `data-ind="cvdd"` beside "Realized". In `live.js` add `LIVE.cvdd` (color `--cyan`) and `show.cvdd`. Generalize `realizedFor(bars)` to `overlayFor(bars, key)` reading `D.market[key]`. Daily and weekly only. Add CVDD to the SVG fallback chart. Extend the price help text with the CVDD definition.
- [ ] Step 2: New panel "Cycle valuation". Three cards: MVRV, MVRV Z-score, Price / CVDD. Each card: value, 7 day change, percentile bar, "Nth percentile since 2010", result chip.
- [ ] Step 3: Below the cards, an MVRV Z line chart (log price stays on the main chart) with one reference line at 0.
- [ ] Step 4: Fixed copy above the cards: "These three readings move together (rank correlation 0.91 to 0.995, 2015 to 2025). Read them as one view." Chip before Task 10: "Not tested". Help text adds: "CVDD uses a constant its author picked in 2019. Past lows near it are not evidence for the next one."
- [ ] Step 5: Empty states. Percentile null shows "n/a". Error shows "Valuation data unavailable". Stale shows "Cached, data to <date>". Node check: `pctLabel(null)` is "n/a", `pctLabel(0)` is "0th", `pctLabel(0.167)` is "17th".
- [ ] Step 6: Credit under the panel and in the footer: "Data: Bitview (bitview.space), CC BY 4.0. Percentiles computed by us." with links to https://bitview.space and https://creativecommons.org/licenses/by/4.0/.
- [ ] Step 7: In `scenarios.fundamental_overlay`, replace "cheaper than usual" and "richer than usual" with "below its long-run median" and "above its long-run median". Add one valuation sentence to `rule_based` and one line to `build_brief`, both saying the readings are untested.
- [ ] Step 8: `grep -rniE "buy zone|sell zone|undervalued|overvalued|cheaper|richer|top signal|bottom signal" web btc` returns nothing.
- [ ] Step 9: Check desktop and 375px in a browser. Tests pass. Commit `feat: cycle valuation view`.

### Task 10: Pre-register, then test MVRV Z and CVDD

Order matters. Commit the spec before any forward-return number exists.

Files: `docs/BACKTEST_SPEC.md`, `outputs/TRIAL_LOG.md`, `scripts/phase7_valuation.py`, `outputs/VALUATION.md`, `outputs/valuation_tests.csv`, `docs/PLAN.md`, `btc/web_export.py`

- [ ] Step 1: Append to `docs/BACKTEST_SPEC.md`:

```markdown
## 11. Valuation readings (added <date>, written before any forward-return statistic for these readings)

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
```

- [ ] Step 2: Add to `outputs/TRIAL_LOG.md`: "2026-11-30: Before section 11 was written, the author of the upgrade brief viewed current values, cycle highs and lows of MVRV Z, lows of price/CVDD, and rank correlations among MVRV, MVRV Z and price/CVDD. No forward-return statistic was computed." Add the four new tests with their date.
- [ ] Step 3: Commit `docs: pre-register valuation tests`.
- [ ] Step 4: Write `scripts/phase7_valuation.py` modelled on `scripts/phase6_participants.py`. Take `readings(raw)[["mvrv_z", "price_cvdd"]]`, shift by one day with `participants.known`, align to `data.load_btc()["Close"].index` with `participants.align`, then call `validation.score_information(signal.loc[:end], close.loc[:end], start, end, horizon=h)`. The score is the raw reading, as in section 10, not its percentile. Verdict function: `verdict(ci_hi, rho, p, n_tests=18)`, same logic as phase 6. Add a unit test for it.
- [ ] Step 5: Run once. Write report and CSV. Report whatever comes out. NONE is a valid result. Never rerun with other settings.
- [ ] Step 6: Show verdict chips from `valuation_tests.csv` on the cards and add two rows to the evidence table. Update the "N of M tests informative" sentence.
- [ ] Step 7: Tick a new Phase 7 block in `docs/PLAN.md`. Commit `feat: valuation information test`.

Phase 2 gate: tests pass, credit visible, no banned words, report written. Stop and show the owner.

---

# Phase 3: Make it safe to sell

### Task 11: Move remaining on-chain data off CoinMetrics (needs D2)

CoinMetrics community data is CC BY-NC 4.0, which bars commercial use without a separate agreement.

| Used now | Bitview series | Note |
|---|---|---|
| PriceUSD | `price_close` | see Task 12 |
| CapMrktCurUSD | `market_cap` | |
| CapMVRVCur | `mvrv` | |
| SplyCur | `circulating_supply` | |
| IssTotNtv | daily difference of `subsidy_cumulative` | claimed subsidy |
| FeeTotNtv | daily difference of `fees_cumulative` | |
| HashRate | `hashrate` | hashes per second, CoinMetrics used TH/s, different smoothing |
| AdrBalCnt | `funded_address_count` | definition check needed |
| AdrActCnt | `active_address_count_sum_24h` | sum of per-block counts, not unique daily addresses |
| SplyExNtv, FlowInExNtv, FlowOutExNtv | none | needs address labels |

- [ ] Remove the exchange group, signal E1 from the live panel, and the "Exchange flows" tilt. Say why on screen. Places to change: `btc/participants.py` (`descriptive`, `state`), `btc/scenarios.py` (`fundamental_overlay`), `btc/web_export.py` (groups and series), `btc/ai_analyst.py` (`rule_based` sentences), `web/app.js` (`GROUPS`).
- [ ] Update the tests that expect it: `tests/test_engine.py` (4 overlay components become 3), `tests/test_scenarios.py:82-90` (miner stress moves from index 3 to 2), `tests/test_participants.py:73-88`, `tests/test_web_export.py` (group names), `tests/test_ai_analyst.py`.
- [ ] Removing the tilt changes a model assumption. Record it in `outputs/TRIAL_LOG.md`.
- [ ] N1 changes meaning. Drop it from the live panel, or register the new definition as a new test in the spec first.
- [ ] Keep Phase 6 files as a dated research record produced with CoinMetrics data. Owner checks whether publishing those derived results in a paid product is allowed.
- [ ] Re-running tests on new data is a new trial: spec first, then log, then run.

### Task 12: Price, chart, news, wording (needs D3, D4, D5)

| Source | Problem | Action |
|---|---|---|
| Yahoo via yfinance | personal use | licensed vendor, or Bitview close for display |
| Binance REST and websocket | FAQ bars charging for or profiting from its market data | written permission, another vendor, or remove |
| Google News RSS | non-commercial | remove |
| Publisher RSS feeds | terms differ | check each, remove those that refuse |
| CoinGecko fallback in `live.js` | not checked | check terms or remove |
| CoinMetrics and Binance price fallbacks in `btc/data.py` | same limits as above | keep a fallback chain, from licensed sources only, and update `test_price_fallback_chain` |

Bitview price against the current Yahoo series, 2014-09-17 to 2026-11-28:
- Median gap 0.29%, 99th percentile 3.7%, largest 23% (2017-05-27). 24 days over 5%, all between 2015 and 2021.
- Last 365 days: median 0.20%, 99th percentile 1.15%, largest 2.0%.
- Same day 2026-11-28: 30 day volatility 45.9% against 46.3%, VaR 95 3.61% against 3.54% (log), 200 day average 71,705 against 71,660.
- The side of the 200 day average differs on 11 of 4,257 days.

So: never swap the price series under the published backtests. If D3 picks Bitview, use it for current display only, label it "on-chain estimated close", and note that prices before block 340,000 come from third-party exchange records outside the CC BY licence.

- [ ] Make the price source a setting and show its name on screen.
- [ ] (D5) Remove `stance` from `SCHEMA`, the system prompt, `rule_based`, tests, and the UI. Replace with a conditions line: trend, volatility percentile, distance from highest close.
- [ ] Remove every "share of capital" figure unless the user types the inputs into a calculator.
- [ ] Add a LICENSE file after the owner decides which parts stay open. Paid code goes in a private repo.

Rule context: OJK POJK 6/2026 (effective 2026-06-04, from a secondary summary) says recommendations that include digital assets need OJK-recognised certification. The owner reads the original or asks a lawyer before launch.

### Task 13: Name (needs D1)

Proposed: Plumbline, "Bitcoin, measured. Not predicted." A plumb line is the weighted string a builder uses to check what is straight. Weakness: less familiar in Indonesia, so it needs the tagline. Alternatives: Ballast (a risk and compliance software already uses the name), Null Desk (not searched, narrow audience). Avoid "BTC" plus a generic word, "Bloomberg" in any branding, and "Proof".

- [ ] Owner checks domain, X and Instagram handles, and DJKI (PDKI) classes 9, 36, 42. None checked yet.
- [ ] Owner confirms the tagline fits the `CLAUDE.md` rule against claims of prediction.
- [ ] After approval, replace the brand in `index.html` (title, header, favicon), `app.js` (`document.title`), docstrings, workflow name, README. Test: `grep -rni btcsight web scripts .github` returns only repo URLs.

---

# Phase 4: Professional design

### Task 14: Layout

Files: `web/index.html`, `web/app.js`, `web/styles.css`. Write a short design plan and show one mockup before coding.

Problem: ten panels carry equal weight, so a visitor does not know where to start. Keep the visual style. Change the order of information.

Structure:
1. Header: logo, price, data age, WIB / UTC toggle.
2. Tabs: Overview, Risk, On-chain, Scenarios, Evidence, News. "Cycle valuation" lives under On-chain, with its three numbers summarised on Overview.
3. Overview, top to bottom: "What changed since yesterday" in 3 lines, 4 large numbers (price, distance from high, volatility percentile, price against realized price), then the chart.

Rules:
- Every number shows value, 7 day change, percentile.
- Amber for brand and buttons. Green and red for direction only. Blue for model output.
- No scrolling box inside a panel. Use "See all".
- Remove the running news ticker.
- Risk score shows its 3 components.
- Test results table in plain words.
- Mobile: overview first, tables become cards, bottom tab bar.
- No purple gradients, emoji, glass effects, "AI-powered" labels, invented testimonials or user counts.
- Real screenshots, own domain, brand logo, share image with today's chart.

Acceptance: 375px and 1440px checks pass, contrast 4.5:1 or higher for text, buttons 44px or taller on mobile, every panel from today still reachable.

---

# Phase 5: Paid features (spec only)

A static site cannot lock content because `data.json` is public. Paid features need a backend with login, authorization, a database, payment webhooks, server-side secrets and a private repo. Confirm GitHub Pages commercial terms (not checked).

Build in this order. Write a plan per feature.

| # | Feature | Done when | Effort | Tier |
|---|---|---|---|---|
| 1 | My Position: BTC amount, buy price, DCA plan | shows bad-day loss in IDR and odds of a 30% fall per scenario, inputs stay in the browser, licensed USD/IDR source | M | Free basic, Pro history |
| 2 | Telegram and email alerts | fires once on: close crosses realized price or 200 day average, price within 10% of CVDD, volatility percentile jump, drawdown level | M | Pro |
| 3 | 07:00 WIB brief with PDF | sent daily with 3 key changes and related news, same wording rules | S | Pro |
| 4 | Evidence Lab: user's rule, tested | uses `btc/backtest.py` and `btc/stats.py`, costs, fill delay, shift null, bootstrap, twin benchmark, trial counter, holdout excluded, output shows how likely the result is luck. Main differentiator. Build after paying users exist | L | Pro |
| 5 | Scenario sliders | drift and volatility inputs, assumptions on screen | S to M | Pro |
| 6 | DCA history simulator | best, median, worst result by start date | S | Free |
| 7 | BTC/IDR view and local premium | licensed local price source | S | Free |
| 8 | Funding, open interest, options volatility, ETF flows | licence bought first | later | Pro |

Do not build: price targets, AI buy signals, a generic chatbot, altcoins. Sell honest testing, personal risk control and saved time. Do not sell signals.

---

# Owner checklist (not code)

Before charging:
- [ ] Written answers on data use: price vendor, Binance if kept, news publishers, CoinMetrics if any part stays.
- [ ] Save a copy of the Bitview terms and set a monthly check.
- [ ] Payment: Paddle's rules bar investment advice and trading signals. Polar lists crypto products and regulated services as not accepted (Indonesia is on its payout list). Describe the product as analytics software and get written approval before adding checkout. Terms read 2026-11-29.
- [ ] Legal check on POJK 6/2026.

Pricing proposal:

| Tier | Price | Includes |
|---|---|---|
| Free | Rp0 | daily dashboard, DCA simulator, Evidence page |
| Founding (first 20, with feedback) | Rp59,000 a month | Pro features |
| Pro | Rp99,000 a month or Rp899,000 a year | My Position, alerts, brief, scenarios |
| Global | $9 a month | Pro |

100 Pro monthly users give Rp9.9M gross, before payment fees, data, server and tax. Price the data licences first, because they decide the margin. These prices are a hypothesis to test. Competitor prices from search snippets on 2026-11-29, re-check: Bitbo free tier with alerts, Newhedge Pro $10 a month, CryptoQuant $29 on annual billing, Bitcoin Magazine Pro $29 on annual billing (another page showed $24), Glassnode $99 monthly or $49 on annual billing.

Marketing:
- Position: "The Bitcoin dashboard that shows which signals failed." First audience: people who buy Bitcoin on a schedule, hold a position that worries them, and distrust influencers.
- Landing page: headline "Know your downside before the market shows you.", real screenshot, 3 facts (tested, failures shown, computed for your position once feature 1 ships), price, FAQ "Buy signals? No."
- Hooks: 0 of 3 rules passed on 2015 to 2025. 14 on-chain tests, 0 informative, 3 weak. Our 2020 table said -16%, the real fall was -77% (post after the fix). What a bad day on 0.05 BTC means in rupiah. What a risk score near 87 says and does not say. MVRV, MVRV Z and CVDD mostly tell you the same thing.
- Channels: X 4 posts a week (one chart, one finding). TikTok and Reels in Indonesian, 30 to 45 seconds, myth against data, twice a week. Weekly newsletter scoreboard: what changed, what failed. One Show HN and one Reddit launch about the method, after reading their promotion rules.
- No profit promises. Disclose affiliations. Educational content, no buy or sell calls.
- 90 day targets: 200 waitlist, 30 weekly active users, 10 paying.

Timeline:

| Weeks | Work |
|---|---|
| 1 | Tasks 1 to 6 |
| 2 | Tasks 7 to 10, vendor and payment emails, name checks |
| 3 to 4 | Tasks 11 to 14, domain |
| 5 to 6 | Landing page, waitlist, content |
| 7 to 10 | Backend, login, My Position, alerts |
| 11 to 13 | Sell Founding |

Week 13 gate: under 10 paying users means stop adding features and interview 10 users.

---

# Definition of done (Phase 1 and 2)

- [ ] `python3 -m pytest -q` passes.
- [ ] Live page: 2020 worst fall near -77%, both tail numbers shown, volatility changes with the scenario, no developer text, age badge works, no "63th".
- [ ] 375px: no sideways scroll, 44px buttons, 12px minimum text.
- [ ] Valuation panel matches Bitview within 1% on one spot date, with credit and links.
- [ ] Section 11 committed before the first valuation result, trial log updated.
- [ ] Banned-word grep is empty.
- [ ] Build succeeds in GitHub Actions and still publishes when Bitview is blocked.

# Not verified

- The Python Bitview loader against the live API (Task 7 step 6 covers it).
- The effect of Phase 3 data changes on scenario outputs.
- POJK 6/2026 original text, payment terms after 2026-11-29, competitor prices, trademark and domain availability, GitHub Pages commercial terms, a licensed USD/IDR or price vendor.
- The yfinance, Binance, Google News, payment and OJK points come from the 2026-11-29 review, mostly from search snippets. Open each link below before relying on it. This is not legal advice.

# References

- CVDD: https://woobull.com/experiments-on-cumulative-destruction/
- MVRV Z-score: https://docs.glassnode.com/guides-and-tutorials/metric-guides/mvrv/mvrv-z-score
- Bitview terms: https://bitview.space/terms/
- Bitview and Bitcoin Research Kit source: https://github.com/bitcoinresearchkit/brk
- CoinMetrics community data (CC BY-NC): https://github.com/coinmetrics/data and https://coinmetrics.io/?p=6495
- yfinance usage note: https://raw.githubusercontent.com/ranaroussi/yfinance/main/README.md
- Binance market data FAQ: https://www.binance.com/en-BH/support/faq/how-to-download-historical-market-data-on-binance-5810ae42176b4770b880ce1f14932262
- Google News terms: https://www.google.com/intl/en_us/terms_google_news.html
- OJK summary (TICMI): https://ticmi.co.id/berita/pojk-no-6-tahun-2026-wajib-sertifikasi-bagi-penasihat-investasi-finfluencer
- Paddle acceptable use: https://paddle.com/support/aup/
- Polar acceptable use: https://docs.polar.sh/merchant-of-record/acceptable-use
- Polar supported countries: https://polar.sh/docs/merchant-of-record/supported-countries.md
- Review document: https://claude.ai/artifact/5ftQmTi462HDikR3BKRiRR
