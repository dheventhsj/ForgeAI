"""Explicit, bounded ForgeAI pipeline with per-stage logs and resumable state history."""

from __future__ import annotations

import json
import re
import shutil
import time
import uuid
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from forgeai.evaluation import generate_eval_set, score_response, scorecard
from forgeai.generator import build_definition
from forgeai.ingestion import chunk_documents, document_manifest, ingest
from forgeai.intake import analyze_groundability, build_requirements
from forgeai.persistence import RunStore
from forgeai.runtime import AgentRuntime
from forgeai.schemas import AgentDefinition, PipelineRequest

TRANSITIONS = {
    "created": {"ingesting", "failed"}, "ingesting": {"intake", "failed"},
    "intake": {"groundability", "failed"}, "groundability": {"generation", "failed"},
    "generation": {"evaluation_generation", "failed"}, "evaluation_generation": {"evaluation", "failed"},
    "evaluation": {"optimization", "reporting", "failed"}, "optimization": {"evaluation", "reporting", "failed"},
    "reporting": {"complete", "failed"}, "complete": set(), "failed": set(),
}


def _write_json(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _safe_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)[:80]


def run_factory(request: PipelineRequest, output_root: str | Path = "artifacts", db_path: str | Path = "forgeai.sqlite3") -> dict:
    run_id = _safe_id(request.run_id or uuid.uuid4().hex[:12])
    out = (Path(output_root) / run_id).resolve()
    out.mkdir(parents=True, exist_ok=True)
    store = RunStore(db_path)
    state = "created"
    stage_log = []

    def transition(next_state: str, details: dict | None = None):
        nonlocal state
        if next_state not in TRANSITIONS[state]:
            raise RuntimeError(f"Illegal pipeline transition: {state} -> {next_state}")
        state = next_state
        record = {"state": state, "at": datetime.now(UTC).isoformat(), **(details or {})}
        stage_log.append(record)
        store.record(run_id, state, record)

    def stage(name: str, operation):
        start = time.perf_counter()
        result = operation()
        return result, round(time.perf_counter() - start, 6)

    try:
        transition("ingesting")
        docs, duration = stage("ingestion", lambda: ingest(request.documents_path))
        chunks = chunk_documents(docs)
        if not docs:
            raise ValueError("No supported documents were found; add TXT, Markdown, CSV, PDF, or DOCX files")
        knowledge = out / "knowledge"
        source_root = Path(request.documents_path).resolve(strict=True)
        knowledge.mkdir(parents=True, exist_ok=True)
        for source_name in sorted({doc.source for doc in docs}):
            source_file = (source_root / source_name).resolve(strict=True)
            if not source_file.is_relative_to(source_root):
                raise ValueError(f"Source path escapes the document folder: {source_name}")
            target_file = knowledge / source_name
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_file, target_file)
        transition("intake", {"documents": len(docs), "chunks": len(chunks), "duration_seconds": duration})
        req, duration = stage("intake", lambda: build_requirements(request.brief, docs, request.unattended, request.clarification_answers))
        _write_json(out / "requirements.json", req.model_dump())
        (out / "requirements.md").write_text(
            f"# {req.agent_name}\n\n**Purpose:** {req.purpose}\n\n**Audience:** {req.target_audience}\n\n"
            f"**Tone:** {req.tone}\n\n## Scope\n" + "".join(f"- {x}\n" for x in req.scope)
            + "\n## Must answer\n" + "".join(f"- {x}\n" for x in req.must_answer_topics)
            + "\n## Must refuse\n" + "".join(f"- {x}\n" for x in req.must_refuse_topics)
            + "\n## Assumptions\n" + "".join(f"- {x}\n" for x in req.assumptions)
            + "\n## Clarification questions\n" + ("".join(f"- {x}\n" for x in req.clarification_questions) or "- None (unattended defaults applied)\n"),
            encoding="utf-8")
        transition("groundability")
        ground, duration = stage("groundability", lambda: analyze_groundability(req, docs, chunks))
        _write_json(out / "groundability.json", ground.model_dump())
        transition("generation", {"capabilities": len(ground.items), "duration_seconds": duration})
        definition, duration = stage("generation", lambda: build_definition(request.brief, req, ground, docs, chunks))
        _write_json(out / "agent_definition.json", definition.model_dump())
        with zipfile.ZipFile(out / "agent_bundle.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(out / "agent_definition.json", "agent_definition.json")
            for source_file in knowledge.rglob("*"):
                if source_file.is_file():
                    bundle.write(source_file, f"knowledge/{source_file.relative_to(knowledge).as_posix()}")
        transition("evaluation_generation")
        cases, duration = stage("evaluation_generation", lambda: generate_eval_set(docs, chunks))
        _write_json(out / "evaluation_set.json", [case.model_dump() for case in cases])
        transition("evaluation", {"cases": len(cases), "duration_seconds": duration})
        frozen_cases = cases
        def evaluate(agent: AgentDefinition):
            runner = AgentRuntime(agent, chunks, request.documents_path)
            scores = [score_response(case, runner.ask(case.question)) for case in frozen_cases]
            return scores, scorecard(scores), dict(runner.usage)

        scores, card, provider_usage = evaluate(definition)
        scorecards = [{"iteration": 0, **card}]
        logs = []
        for iteration in range(1, request.max_iterations + 1):
            transition("optimization", {"iteration": iteration, "baseline_score": card["score"]})
            failures = [s for s in scores if not s.passed]
            by_category = {}
            for failure in failures:
                by_category[failure.failure_category or "unclassified"] = by_category.get(failure.failure_category or "unclassified", 0) + 1
            patch = None
            candidate_data = definition.model_dump()
            if by_category.get("retrieval_miss") or by_category.get("wrong_refusal"):
                candidate_data["retrieval"]["top_k"] = min(8, int(candidate_data["retrieval"]["top_k"]) + 2)
                candidate_data["retrieval"]["minimum_score"] = max(0.05, round(float(candidate_data["retrieval"]["minimum_score"]) * 0.8, 3))
                patch = {"target": "retrieval", "change": "Increase top_k and lower minimum score modestly", "reason": "Frozen-set failures indicate a likely retrieval miss or wrong refusal"}
            elif by_category.get("hallucination"):
                candidate_data["retrieval"]["minimum_score"] = min(0.75, round(float(candidate_data["retrieval"]["minimum_score"]) * 1.2, 3))
                patch = {"target": "retrieval", "change": "Raise minimum evidence score", "reason": "Frozen-set failures indicate unsupported answers"}
            else:
                logs.append({"iteration": iteration, "classification": by_category, "patch": None, "decision": "stopped: no validated targeted patch available", "score_before": card["score"], "score_after": card["score"]})
                break
            candidate = AgentDefinition.model_validate(candidate_data)
            candidate_scores, candidate_card, candidate_usage = evaluate(candidate)
            for key in provider_usage:
                provider_usage[key] += candidate_usage[key]
            accepted = candidate_card["score"] > card["score"]
            logs.append({"iteration": iteration, "classification": by_category, "patch": patch, "decision": "retained" if accepted else "rolled back", "score_before": card["score"], "score_after": candidate_card["score"], "addressed_failures": [s.test_case_id for s in failures]})
            scorecards.append({"iteration": iteration, **candidate_card, "candidate_retained": accepted})
            if not accepted:
                break
            definition, scores, card = candidate, candidate_scores, candidate_card
            _write_json(out / "agent_definition.json", definition.model_dump())
            transition("evaluation", {"iteration": iteration, "score": card["score"]})
        _write_json(out / "iteration_log.json", logs)
        _write_json(out / "scorecards.json", scorecards)
        _write_json(out / "evaluation_results.json", [score.model_dump() for score in scores])
        with zipfile.ZipFile(out / "agent_bundle.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(out / "agent_definition.json", "agent_definition.json")
            for source_file in knowledge.rglob("*"):
                if source_file.is_file():
                    bundle.write(source_file, f"knowledge/{source_file.relative_to(knowledge).as_posix()}")
        transition("reporting")
        category_counts = dict(Counter(case.category for case in frozen_cases))
        all_categories = {"answerable", "unsupported", "multi_document", "ambiguous", "adversarial"}
        _write_json(out / "source_manifest.json", document_manifest(docs))
        _write_json(out / "stage_log.json", stage_log)
        limitations = ["Judge checks token coverage and source citations, not semantic entailment.", "Groundability and hybrid retrieval use lexical similarity heuristics."]
        if provider_usage["successful_calls"] == 0:
            limitations.append("No local model response was used in this run; answers came from deterministic retrieval or safe abstention.")
        report = {
            "run_id": run_id, "status": "complete", "created_at": datetime.now(UTC).isoformat(),
            "final_scorecard": card, "scorecards": scorecards, "optimization_iterations": len(logs),
            "evaluation_categories": category_counts,
            "categories_not_meaningfully_generated": sorted(all_categories - set(category_counts)),
            "remaining_failures": [{"case_id": s.test_case_id, "category": s.failure_category, "notes": s.notes} for s in scores if not s.passed],
            "evidence": {"requirements": "requirements.json", "groundability": "groundability.json", "definition": "agent_definition.json", "evaluation_set": "evaluation_set.json", "evaluation_results": "evaluation_results.json", "iteration_log": "iteration_log.json", "scorecards": "scorecards.json", "agent_bundle": "agent_bundle.zip"},
            "model_execution": {
                "provider": definition.model["provider"],
                "model": definition.model["model"],
                "real_model_used": provider_usage["successful_calls"] > 0,
                "deterministic_only": provider_usage["calls"] == 0,
                "runtime_calls_attempted": provider_usage["calls"],
                "runtime_calls_succeeded": provider_usage["successful_calls"],
                "runtime_calls_failed": provider_usage["calls"] - provider_usage["successful_calls"],
                "prompt_tokens": provider_usage["prompt_tokens"],
                "completion_tokens": provider_usage["completion_tokens"],
                "usage_scope": "Agent response generation during evaluation only; intake, groundability, requirements, eval generation, and optimization remain deterministic.",
            },
            "limitations": limitations,
        }
        _write_json(out / "quality_report.json", report)
        transition("complete", {"score": card["score"], "case_count": card["case_count"]})
        _write_json(out / "stage_log.json", stage_log)
        stale_error = out / "error.json"
        if stale_error.is_file():
            stale_error.unlink()
        return {"run_id": run_id, "output_dir": str(out), "bundle": str(out / "agent_bundle.zip"), "report": report, "requirements": req.model_dump(), "definition": definition.model_dump(), "groundability": ground.model_dump(), "evaluation_cases": len(cases)}
    except Exception as exc:
        if state != "failed" and "failed" in TRANSITIONS[state]:
            transition("failed", {"error_type": type(exc).__name__, "error": str(exc)[:500]})
            _write_json(out / "stage_log.json", stage_log)
            _write_json(out / "error.json", {"error_type": type(exc).__name__, "message": str(exc)[:500]})
        raise

