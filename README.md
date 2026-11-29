# ForgeAI — The Agent That Builds Agents

ForgeAI is my submission for the OceanAI Jr. GenAI Engineer assignment. It takes a short brief and a set of knowledge files, then builds a source-grounded agent, creates evaluation cases from the documents, checks the agent, and packages the results.

The goal is to make each run inspectable: you can review the requirements, evidence, evaluation results, quality report, and exported agent instead of relying on a chat response alone.

## Try ForgeAI

- **Hosted app:** [Open ForgeAI](https://forge-ai-alpha-ten.vercel.app/)
- **Demo video:** [Watch or download the walkthrough]Get it From Files
- **GitHub repository:** [dheventhsj/ForgeAI](https://github.com/dheventhsj/ForgeAI)

To try the hosted app, enter a brief, upload supported knowledge files, and select **Inspect sources & build agent**. You can review the results and try the agent in the playground.

The hosted app accepts PDF, DOCX, CSV, Markdown, and TXT files. The total upload limit is 1.5 MB, and the generated bundle is limited to 2.5 MB. Vercel runs builds in temporary workspaces, so there is no persistent server-side run history. Download the bundle if you want to keep it after the session. Do not upload confidential or personal documents.

## How a run works

1. **Intake:** ForgeAI reads the brief and documents, records structured requirements, and can ask up to five clarifying questions.
2. **Groundability:** It checks whether the documents support the requested capabilities and records gaps that need careful handling.
3. **Agent generation:** It creates a declarative agent definition containing a system prompt, retrieval settings, selected tools, and an output contract.
4. **Evaluation generation:** It creates at least 20 source-derived checks, including answerable questions, unsupported requests, and cases involving ambiguity or multiple documents where the corpus allows.
5. **Evaluation and improvement:** A deterministic judge checks expected content, citations, and refusal behavior. ForgeAI classifies failures and can make up to three targeted retrieval adjustments, keeping a change only when the score improves.
6. **Reporting and export:** It saves the scorecards, per-case evidence, quality report, and portable agent bundle.

The project includes a command-line runner, a FastAPI service, and a local Streamlit interface. The hosted app uses a browser interface backed by stateless FastAPI endpoints.

## Assignment coverage

| Requirement | Implementation and evidence |
|---|---|
| Intake interviewer and structured requirements | `forgeai/intake.py`, `forgeai/schemas.py`, and `artifacts/*/requirements.json` |
| Groundability guard | `forgeai/intake.py` and `artifacts/*/groundability.json` |
| Declarative agent definition and selective tool use | `forgeai/generator.py`, `forgeai/tools.py`, and `artifacts/*/agent_definition.json` |
| Generated evaluation set with at least 20 cases | `forgeai/evaluation.py`, `demos/*/prompt.md`, and `artifacts/*/evaluation_set.json` |
| Automated judge | `forgeai/evaluation.py` and `artifacts/*/evaluation_results.json` |
| Failure classification and targeted optimization, capped at three iterations | `forgeai/orchestrator.py` and `artifacts/*/iteration_log.json` |
| Scorecards and quality reports | `artifacts/*/scorecards.json` and `artifacts/*/quality_report.md` |
| Runnable generic agent | `forgeai/runtime.py`, `forgeai/cli.py`, and `forgeai/api.py` |
| Two end-to-end demos with committed artifacts | `demos/workforce_policy/`, `demos/marine_procurement/`, and the matching folders in `artifacts/` |

The project also includes a requirements review checkpoint, a browser UI, and Vercel hosting. Prompt tournaments, token or latency budget enforcement, a human-written baseline comparison, and document-change regression mode are not implemented.

## Demonstration runs

Run `python scripts/run_demos.py` to regenerate the included runs.

| Run | Documents | Evaluation result |
|---|---|---:|
| Workforce policy | Fictional leave, travel, and site safety handbooks | 30/30 checks passed |
| Marine procurement | Fictional supplier terms, purchasing rules, and a parts catalog | 31/31 checks passed |
| Greenhouse operations | Fictional irrigation and nutrient safety notes; an unseen domain | 20/20 checks passed |

These runs use synthetic documents and the deterministic evidence runtime. They made zero model calls. The scores measure token coverage, citation checks, and refusal behavior; they are not estimates of semantic accuracy. The reports in each artifact folder describe the scoring method and its limitations.

The source files and their generation prompts are in `demos/`. The complete run outputs—including requirements, definitions, evaluation sets, transcripts, iteration logs, scorecards, reports, and bundles—are in `artifacts/`.

## Run locally

ForgeAI requires Python 3.12. From the repository root, create an environment and install the project:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ui]"
