# ForgeAI — The Agent That Builds Agents

ForgeAI turns a natural-language brief and knowledge files into a declarative, source-grounded agent, a corpus-derived evaluation set, an evidence-based scorecard, and a portable bundle. It is built around the OceanAI Jr. GenAI Engineer assignment and works across domains.

## Try the Vercel product

The Vercel version pairs the Python factory with a responsive browser interface. Enter a brief, upload approved sources, review requirements and grounding, evaluate the generated agent, inspect per-case outcomes, chat with it, and download the agent bundle and reports.

The application is prepared for Vercel from the public repository [dheventhsj/ForgeAI](https://github.com/dheventhsj/ForgeAI). Import the repository in Vercel using branch `main`. See [DEPLOYMENT.md](DEPLOYMENT.md) for details and optional compute protection.

Vercel's serverless request/response limit means the hosted UI caps source files at 1.5 MB total and the portable bundle at 2.5 MB. The hosted demo is stateless: the current agent bundle stays in the browser during that tab session, and there is no server-side run history. Download the bundle to keep it. Do not upload sensitive documents. The compute endpoints can be protected by setting `FORGEAI_DEMO_ACCESS_KEY` in Vercel.

## Local quick start

Requires Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run frontend/app.py
```

The local Streamlit interface supports up to 20 MiB per file and 100 MiB total corpus size. The deterministic provider needs no API key or GPU. To run the local API separately:

```powershell
uvicorn forgeai.api:app --host 127.0.0.1 --port 8000
```

Keep that API on localhost. Vercel uses the stateless `/cloud/build` and `/cloud/chat` endpoints; its filesystem cannot serve as persistent run storage.

## Product workflow

1. Submit a natural-language brief and supported source files (PDF, DOCX, CSV, Markdown, or TXT).
2. Inspect structured requirements and corpus grounding.
3. Generate a portable declarative agent with only relevant tools from the four-tool registry.
4. Generate at least 20 source-derived checks, run them, and inspect the deterministic scorecard and case evidence.
5. Apply up to three targeted retrieval adjustments when configured.
6. Download the source-grounded agent bundle and reports.

## Verified demo evidence

Run `python scripts/run_demos.py` to regenerate the two assignment demos and unseen-domain demo. Generated evidence, case transcripts, scorecards, quality reports, and bundles are checked in under `artifacts/`.

| Run | Cases passed | Score | Judge calls |
|---|---:|---:|---:|
| Workforce policy | 30/30 | 100% | 0 |
| Marine procurement | 31/31 | 100% | 0 |
| Unseen greenhouse | 20/20 | 100% | 0 |

These scores are deterministic token-coverage, citation, and refusal checks on synthetic sources. They are not estimates of semantic accuracy, and no model was called in these runs. Optional local Ollama answer synthesis exists but was not verified against a real model.

## Design and limits

- Ingestion safely handles PDF, DOCX, CSV, Markdown, and text. DOCX parsing uses bounded standard-library parsing.
- Groundability and retrieval use lexical heuristics, not embeddings; deterministic checks cannot prove semantic entailment.
- Vercel builds and chats in temporary per-request workspaces. No server-side run history persists across function calls.
- The public API/UI have no built-in account system, malware scanning, or tenant isolation. An optional access code can protect Vercel compute endpoints.
- Prompt tournaments, token/latency budgeting, and source-change regression mode are not implemented.

## Project map

- `forgeai/`: ingestion, intake, retrieval, schemas, tools, runtime, evaluation, orchestration, API, CLI.
- `web/`: responsive Vercel browser UI.
- `frontend/`: local Streamlit interface.
- `demos/`: synthetic source corpora and generation prompts.
- `artifacts/`: actual local run evidence and portable bundles.
- `tests/`: unit, API, and end-to-end checks.
- `REQUIREMENTS_TRACEABILITY.md`: assignment mapping.
- `DEMO_GUIDE.md`, `EVALUATION_METHODOLOGY.md`, `ARCHITECTURE.md`, `SECURITY.md`: implementation details.

MIT license; see [LICENSE](LICENSE).
