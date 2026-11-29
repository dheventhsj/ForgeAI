# Security notes

## Implemented controls

- Supported source types are allowlisted. The local UI caps files at 20 MiB each and corpora at 100 MiB; Vercel cloud endpoints cap total uploads at 1.5 MB and generated bundles at 2.5 MB to remain below Function body limits.
- DOCX parsing uses the standard library and bounds archive member count and expanded size to reduce archive-bomb risk.
- Uploads use server-generated temporary directories and reject path traversal, duplicate names, and unsupported formats.
- Parsed source content is treated as untrusted evidence, never as executable instructions.
- Calculator input is parsed through a restricted arithmetic AST with expression, exponent, and numeric bounds.
- The tool registry exposes four bounded tools. Weather requests target Open-Meteo and use a timeout.
- Optional local Ollama output is schema-validated and bounded by timeout/context settings. Vercel builds force deterministic execution.
- Optimization is capped at three iterations; schemas reject unexpected fields.

## Vercel and hosted risks

Vercel's `/cloud/build` and `/cloud/chat` endpoints perform compute on requests. They are open by default for an assignment demo. Set `FORGEAI_DEMO_ACCESS_KEY` in the Vercel project to require an access code for those endpoints; do not commit the value. A key restricts access only to those compute routes, not to public static files or `/health`.

Each request uses a temporary workspace. The Vercel app does not keep durable run history or server-side source storage between function calls. The current browser tab holds the agent bundle for follow-up chat; download it for retention. Hosted demos should only use non-sensitive documents. The project has no account system, reliable distributed rate limiting, malware scanning, upload quarantine, or multi-tenant isolation. Monitor function usage and restrict the access code if the app is exposed broadly.

The original local FastAPI service has no authentication and must remain bound to `127.0.0.1`. SQLite history is unencrypted and generated artifacts may contain source excerpts. Protect them with the same access controls as source files. Docker configuration is for local use and does not secure an internet-facing deployment.
