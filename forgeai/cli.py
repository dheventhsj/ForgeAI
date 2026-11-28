"""Command line entry point for running the factory and produced agents."""

from __future__ import annotations

import argparse
import json

from forgeai.ingestion import chunk_documents, ingest
from forgeai.orchestrator import run_factory
from forgeai.runtime import AgentRuntime
from forgeai.schemas import PipelineRequest


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(prog="forgeai", description="Build and evaluate source-grounded agents")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Build an agent from a brief and document folder")
    run.add_argument("--brief", required=True)
    run.add_argument("--documents", required=True)
    run.add_argument("--output", default="artifacts")
    run.add_argument("--run-id")
    run.add_argument("--interactive", action="store_true")
    run.add_argument("--max-iterations", type=int, default=3)
    chat = sub.add_parser("chat", help="Run a previously generated agent")
    chat.add_argument("--agent")
    chat.add_argument("--documents")
    chat.add_argument("--bundle")
    args = parser.parse_args(argv)

    if args.command == "run":
        request = PipelineRequest(brief=args.brief, documents_path=args.documents, unattended=not args.interactive, max_iterations=args.max_iterations, run_id=args.run_id)
        if args.interactive:
            docs = ingest(args.documents)
            from forgeai.intake import build_requirements
            req = build_requirements(args.brief, docs, unattended=False)
            answers = {}
            for question in req.clarification_questions:
                print(question)
                answers[question] = input("Your answer: ")
            request = PipelineRequest(brief=args.brief, documents_path=args.documents, unattended=False, max_iterations=args.max_iterations, run_id=args.run_id, clarification_answers=answers)
        result = run_factory(request, output_root=args.output)
        print(json.dumps({"run_id": result["run_id"], "output_dir": result["output_dir"], "score": result["report"]["final_scorecard"], "bundle": result["bundle"]}, indent=2))
        return
    if args.bundle:
        if args.agent or args.documents:
            parser.error("Use --bundle alone, or provide both --agent and --documents")
        runtime = AgentRuntime.from_bundle(args.bundle)
    else:
        if not args.agent or not args.documents:
            parser.error("chat requires --bundle or both --agent and --documents")
        docs = ingest(args.documents)
        runtime = AgentRuntime.load(args.agent, chunk_documents(docs), args.documents)
    print(f"{runtime.definition.name}. Type /exit to quit.")
    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if question.lower() in {"/exit", "/quit"}:
            return
        response = runtime.ask(question)
        print(f"\nAgent: {response.answer}")


if __name__ == "__main__":
    main()

