"""Portable, validated data contracts used across the factory."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RequirementSet(StrictModel):
    agent_name: str = Field(min_length=1)
    purpose: str
    target_audience: str
    scope: list[str]
    tone: str
    must_answer_topics: list[str]
    must_refuse_topics: list[str]
    knowledge_sources: list[str]
    supported_capabilities: list[str]
    unsupported_capabilities: list[str]
    tool_requirements: list[str]
    output_expectations: list[str]
    assumptions: list[str]
    acceptance_criteria: list[str]
    clarification_questions: list[str] = Field(max_length=5)


class GroundabilityItem(StrictModel):
    requested_capability: str
    status: Literal["supported", "partial", "unsupported"]
    supporting_evidence: list[str]
    missing_evidence: list[str]
    confidence_limitations: list[str]
    recommended_handling: str


class GroundabilityReport(StrictModel):
    items: list[GroundabilityItem]
    contradictions: list[str]
    corpus_warnings: list[str]


class AgentDefinition(StrictModel):
    agent_id: str
    version: str
    name: str
    description: str
    system_prompt: str
    scope_boundaries: list[str]
    refusal_policy: list[str]
    knowledge_sources: list[dict[str, Any]]
    chunking: dict[str, int]
    retrieval: dict[str, Any]
    selected_tools: list[str]
    selected_tool_specs: dict[str, dict[str, Any]]
    tool_selection_rationale: dict[str, str] = Field(default_factory=dict)
    tool_permissions: dict[str, list[str]]
    model: dict[str, Any]
    output_contract: dict[str, Any]
    citation_requirements: dict[str, Any]
    error_handling: list[str]


class EvaluationCase(StrictModel):
    test_case_id: str
    question: str
    category: Literal[
        "answerable", "unsupported", "multi_document", "ambiguous", "adversarial"
    ]
    expected_behavior: str
    expected_key_facts: list[str]
    expected_source_documents: list[str]
    evidence_references: list[str]
    refusal_required: bool
    difficulty: Literal["easy", "medium", "hard"]
    scoring_criteria: list[str]


class AgentResponse(StrictModel):
    answer: str
    citations: list[str]
    abstained: bool
    retrieved_chunk_ids: list[str] = Field(default_factory=list)
    status: Literal["answered", "abstained", "error"] = "answered"
    tool_usage: list[dict[str, str]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def align_status_with_abstention(self):
        if self.status != "error":
            self.status = "abstained" if self.abstained else "answered"
        return self


class CaseScore(StrictModel):
    test_case_id: str
    grounded: bool
    correct: bool
    refusal_correct: bool
    passed: bool
    failure_category: str | None = None
    notes: list[str] = Field(default_factory=list)
    deterministic_checks: dict[str, bool] = Field(default_factory=dict)
    explanation: str = ""
    uncertainty: str = ""


class PipelineRequest(StrictModel):
    brief: str = Field(min_length=10, max_length=10_000)
    documents_path: str
    unattended: bool = True
    clarification_answers: dict[str, str] = Field(default_factory=dict, max_length=5)
    max_iterations: int = Field(default=3, ge=0, le=3)
    model_provider: Literal["deterministic", "ollama"] | None = None
    run_id: str | None = None


class ChatRequest(StrictModel):
    agent_path: str
    documents_path: str
    question: str = Field(min_length=1, max_length=5_000)

