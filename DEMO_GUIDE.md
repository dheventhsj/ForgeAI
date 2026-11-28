# Demonstration guide

Both datasets are synthetic and were created specifically for this assignment. They are deliberately different: workforce policy uses three narrative handbook documents; marine procurement uses a CSV catalog and two narrative documents. The source generation prompts are next to each corpus.

Run both with `python scripts/run_demos.py`. The same `run_factory` code handles either brief. Generated evidence under `artifacts/workforce_policy/` and `artifacts/marine_procurement/` includes requirements, groundability, portable definition, the frozen generated set, per-case results, per-iteration log, scorecards, knowledge copy, agent bundle, source manifest, stage log, and quality report.

The current run artifacts contain 30 cases and score 1.0 (30/30) for each required demo, and the unseen greenhouse run contains 20 cases and scores 1.0 (20/20). All three reports record zero model calls and the remaining-failure list is empty. These percentages measure only deterministic lexical fact coverage, citation checks, and refusal rules, not semantic entailment or LLM quality.

Review the `quality_report.json` before presenting a demo. It identifies the deterministic provider, whether a real model ran, all remaining failures, and scoring limitations. Do not describe the deterministic excerpts as LLM output or the score as semantic accuracy.

