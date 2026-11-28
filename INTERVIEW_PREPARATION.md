# Technical interview preparation

## Explain the current design

- **Why a state machine?** Each pipeline stage has an explicit transition, durable event, and failure boundary, so a partial run can be inspected without claiming success.
- **Why deterministic execution first?** It gives repeatable evidence while a local model is unavailable. A local-only Ollama adapter is implemented for optional answer synthesis, but it was not used or verified on this host. The trade-off is that the checked-in runs extract evidence instead of synthesizing natural answers.
- **How would you make a small open model more reliable?** Keep temperature low, retrieve a bounded evidence set, put source text behind an explicit untrusted-data boundary, request a strict JSON contract, validate fields and citations, abstain on invalid output, use bounded timeouts, and independently score the result. The adapter has these controls, but its real-model behavior remains unverified.
- **How does groundability work?** Brief-derived capability phrases are searched against the corpus. Supporting chunks and a confidence caveat are recorded. This is a heuristic and can miss semantic support or false matches.
- **How does retrieval work?** BM25 captures term frequency and rarity; character trigrams provide resilience to small spelling changes. It is lightweight but less semantically capable than embeddings.
- **How are evaluations generated?** The generator derives expected facts and references from parsed source sentences, then creates unsupported, multi-source, ambiguous, and adversarial probes from generic templates.
- **How is leakage avoided?** The runtime receives the agent definition and corpus, not the evaluation answer key. Evaluation set is frozen before iteration zero.
- **How are failures classified?** Deterministic checks identify missing retrieval/citation, an incorrect abstention, an unsupported answer, or another response defect.
- **How is optimization targeted?** Retrieval failures can adjust top-k and minimum score. A candidate is retained only if it improves the same frozen set; the loop is bounded at three.
- **How is judge bias mitigated?** No LLM judge is used in this baseline. Token overlap and citation checks are inspectable, though they do not prove entailment.
- **What is not production ready?** Real Ollama integration, semantic judge calibration, auth, multi-tenant isolation, checkpoint resume, or public deployment is not verified.
- **How could the system scale?** Move runs to a worker queue, replace the local SQLite store with a managed database, add tenant-aware object storage and retrieval indexes, and monitor provider latency/cost. These are future options, not implemented features.

Be candid: the checked-in score is evidence for behavior under this deterministic judge, not proof of model quality or broad domain correctness.

