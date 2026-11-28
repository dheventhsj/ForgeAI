# Deployment and local operations

## Local

Use Python 3.12 and install with `python -m pip install -r requirements.lock`. Start the API with `uvicorn forgeai.api:app --host 127.0.0.1 --port 8000`; start Streamlit in a second terminal with `streamlit run frontend/app.py`. Health is available at `/health`; OpenAPI docs are at `/docs`.

`FORGEAI_DOCUMENT_ROOT` constrains accessible source folders, `FORGEAI_ARTIFACT_ROOT` selects run outputs, and `FORGEAI_DB_PATH` selects the SQLite event store. No keys are required. Do not bind publicly without authentication and isolation.

To try optional local inference, install and start Ollama, then pull an open model such as `qwen2.5:3b`. Set `FORGEAI_MODEL_PROVIDER=ollama` and optionally change `FORGEAI_OLLAMA_MODEL`. The adapter accepts only a local HTTP endpoint on port 11434, sets temperature to zero, requests JSON, bounds context and timeout, validates the returned schema, and abstains on invalid responses. Ollama was not installed on the development host, so real-model latency, output quality, and end-to-end use are not verified. Only runtime answer synthesis is model-backed; requirements, groundability, eval generation, judging, and optimization remain deterministic.

## Containers

`Dockerfile` and `docker-compose.yml` provide a local API/UI arrangement with persistent artifact storage. The current backend is deterministic and does not need Ollama. A model service is deliberately not bundled; no model-backed execution has been verified.

## CI and checks

GitHub Actions runs Ruff and pytest on Python 3.12. Run `ruff check .` and `pytest` locally. GitHub hosting, CI execution, and a public URL have not been verified from this workspace.

