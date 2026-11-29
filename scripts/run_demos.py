"""Generate both assignment demonstrations using the same generic pipeline."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forgeai.orchestrator import run_factory
from forgeai.schemas import PipelineRequest

DEMOS = [
    ("workforce_policy", "Build an assistant that answers shore staff questions about workforce leave, travel expenses, and site safety using the approved handbook documents."),
    ("marine_procurement", "Build an assistant for marine procurement staff to look up spare parts, calculate order line totals using catalog unit prices and quantities, compare documented supplier terms, and follow purchase approval rules."),
    ("unseen_greenhouse", "Build an assistant that answers greenhouse operators' questions about irrigation schedules, nutrient handling, and equipment inspections using the operations notes."),
]


def main():
    for run_id, brief in DEMOS:
        result = run_factory(PipelineRequest(brief=brief, documents_path=f"demos/{run_id}/documents", unattended=True, max_iterations=3, run_id=run_id), output_root="artifacts", db_path="artifacts/demo_runs.sqlite3")
        print(f"{run_id}: score={result['report']['final_scorecard']['score']}, cases={result['evaluation_cases']}, artifacts={result['output_dir']}")


if __name__ == "__main__":
    main()

