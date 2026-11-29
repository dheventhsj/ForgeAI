# Development progress

## Phase 1 — Assignment, repository, and environment

- Read all three pages of the OceanAI assignment PDF and the pasted build instructions.
- The workspace began empty. Host inspection found Python 3.12.10, 16 logical CPUs, and about 16 GB available memory. Ollama, Docker, and NVIDIA tooling were not installed.
- Chose a deterministic offline runtime with optional local-only Ollama answer synthesis. Avoided heavyweight embedding/model downloads on this host.

## Phases 2–10 — Architecture and factory implementation

- Added a traceability matrix and Mermaid architecture/sequence diagrams.
- Implemented safe TXT, Markdown, CSV, PDF, and DOCX ingestion; section/page/row locators; deterministic chunk IDs; BM25 plus character-trigram retrieval; intake; groundability; dynamic portable definitions; selective four-tool registry; generic runtime; generated evaluations; deterministic judge; bounded critic/optimizer; SQLite event history; API, CLI, Streamlit client, and bundle export/reload.
- Added optional local Ollama adapter with preflight, local-host restrictions, bounded calls, structured response validation, and usage accounting. Mocked provider tests pass. No real model was available to run.

## Phases 11–12 — Demonstrations and unseen domain

- Ran the workforce policy and marine procurement pipelines on their synthetic source folders. Workforce generated 30 cases and passed 30/30; marine generated 31 cases and passed 31/31, including a catalog-price calculator case.
- Ran an unseen greenhouse operations corpus through the same pipeline. It generated 20 cases and passed 20/20 under that judge.
- The score is token coverage, citation, and refusal compliance. These results do not establish semantic accuracy or LLM quality; reports disclose this and record zero model calls.

## Phases 13–18 — Product, documentation, and audit

- Added the API/Streamlit interface, deployment files, pinned dependency lock, security notes, evaluation methodology, prompt contracts, interview guide, synthetic-corpus prompts, and actual generated run artifacts.
- Verification: 30 pytest tests passed; Ruff passed; `pip check` reported no broken requirements; module compilation passed. The API build/export/chat and browser upload paths are covered. DOCX ingestion uses bounded standard-library parsing.
- Docker execution, GitHub Actions, local Ollama execution, public hosting, and deployment smoke testing remain unverified because the host lacks Docker/Ollama and a usable deployment authorization is unavailable.

## Phase 19 — Vercel adaptation

- Added a FastAPI Vercel entrypoint, deployment limits, static browser UI, stateless build/chat routes, temporary per-request workspaces, bounded Vercel upload/bundle sizes, and optional access-code protection for compute endpoints. Local Streamlit remains available.
- Added Vercel-specific API tests, including a complete upload → build → bundle → chat round trip. Current verification: 33 pytest tests passed, Ruff passed, `pip check` passed, Python compilation passed, and the browser JavaScript passed Node syntax validation.
- Published the adaptation to public GitHub main as commit `9510a27`. A temporary Vercel deployment could not complete in this Windows sandbox because Vercel CLI attempts to create a hard link, which Windows sandbox restrictions reject. The project is prepared for import and deployment from Vercel's dashboard; no live URL has been verified.

## Remaining limitations

- Groundability and retrieval are lexical heuristics; the judge cannot prove semantic entailment.
- Intake questions and requirements generation are deterministic heuristics. Ollama is used only for optional runtime answer synthesis, not intake, groundability, eval generation, judging, or optimization.
- Optimization is limited to three retrieval-parameter attempts; no token/latency budget, tournament, human approval checkpoint, or regression mode exists.
- API/UI have no authentication, multi-tenant isolation, or malware scanning. Use only non-sensitive files in a hosted demo; do not expose the API publicly.
- SQLite event history is durable, but resuming an interrupted run from a checkpoint is not implemented.

