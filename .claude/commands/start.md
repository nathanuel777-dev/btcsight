---
description: Build btc-risk-lab from Phase 0 through the backtest report
---
Read CLAUDE.md, docs/PLAN.md, and docs/BACKTEST_SPEC.md in full before writing code.

Then execute Phase 0, Phase 1, Phase 2, and Phase 3 of docs/PLAN.md in order. Tick each checkbox in docs/PLAN.md as its gate passes.

Rules for this run:
- Use real data only in reported results. If data cannot be downloaded after the fallback, stop and tell me exactly what failed.
- Do not change the spec, parameters, or pass criteria after seeing results. Log any deviation in outputs/TRIAL_LOG.md.
- Run the holdout once, last.
- Stop only for a decision I must make or a blocking failure. Otherwise keep going.

Finish with outputs/REPORT.md and a short summary to me: the verdict per strategy, the single most important weakness, and what to fix next. If a strategy failed, say so plainly.

Extra instructions from me: $ARGUMENTS
