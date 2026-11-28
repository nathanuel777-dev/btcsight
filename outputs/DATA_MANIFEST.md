# Data manifest

- Source: Yahoo Finance (yfinance, BTC-USD)
- File: data/btc_usd_daily.csv
- First date: 2014-09-17
- Last date: 2026-10-28 (latest complete UTC day; the partial current day is dropped)
- Row count: 4425
- SHA256: `2510d094f0574cf4da42f8465d01bd3778f107f307af934136c7e29d33474979`
- Generated: 2026-10-29 16:25 UTC

## Checks

| Check | Result | Detail |
|---|---|---|
| First date is 2014-09-17 | PASS | 2014-09-17 |
| First close near 457 | PASS | 457.33 |
| Last date within 2 days of today (UTC) | PASS | 2026-10-28 vs today 2026-10-29 |
| No gap longer than 1 day | PASS | max gap 1 days |
| No zero or negative prices | PASS | min close 178.10 |
| Row count matches calendar days | PASS | 4425 rows vs 4425 calendar days |
| No duplicate dates | PASS | 0 duplicates |
