# Assignment requirements traceability

Status reflects the implementation and actual run evidence in this repository. “Partial” means a listed part is not yet implemented or a result has not yet been verified.

| PDF requirement | Implementation | Evidence / tests | Status |
|---|---|---|---|
| 1. Intake interviewer (max 5, structured requirements) | `forgeai/intake.py`, `forgeai/schemas.py`, `forgeai/cli.py` | `artifacts/*/requirements.json`; question-bound tests | Implemented with heuristic question selection and recorded assumptions |
| 2. Groundability guard | `forgeai/intake.py` | `artifacts/*/groundability.json`; unsupported and contradiction tests | Implemented with lexical evidence; semantic entailment not proven |
| 3. Dynamic definition and selective tools | `forgeai/generator.py`, `forgeai/tools.py`, `forgeai/runtime.py` | Definition artifacts; exact-four tool and CSV runtime tests | Implemented; calculator/date/weather/CSV are bounded; weather requires coordinates |
| 4. Generated evaluation set, at least 20 cases | `forgeai/evaluation.py` | 30 generated cases per required demo, 20 unseen; count and corpus-derived tests | Implemented; case mix adapts to corpus diversity |
| 5. Judge with deterministic checks | `forgeai/evaluation.py` | `evaluation_results.json`; negative judge tests | Implemented; avoids LLM position/self-preference bias, but cannot prove semantic correctness |
| 6. Failure classification and targeted loop, max 3 | `forgeai/orchestrator.py` | `iteration_log.json`, `scorecards.json`; max-bound schema test | Implemented; patches retrieval parameters and rolls back non-improvements |
| 7. Honest quality report | `forgeai/orchestrator.py` | `quality_report.json` records provider, calls, usage, failures, score method | Implemented |
| 8. Generic runnable agent | `forgeai/runtime.py`, `forgeai/cli.py`, `forgeai/api.py` | API build/export/chat round trip; `agent_bundle.zip` artifacts | Implemented; deterministic excerpts by default; optional Ollama adapter not run on host |
| 9. Two end-to-end demos | `demos/`, `artifacts/`, `scripts/run_demos.py` | Actual 30-case runs, case results, definitions, logs, scorecards, bundles | Implemented and executed; synthetic data |
| Additional unseen-domain run | `demos/unseen_greenhouse/`, `artifacts/unseen_greenhouse/` | Actual 20-case run and scorecard | Implemented and executed |
| Recommended API, UI, deployment, CI | FastAPI stateless Vercel endpoints, responsive browser UI, local Streamlit, Docker, Actions | 33 tests include Vercel upload/build/chat; Vercel config; docs; local UI | Vercel deployment configured and pushed; hosted URL not verified because this Windows sandbox blocks Vercel CLI hard-link creation; Docker unverified |

Optional stretch status: local Ollama adapter and Streamlit interface are implemented; real-model use is unverified. Prompt tournament, token/latency budget and document-change regression mode are not implemented. The UI includes a requirements review checkpoint. The three-iteration cap is implemented but is not a token budget.

Run evidence uses a deterministic judge and synthetic documents. A 100% score is scoped to those checks and is not a semantic-quality claim. Real Ollama, Docker, CI, and hosted deployment remain unverified. The repository is public; importing it in a Vercel account is the remaining hosting step.

