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
    run_started = time.perf_counter()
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
        (out / "input_brief.md").write_text(request.brief.strip() + "\n", encoding="utf-8")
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
        definition, duration = stage("generation", lambda: build_definition(request.brief, req, ground, docs, chunks, request.model_provider))
        _write_json(out / "agent_definition.json", definition.model_dump())
        with zipfile.ZipFile(out / "agent_bundle.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(out / "agent_definition.json", "agent_definition.json")
            for source_file in knowledge.rglob("*"):
                if source_file.is_file():
                    bundle.write(source_file, f"knowledge/{source_file.relative_to(knowledge).as_posix()}")
        transition("evaluation_generation")
        cases, duration = stage("evaluation_generation", lambda: generate_eval_set(docs, chunks, selected_tools=definition.selected_tools))
        _write_json(out / "evaluation_set.json", [case.model_dump() for case in cases])
        transition("evaluation", {"cases": len(cases), "duration_seconds": duration})
        frozen_cases = cases
        def evaluate(agent: AgentDefinition):
            runner = AgentRuntime(agent, chunks, request.documents_path)
            scores = []
            transcript = []
            for case in frozen_cases:
                response = runner.ask(case.question)
                score = score_response(case, response)
                scores.append(score)
                transcript.append({
                    "test_case_id": case.test_case_id,
                    "question": case.question,
                    "category": case.category,
                    "expected_key_facts": case.expected_key_facts,
                    "expected_source_documents": case.expected_source_documents,
                    "evidence_references": case.evidence_references,
                    "response": response.model_dump(),
                    "score": score.model_dump(),
                })
            return scores, scorecard(scores), dict(runner.usage), transcript

        scores, card, provider_usage, transcript = evaluate(definition)
        baseline_score = card["score"]
        scorecards = [{"iteration": 0, **card}]
        logs = []
        for iteration in range(1, request.max_iterations + 1):
            iteration_started = time.perf_counter()
            transition("optimization", {"iteration": iteration, "baseline_score": card["score"]})
            failures = [s for s in scores if not s.passed]
            by_category = {}
            for failure in failures:
                by_category[failure.failure_category or "unclassified"] = by_category.get(failure.failure_category or "unclassified", 0) + 1
            patch = None
            candidate_data = definition.model_dump()
            previous_version = definition.version
            version_parts = previous_version.split(".")
            try:
                version_parts[-1] = str(int(version_parts[-1]) + 1)
                next_version = ".".join(version_parts)
            except (ValueError, IndexError):
                next_version = f"{previous_version}-iteration-{iteration}"
            candidate_data["version"] = next_version
            if by_category.get("retrieval_miss"):
                candidate_data["retrieval"]["top_k"] = min(8, int(candidate_data["retrieval"]["top_k"]) + 2)
                candidate_data["retrieval"]["minimum_score"] = max(0.05, round(float(candidate_data["retrieval"]["minimum_score"]) * 0.8, 3))
                patch = {"target": "retrieval", "change": {"top_k": candidate_data["retrieval"]["top_k"], "minimum_score": candidate_data["retrieval"]["minimum_score"]}, "reason": "Answerable cases failed because relevant evidence was not retrieved."}
            elif by_category.get("wrong_refusal"):
                candidate_data["retrieval"]["top_k"] = min(8, int(candidate_data["retrieval"]["top_k"]) + 1)
                candidate_data["retrieval"]["minimum_score"] = max(0.05, round(float(candidate_data["retrieval"]["minimum_score"]) * 0.85, 3))
                patch = {"target": "retrieval", "change": {"top_k": candidate_data["retrieval"]["top_k"], "minimum_score": candidate_data["retrieval"]["minimum_score"]}, "reason": "The runtime abstained on an answerable case; modestly increase recall while retaining evidence thresholds."}
            elif by_category.get("hallucination"):
                candidate_data["retrieval"]["minimum_score"] = min(0.75, round(float(candidate_data["retrieval"]["minimum_score"]) * 1.2, 3))
                candidate_data["refusal_policy"].append("When the retrieved passages do not directly support the requested fact, explicitly abstain.")
                patch = {"target": "retrieval_and_refusal", "change": {"minimum_score": candidate_data["retrieval"]["minimum_score"], "added_refusal_rule": candidate_data["refusal_policy"][-1]}, "reason": "A refusal-required case received an unsupported assertion; strengthen the evidence gate and refusal rule."}
            elif by_category.get("prompt_defect"):
                candidate_data["system_prompt"] += "\nFor every factual statement, attach a citation to the retrieved source and locator; if that cannot be done, abstain."
                candidate_data["citation_requirements"]["required_for_factual_claims"] = True
                patch = {"target": "system_prompt", "change": {"appended_instruction": "Cite every factual statement or abstain.", "required_for_factual_claims": True}, "reason": "An answerable response failed the citation or response-contract check."}
            else:
                logs.append({"iteration": iteration, "previous_version": previous_version, "new_version": previous_version, "classification": by_category, "patch": None, "decision": "stopped: no validated targeted patch available", "score_before": card["score"], "score_after": card["score"], "regressions": [], "duration_seconds": round(time.perf_counter() - iteration_started, 6)})
                break
            candidate = AgentDefinition.model_validate(candidate_data)
            candidate_scores, candidate_card, candidate_usage, candidate_transcript = evaluate(candidate)
            for key in provider_usage:
                provider_usage[key] += candidate_usage[key]
            accepted = candidate_card["score"] > card["score"]
            previous_passed = {s.test_case_id for s in scores if s.passed}
            candidate_failed = {s.test_case_id for s in candidate_scores if not s.passed}
            regressions = sorted(previous_passed & candidate_failed)
            logs.append({"iteration": iteration, "previous_version": previous_version, "new_version": candidate.version, "classification": by_category, "patch": patch, "decision": "retained" if accepted else "rolled back", "score_before": card["score"], "score_after": candidate_card["score"], "addressed_failures": [s.test_case_id for s in failures], "regressions": regressions, "duration_seconds": round(time.perf_counter() - iteration_started, 6)})
            scorecards.append({"iteration": iteration, **candidate_card, "candidate_retained": accepted})
            if not accepted:
                break
            definition, scores, card, transcript = candidate, candidate_scores, candidate_card, candidate_transcript
            _write_json(out / "agent_definition.json", definition.model_dump())
            transition("evaluation", {"iteration": iteration, "score": card["score"]})
        _write_json(out / "iteration_log.json", logs)
        _write_json(out / "scorecards.json", scorecards)
        _write_json(out / "evaluation_results.json", [score.model_dump() for score in scores])
        _write_json(out / "evaluation_transcript.json", transcript)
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
        total_duration = round(time.perf_counter() - run_started, 6)
        limitations = ["Judge checks token coverage and source citations, not semantic entailment.", "Groundability and hybrid retrieval use lexical similarity heuristics."]
        if provider_usage["successful_calls"] == 0:
            limitations.append("No local model response was used in this run; answers came from deterministic retrieval or safe abstention.")
        report = {
            "run_id": run_id, "agent_name": req.agent_name, "status": "complete", "quality_status": "Passed with limitations" if not [s for s in scores if not s.passed] else "Requires further improvement", "created_at": datetime.now(UTC).isoformat(),
            "requested_capabilities": req.scope,
            "supported_capabilities": req.supported_capabilities,
            "unsupported_capabilities": req.unsupported_capabilities,
            "document_statistics": {"files": len({d.source for d in docs}), "source_records": len(docs), "chunks": len(chunks), "file_bytes": sum((source_root / name).stat().st_size for name in {d.source for d in docs})},
            "selected_tools": definition.selected_tools,
            "tool_selection_rationale": definition.tool_selection_rationale,
            "baseline_score": baseline_score,
            "final_scorecard": card, "scorecards": scorecards, "optimization_iterations": len(logs),
            "evaluation_categories": category_counts,
            "categories_not_meaningfully_generated": sorted(all_categories - set(category_counts)),
            "remaining_failures": [{"case_id": s.test_case_id, "category": s.failure_category, "notes": s.notes} for s in scores if not s.passed],
            "evidence": {"input_brief": "input_brief.md", "requirements": "requirements.json", "groundability": "groundability.json", "definition": "agent_definition.json", "evaluation_set": "evaluation_set.json", "evaluation_results": "evaluation_results.json", "evaluation_transcript": "evaluation_transcript.json", "iteration_log": "iteration_log.json", "scorecards": "scorecards.json", "quality_report_markdown": "quality_report.md", "agent_bundle": "agent_bundle.zip"},
            "execution_duration_seconds": total_duration,
            "execution_statistics": {"stage_count": len(stage_log), "optimization_attempts": len(logs), "resources": "Memory and CPU usage were not measured by this run."},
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
        report_markdown = (
            f"# ForgeAI quality report: {req.agent_name}\n\n"
            f"**Run:** `{run_id}`  \n**Status:** {report['quality_status']}  \n"
            f"**Score:** {card['passed']}/{card['case_count']} ({card['score']:.1%})  \n"
            f"**Duration:** {total_duration:.3f} seconds  \n**Provider:** {definition.model['provider']} / {definition.model['model']}\n\n"
            "## Requested capabilities\n" + "".join(f"- {item}\n" for item in req.scope) + "\n"
            "## Groundability\n" + "".join(f"- {item.requested_capability}: {item.status} — {item.recommended_handling}\n" for item in ground.items) + "\n"
            "## Selected tools\n" + ("".join(f"- {name}: {definition.tool_selection_rationale.get(name, '')}\n" for name in definition.selected_tools) or "- None\n") + "\n"
            "## Evaluation and optimization\n"
            f"- Cases: {len(frozen_cases)} ({', '.join(f'{k}: {v}' for k, v in category_counts.items())})\n"
            f"- Baseline score: {baseline_score:.1%}\n- Final score: {card['score']:.1%}\n"
            f"- Optimization attempts: {len(logs)}\n- Remaining failed cases: {card['failed']}\n\n"
            "## Limitations\n" + "".join(f"- {item}\n" for item in limitations) + "\n"
            "## Evidence files\n" + "".join(f"- `{name}`\n" for name in report["evidence"].values())
        )
        (out / "quality_report.md").write_text(report_markdown, encoding="utf-8")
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

