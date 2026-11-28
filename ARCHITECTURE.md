# Architecture

## Pipeline

```mermaid
sequenceDiagram
  participant U as Requester
  participant F as Factory
  participant I as Ingestion
  participant G as Groundability
  participant R as Generic Runtime
  participant J as Judge
  participant DB as SQLite
  U->>F: Brief + document folder
  F->>I: Validate, parse, chunk
  I-->>F: Source records and stable locators
  F->>G: Requirements + corpus
  G-->>F: Support status and evidence references
  F->>R: Declarative definition + corpus
  F->>R: Generated frozen evaluation set
  R-->>J: Responses + citations
  J-->>F: Per-case scores and failure classes
  F->>F: Up to 3 targeted patch attempts
  F->>DB: Persist state transitions
  F-->>U: Definition, scorecards, report, bundle
```

Stages are ordinary Python functions behind `forgeai.orchestrator.run_factory`. Pydantic schemas validate external and serialized contracts. The orchestrator enforces legal state transitions and catches stage failures into a persisted `failed` state and an `error.json` artifact.

## Retrieval

`HybridRetriever` combines BM25 term relevance and character trigram overlap. Source records preserve filenames and PDF pages, CSV row numbers, and DOCX paragraph/table locators. Chunk IDs are stable hashes of source, locator, and content. The method is dependency-light and reproducible; it is not a substitute for embedding-based semantic retrieval.

## Runtime and tools

An `AgentDefinition` is JSON and can be loaded without agent-specific code. The runtime takes a definition plus a corpus. The allowlisted tool module contains four bounded functions. The deterministic baseline primarily answers from retrieved excerpts. Tool selection is conservative and based on the brief plus relevant input format. Tool calls are not inferred from instructions found in source documents.

## Persistence and checkpoints

SQLite stores append-only stage events; JSON artifacts store full run outputs. This supports auditing run history and reconstructing completed stage inputs. Automatic resume from a partial checkpoint is not implemented in the current version.

