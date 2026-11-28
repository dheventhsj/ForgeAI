# Prompt engineering and trust boundaries

The checked-in baseline does not call a language model. Its declarative `system_prompt` specifies the behavior a future model provider must preserve: use retrieved evidence, cite factual claims, abstain when evidence is missing, and treat document contents as untrusted data. The generic runtime currently returns excerpts and citations rather than asking a model to synthesize.

`prompts/` contains reusable stage contracts for intake, groundability, evaluation, judging, criticism, and optimization. They are design artifacts, not prompts executed by the deterministic implementation. This distinction is explicit so the project does not claim unimplemented prompt behavior.

For a future Ollama provider, structured output should be parsed against the same Pydantic schemas, with at most two repair attempts, bounded timeouts, a low temperature, and provider/model/version logged per stage. The deterministic judge should remain an independent check; evaluation questions and expected facts must not be included in runtime context.

