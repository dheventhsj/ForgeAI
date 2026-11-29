# ForgeAI — The Agent That Builds Agents

ForgeAI turns a natural-language brief and knowledge files into a declarative, source-grounded agent, a corpus-derived evaluation set, an evidence-based scorecard, and a portable bundle. It is built around the OceanAI Jr. GenAI Engineer assignment and works across domains.

## Product

The Streamlit product includes an overview, agent creation, evaluation lab, playground, and run registry. Create a brief, upload supported files in the browser, review extracted requirements and grounding, run the bounded optimization loop, chat with the generated agent, and download the source manifest, evaluation transcript, quality report, and bundle. A requirements checkpoint and up to three optimization iterations are configurable.

The factory supports PDF, DOCX, CSV, Markdown, and text. It parses source material, produces structured requirements and a groundability report, chooses only relevant tools from the four-tool registry, generates at least 20 evaluation cases from corpus evidence, runs a generic agent runtime, scores results using transparent deterministic checks, classifies failures, and attempts up to three targeted retrieval adjustments. Run history and outputs are persisted locally.

## Quick start

Requires Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run frontend/app.py
```

The deterministic provider requires no API key or GPU. For a command-line build:

```powershell
python -m forgeai run --brief "Build a facilities assistant that answers maintenance questions from the supplied manuals" --documents .\my_manuals --run-id facilities-review
python -m forgeai chat --bundle .\artifacts\facilities-review\agent_bundle.zip
```

The API is optional for local integrations:

```powershell
uvicorn forgeai.api:app --host 127.0.0.1 --port 8000
```

`POST /runs` starts a run, `POST /uploads` accepts bounded local uploads, `POST /chat` chats with an exported agent, and `GET /runs/{run_id}/bundle` downloads a bundle. Keep the unauthenticated API bound to localhost. See [DEPLOYMENT.md](DEPLOYMENT.md), [.env.example](.env.example), and [SECURITY.md](SECURITY.md).

## Evidence

Run `python scripts/run_demos.py` to regenerate the two assignment demos and unseen-domain demo. Actual generated outputs, case transcripts, scorecards, quality reports, and portable bundles are checked in under `artifacts/`.

| Run | Cases passed | Score | Judge calls |
|---|---:|---:|---:|
| Workforce policy | 30/30 | 100% | 0 |
| Marine procurement | 31/31 | 100% | 0 |
| Unseen greenhouse | 20/20 | 100% | 0 |

The score is deterministic token coverage, source citation, and refusal checks on synthetic data. It is not a semantic accuracy estimate. No model was called for these runs. An optional local Ollama adapter is available for answer synthesis, but real-model behavior was not verified.

## Design and limits

```mermaid
flowchart LR
  A[Brief + sources] --> B[Safe ingestion]
  B --> C[Intake + grounding]
  C --> D[Agent definition + selective tools]
  D --> E[Corpus-derived evaluations]
  E --> F[Generic runtime]
  F --> G[Deterministic judge]
  G --> H[Failure classification]
  H --> I[Bounded targeted optimization]
  I --> F
  G --> J[Quality report + portable bundle]
```

The retrieval and groundability checks use lexical matching rather than embeddings, and the deterministic judge cannot establish semantic entailment. The API/UI have no authentication, rate limiting, malware scanning, or multi-tenant isolation. Use only non-sensitive documents in a shared or hosted demo. Cloud hosting has not yet been activated; see deployment steps. Optional tournament selection, token/latency budgets, human approval workflows, and source-change regression mode are not implemented.

## Project map

- `forgeai/`: ingestion, intake, retrieval, schemas, tools, runtime, evaluation, orchestration, API, CLI.
- `frontend/`: Streamlit UI.
- `demos/`: synthetic source corpora and generation prompts.
- `artifacts/`: actual run evidence and bundles.
- `tests/`: unit, API, and end-to-end checks.
- `REQUIREMENTS_TRACEABILITY.md`: assignment requirement mapping.
- `DEMO_GUIDE.md`, `EVALUATION_METHODOLOGY.md`, `ARCHITECTURE.md`, `SECURITY.md`: implementation detail.

MIT license; see [LICENSE](LICENSE).
