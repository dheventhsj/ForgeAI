# ForgeAI quality report: Greenhouse operators questions Irrigation schedules Nutrient handling Assistant

**Run:** `unseen_greenhouse`  
**Status:** Passed with limitations  
**Score:** 20/20 (100.0%)  
**Duration:** 0.076 seconds  
**Provider:** deterministic-evidence-runtime / none

## Requested capabilities
- greenhouse operators questions
- irrigation schedules
- nutrient handling
- equipment inspections operations notes

## Groundability
- greenhouse operators questions: partial — State this limitation and refuse unsupported factual claims.
- irrigation schedules: partial — State this limitation and refuse unsupported factual claims.
- nutrient handling: partial — State this limitation and refuse unsupported factual claims.
- equipment inspections operations notes: partial — State this limitation and refuse unsupported factual claims.

## Selected tools
- None

## Evaluation and optimization
- Cases: 20 (answerable: 8, unsupported: 4, multi_document: 3, ambiguous: 3, adversarial: 2)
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
