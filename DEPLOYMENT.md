# Vercel deployment and local operations

## Vercel deployment

ForgeAI is adapted as one FastAPI application plus static browser UI. Vercel discovers the root `app.py`; the application is also directly exposed by `forgeai.api:app`. The Vercel static frontend is in `web/`, and deployment limits are configured in `vercel.json`.

Import the public GitHub repository `dheventhsj/ForgeAI` into Vercel, select `main`, and deploy with the FastAPI/Python runtime. Python 3.12 and dependencies are defined in `pyproject.toml` and `requirements.txt`. No build command or API secrets are required for the default deterministic demo. Vercel's Python runtime supports FastAPI and deploys it as a Function; see [Vercel's FastAPI deployment guide](https://vercel.com/docs/frameworks/backend/fastapi).

The browser UI is served by a FastAPI `StaticFiles` mount and promoted to the Vercel CDN. Its source is `web/index.html`. `/cloud/build` accepts the brief and uploaded source files in one request, creates a temporary build, and returns the scorecard, evaluation evidence, and a portable agent bundle. `/cloud/chat` accepts the browser-held bundle with each chat turn. Vercel Functions use temporary storage, so the app does not promise cross-request server-side run history. The browser keeps the current bundle in memory; download it to preserve it after closing or refreshing the tab.

Vercel currently limits Function request and response payloads to 4.5 MB by default. To stay under that limit in both directions, the hosted UI caps a source corpus at 1.5 MB and the generated bundle at 2.5 MB. Larger corpora should use the local app. These are intentionally lower than the local parser limits; see [Vercel Function limits](https://vercel.com/docs/functions/limitations).

Builds are synchronous, with a maximum duration of 300 seconds. Evaluation uses the deterministic provider only on Vercel. The API build/chat endpoints are public when `FORGEAI_DEMO_ACCESS_KEY` is unset. Set that environment variable in Vercel to require an access code for compute endpoints; share that code only with intended reviewers. The product remains a demo: it has no account system or durable job database.

To deploy from a local checkout, install the Vercel CLI and run `vercel` for a preview or `vercel --prod` for production. To reproduce the Vercel runtime locally, use `vercel dev`.

The current Codex Windows sandbox cannot complete CLI deployment because it blocks the hard-link operation used by the Vercel builder cache. The ready project can be deployed from the Vercel dashboard by importing `dheventhsj/ForgeAI` on branch `main`. No Vercel project URL has been created or verified yet.

## Local applications

The original Streamlit interface remains available locally and supports 20 MiB files and 100 MiB total corpora. Install with `python -m pip install -r requirements.txt` and run `streamlit run frontend/app.py`. It writes per-session workspaces under the system temporary directory unless `FORGEAI_SESSION_ROOT` is configured.

The local API is available with `uvicorn forgeai.api:app --host 127.0.0.1 --port 8000`. Health is at `/health`, OpenAPI docs at `/docs`. Local path-based endpoints and `/uploads` are disabled on Vercel; use `/cloud/build` and `/cloud/chat` there. Do not bind the unauthenticated local API to a public interface.

`FORGEAI_DOCUMENT_ROOT` restricts local source folders; `FORGEAI_ARTIFACT_ROOT` selects output location; `FORGEAI_DB_PATH` selects SQLite event history. For optional local Ollama inference, install Ollama, then set `FORGEAI_MODEL_PROVIDER=ollama` and optionally `FORGEAI_OLLAMA_MODEL`. Real-model use was not part of the checked-in demo verification.

## Containers and checks

`Dockerfile` and `docker-compose.yml` support local API/UI use. Docker build and startup have not been verified on this host. CI is configured through GitHub Actions for Ruff and pytest on Python 3.12. Run `ruff check .`, `pytest -q`, and `python -m pip check` locally; these do not substitute for a Vercel deployment smoke test.
