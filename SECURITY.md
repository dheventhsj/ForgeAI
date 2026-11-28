# Security notes

## Implemented controls

- Supported file extensions are allowlisted; individual files are limited to 20 MiB and a corpus to 100 MiB.
- Resolved file paths are checked against the corpus root.
- Parsers produce text only. Uploaded contents are never executed or treated as policy instructions.
- Calculator input is a restricted arithmetic AST, with expression, exponent, and numeric bounds.
- The tool registry exposes only four functions. The weather URL is fixed to Open-Meteo and uses a timeout.
- API document roots are restricted to `FORGEAI_DOCUMENT_ROOT`.
- Model credentials are not required or logged because the current runtime does not use a model.
- Optimization is bounded to three iterations and schemas reject unexpected fields.

## Remaining risks

The Streamlit/API setup is a local review interface, not a hardened multi-tenant service. It has no authentication, rate limiting, tenant isolation, malware scanning, or upload quarantine. Network deployment is not configured. DNS-level egress controls and explicit proxy policy need additional hardening before untrusted network exposure. SQLite is not encrypted. Generated reports may contain source snippets and should be stored with the same access controls as the source corpus.

Treat all source files as sensitive. Bind the API to localhost unless an authenticated deployment layer is added.

