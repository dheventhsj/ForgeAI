# Security notes

## Implemented controls

- Supported source types are allowlisted; uploads are limited to 20 MiB per file and 100 MiB per corpus, with a 100-file maximum in the UI.
- DOCX parsing uses the standard library and bounds archive member count and expanded size to reduce archive-bomb risk.
- Resolved paths are checked against configured source roots; uploads receive server-generated names and are written beneath a dedicated upload directory.
- Parsed content is treated as untrusted evidence, never as executable instructions.
- Calculator input is parsed through a restricted arithmetic AST with expression, exponent, and numeric bounds.
- The tool registry exposes four bounded tools. Weather requests target Open-Meteo and use a timeout.
- Model output, when optional local Ollama is selected, is schema-validated and bounded by timeout/context settings.
- Optimization is capped at three iterations; schemas reject unexpected fields.

## Deployment risks

The Streamlit UI and FastAPI service are prototypes for local review, not a hardened multi-user service. They do not provide authentication, authorization, rate limiting, tenant isolation, malware scanning, upload quarantine, or encrypted SQLite. Session data and run artifacts may include source text and use local/host filesystem storage; no fixed automatic deletion interval is guaranteed. Hosted demos must use non-sensitive files. Generated reports and bundles should receive the same access controls as source files.

The FastAPI service should remain bound to `127.0.0.1` unless placed behind a separately configured authenticated gateway with network controls. Docker compose is for local use and has not been deployed as a public service.
