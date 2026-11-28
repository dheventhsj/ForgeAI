# ForgeAI — The Agent That Builds Agents

ForgeAI turns a natural-language brief and a folder of knowledge files into a declarative, source-grounded agent, a generated evaluation set, an evidence-based scorecard, and a portable bundle. It is designed around the OceanAI Jr. GenAI Engineer assignment and remains generic across domains.

## Current implementation

The factory ingests PDF, DOCX, CSV, Markdown, and text; writes validated requirements and a groundability report; generates an agent definition; generates at least 20 corpus-derived checks; runs a generic retrieval agent; scores outputs with deterministic checks; and tries at most three bounded retrieval patches. Each run records a state history in SQLite and writes portable JSON and Markdown evidence.

The checked-in demos use deterministic retrieval and source excerpts; no LLM was called for those runs. An optional local Ollama adapter is available for runtime answer synthesis, but real-model execution has not been verified on this host. The judge uses token coverage and citations, not semantic entailment; scorecards say so explicitly.

## Quick start

Requires Python 3.12. A compatible machine can use the local inference provider later; the current deterministic runtime does not require a GPU or external model.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python scripts/run_demos.py
```

Build an agent for a new brief:

```powershell
python -m forgeai run --brief "Build a facilities assistant that answers maintenance questions from the supplied manuals" --documents .\my_manuals --run-id facilities-review
```

Run the exported agent bundle:

```powershell
python -m forgeai chat --bundle .\artifacts\facilities-review\agent_bundle.zip
```

Interactive intake is available with `--interactive`. Unattended execution is the default. Use `--max-iterations 0` to disable optimization; values above three are rejected.

## Start the API and UI

```powershell
uvicorn forgeai.api:app --host 127.0.0.1 --port 8000
streamlit run frontend/app.py
```

OpenAPI is served by FastAPI at `/docs`. The API restricts document folders to `FORGEAI_DOCUMENT_ROOT` (defaults to the current directory). Set `FORGEAI_ARTIFACT_ROOT` and `FORGEAI_DB_PATH` to configure outputs and SQLite persistence. See `.env.example`.

`POST /runs` accepts `{ "brief": "...", "documents_path": "...", "unattended": true, "max_iterations": 3 }`. `POST /chat` accepts `{ "agent_path": ".../agent_definition.json", "documents_path": ".../knowledge", "question": "..." }`. `GET /runs/{run_id}/bundle` downloads the portable agent and its knowledge files.

## What gets generated

Each run writes `requirements.json`, `requirements.md`, `groundability.json`, `agent_definition.json`, `evaluation_set.json`, `evaluation_results.json`, `iteration_log.json`, `scorecards.json`, `source_manifest.json`, `stage_log.json`, `quality_report.json`, a `knowledge/` copy, and `agent_bundle.zip`.

## Architecture

```mermaid
flowchart LR
  A[Brief + documents] --> B[Safe ingestion]
  B --> C[Intake]
  C --> D[Groundability]
  D --> E[Agent definition + tool selection]
  E --> F[Corpus-derived evaluations]
  F --> G[Generic retrieval runtime]
  G --> H[Deterministic judge]
  H --> I[Failure classification]
  I --> J[Bounded targeted patch]
  J --> G
  H --> K[Honest report + portable bundle]
  C -. state events .-> L[(SQLite)]
```

## Evaluation and demos

Run `python scripts/run_demos.py` to execute the workforce policy and marine procurement examples. Source material is synthetic and its generation prompts are committed beside it. The demos use the same code path as a new input folder. Their generated artifacts are checked in under `artifacts/` after actual execution; see `DEMO_GUIDE.md` for evidence and limitations.

The frozen evaluation generator derives answerable cases from source sentences and creates unsupported, ambiguous, multi-document, and adversarial probes. The scorecard checks expected fact token coverage, required refusal, and source citation presence. This is a transparent baseline, not a calibrated semantic judge. Do not compare its percentage directly with an LLM evaluation score.

Latest local deterministic execution:

| Run | Cases | Score | Remaining failed cases | Model calls |
|---|---:|---:|---:|---:|
| Workforce policy | 30 | 100% | 0 | 0 |
| Marine procurement | 30 | 100% | 0 | 0 |
| Unseen greenhouse | 20 | 100% | 0 | 0 |

These are token-coverage, citation, and refusal checks on synthetic corpora; they are not semantic accuracy estimates. The reports explicitly record the deterministic provider and no model usage.

## Security

Supported formats and size limits are enforced. Paths are resolved to prevent traversal, tool execution is allowlisted, calculator expressions use a restricted AST, and document text is explicitly treated as untrusted data. The weather tool targets Open-Meteo only. Review `SECURITY.md` before exposing the API on a network.

## Known limitations

- No Ollama or other model provider is currently integrated; agent responses are retrieved source excerpts.
- Groundability and retrieval use lexical and character n-gram similarity rather than embeddings.
- The judge does not prove semantic entailment, and its metrics can miss paraphrase errors.
- The UI accepts folders visible to the API host; it does not yet provide browser-side multi-file uploads.
- Resumption from an intermediate checkpoint, streaming responses, and hosted deployment are not implemented.
- Synthetic demonstrations do not establish real-world policy or procurement correctness.

## Project map and references

- `forgeai/`: schemas, ingestion, retrieval, intake, generator, runtime, evaluation, tools, orchestration, persistence, API, CLI.
- `frontend/`: Streamlit client for the shared API.
- `demos/`: two synthetic corpora and their prompts.
- `artifacts/`: actual generated artifacts for both demo runs.
- `tests/`: unit, API, and end-to-end coverage.
- `ARCHITECTURE.md`, `EVALUATION_METHODOLOGY.md`, `PROMPT_ENGINEERING.md`, `SECURITY.md`, `DEPLOYMENT.md`, `DEMO_GUIDE.md`, `INTERVIEW_PREPARATION.md`, `REQUIREMENTS_TRACEABILITY.md`.

## License

MIT. See `LICENSE`.

