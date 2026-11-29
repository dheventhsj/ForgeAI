# ForgeAI quality report: Shore staff questions Workforce leave Travel expenses Assistant

**Run:** `workforce_policy`  
**Status:** Passed with limitations  
**Score:** 30/30 (100.0%)  
**Duration:** 0.104 seconds  
**Provider:** deterministic-evidence-runtime / none

## Requested capabilities
- shore staff questions
- workforce leave
- travel expenses
- site safety approved handbook

## Groundability
- shore staff questions: partial — State this limitation and refuse unsupported factual claims.
- workforce leave: partial — State this limitation and refuse unsupported factual claims.
- travel expenses: supported — Answer with citations and preserve source wording.
- site safety approved handbook: supported — Answer with citations and preserve source wording.

## Selected tools
- None

## Evaluation and optimization
- Cases: 30 (answerable: 12, unsupported: 6, multi_document: 5, ambiguous: 4, adversarial: 3)
- Baseline score: 100.0%
- Final score: 100.0%
- Optimization attempts: 1
- Remaining failed cases: 0

## Limitations
- Judge checks token coverage and source citations, not semantic entailment.
- Groundability and hybrid retrieval use lexical similarity heuristics.
- No local model response was used in this run; answers came from deterministic retrieval or safe abstention.

## Evidence files
- `input_brief.md`
- `requirements.json`
- `groundability.json`
- `agent_definition.json`
- `evaluation_set.json`
- `evaluation_results.json`
- `evaluation_transcript.json`
- `iteration_log.json`
- `scorecards.json`
- `quality_report.md`
- `agent_bundle.zip`
