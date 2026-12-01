# Phase 4 design plan: Overview first

Goal: a visitor knows where to start. Today ten panels have equal weight. Keep the look (black, IBM Plex, amber, terminal density). Change the order of information.

## Structure

1. Header: logo, live price and 24h change, data age badge, WIB / UTC toggle.
2. Tabs: Overview, Risk, On-chain, Scenarios, Evidence, News. Every panel from today moves into one tab; nothing is dropped.
3. Overview, top to bottom:
   - "What changed since yesterday": three lines written from the numbers.
   - Four large numbers: price, distance from the highest close, 30-day volatility, price against realized price. Each shows value, 7 day change and percentile.
   - The price chart (live candles stay, same controls).
   - Right rail: analyst summary (stance plus the conditions line), cycle valuation in three numbers, top three headlines, test scoreboard. Each ends with "See all" into its tab.

## Where today's panels go

| Today | Tab |
|---|---|
| Price chart, quote | Overview |
| Analyst view | Overview (summary), full text on Overview "See all" |
| News and macro | News (ticker removed) |
| Who is doing what, Cycle valuation | On-chain |
| Monte Carlo, Cases and drivers | Scenarios |
| Risk, Halving cycles | Risk |
| What held up in testing | Evidence |

## Rules

- Amber for brand and buttons. Green and red for direction only. Blue for model output.
- No scrolling box inside a panel; long lists end with "See all".
- Risk score shows its three components.
- Test results in plain words.
- Phone: Overview first, tables become cards, bottom tab bar, 44px targets, 12px minimum text.
- No purple gradients, emoji, glass effects, "AI-powered" labels, invented testimonials or user counts.

## Acceptance

375px and 1440px checks pass, text contrast 4.5:1 or higher, buttons 44px or taller on phones, every panel from today reachable.

Mockup: `docs/mockups/phase4-overview.html` (static, numbers from the 29 Nov 2026 close).
