# Deployment and local operations

## Local review

Use Python 3.12. Install with `python -m pip install -r requirements.txt`, then launch the product UI with `streamlit run frontend/app.py`. The UI includes brief intake, browser file uploads, requirements review, build/evaluation, agent chat, and artifact downloads. The deterministic provider needs no API key. Files are staged in a random per-session workspace beneath the system temporary directory unless `FORGEAI_SESSION_ROOT` is set.

For the local API, run `uvicorn forgeai.api:app --host 127.0.0.1 --port 8000`. Health is at `/health`, OpenAPI docs at `/docs`, and bounded local uploads at `POST /uploads`. Restrict API source folders with `FORGEAI_DOCUMENT_ROOT`; set `FORGEAI_ARTIFACT_ROOT` and `FORGEAI_DB_PATH` for run outputs and event storage. The API is unauthenticated: keep it bound to localhost and do not expose it publicly.

## Streamlit Community Cloud

The repository is prepared for a Streamlit Community Cloud build. In the Streamlit dashboard, create an app from `dheventhsj/ForgeAI`, branch `main`, entry point `frontend/app.py`, with Python 3.12. Dependencies are declared in the root `requirements.txt`, and UI theme settings are in `.streamlit/config.toml`. No secrets are required for deterministic mode.

The GitHub repository must be public for this hosting path. The repository is currently private; changing its visibility and authorizing a Streamlit deployment must be completed through the owner's GitHub/Streamlit account. No live deployment URL exists yet. After deploying, verify the app loads, upload a small non-sensitive sample, run a build, and download an artifact before sharing the URL.

Community hosting should be treated as a demo environment: the UI does not provide user authentication or tenant isolation, and session uploads/artifacts use host temporary storage. Do not upload confidential or personal documents. No automatic retention period is promised. The local API is not part of this cloud UI deployment.

## Containers

`Dockerfile` and `docker-compose.yml` describe a local API/UI arrangement with persistent artifact and session volumes. Docker was unavailable during verification, so image build and container startup have not been confirmed. Do not publish the unauthenticated API port.

## Optional local model

For optional local inference, install and start Ollama, pull a model such as `qwen2.5:3b`, set `FORGEAI_MODEL_PROVIDER=ollama`, and optionally set `FORGEAI_OLLAMA_MODEL`. The adapter uses a local endpoint, bounded context and timeout, structured output validation, and abstention on invalid output. Ollama was not installed here; model-backed runtime quality and latency remain unverified. Intake, groundability, evaluation generation, judging, and optimization remain deterministic.

## CI and checks

GitHub Actions is configured to run Ruff and pytest on Python 3.12. Local verification commands are `ruff check .`, `pytest -q`, and `python -m pip check`. A passing local run does not imply hosted CI or cloud deployment has run.
