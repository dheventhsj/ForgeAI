# ForgeAI quality report: Marine procurement staff Look up spare parts Calculate order line totals catalog unit prices Assistant

**Run:** `marine_procurement`  
**Status:** Passed with limitations  
**Score:** 31/31 (100.0%)  
**Duration:** 0.105 seconds  
**Provider:** deterministic-evidence-runtime / none

## Requested capabilities
- marine procurement staff
- look up spare parts
- calculate order line totals catalog unit prices
- quantities
- compare documented supplier terms
- follow purchase approval rules

## Groundability
- marine procurement staff: supported — Answer with citations and preserve source wording.
- look up spare parts: supported — Answer with citations and preserve source wording.
- calculate order line totals catalog unit prices: partial — State this limitation and refuse unsupported factual claims.
- quantities: unsupported — State this limitation and refuse unsupported factual claims.
- compare documented supplier terms: supported — Answer with citations and preserve source wording.
- follow purchase approval rules: partial — State this limitation and refuse unsupported factual claims.

## Selected tools
- csv_lookup: The brief requires structured item lookup and the supplied corpus includes CSV data.
- calculator: The brief requires arithmetic over documented numeric values.

## Evaluation and optimization
- Cases: 31 (answerable: 13, unsupported: 6, multi_document: 5, ambiguous: 4, adversarial: 3)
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
