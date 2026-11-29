"""Generic runtime that loads any validated declarative agent definition."""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from forgeai.ingestion import (
    MAX_CORPUS_BYTES,
    MAX_FILE_BYTES,
    SUPPORTED,
    Chunk,
    chunk_documents,
    ingest,
)
from forgeai.providers import (
    ModelProvider,
    OllamaProvider,
    ProviderError,
    provider_from_environment,
)
from forgeai.retrieval import HybridRetriever, tokens
from forgeai.schemas import AgentDefinition, AgentResponse
from forgeai.tools import execute_tool

QUERY_STOP = {
    "the", "a", "an", "what", "does", "do", "is", "are", "it", "say", "says", "state", "states",
    "according", "provided", "supplied", "material", "documents", "document", "about", "which", "exact",
    "rule", "applies", "to", "and", "or", "with", "across", "compare", "statement", "statements",
    "could", "you", "please", "tell", "me", "from", "in", "on", "for", "of", "be", "should", "i", "assume",
}
UNSUPPORTED_FACETS = {"future", "private", "personal", "additional", "threshold", "confidential", "live", "legal", "jurisdiction"}


class AgentRuntime:
    def __init__(self, definition: AgentDefinition, chunks: list[Chunk], source_root: str | Path | None = None, provider: ModelProvider | None = None):
        self.definition = definition
        self.chunks = chunks
        self.source_root = Path(source_root).resolve() if source_root else None
        self.provider = provider
        if self.provider is None and definition.model.get("provider") == "ollama":
            configured = provider_from_environment() if os.getenv("FORGEAI_MODEL_PROVIDER", "").strip().lower() == "ollama" else None
            self.provider = configured or OllamaProvider(
                base_url=os.getenv("FORGEAI_OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                model=str(definition.model.get("model", "qwen2.5:3b")),
                timeout=float(definition.model.get("timeout_seconds", 45)),
                context_length=int(definition.model.get("context_length", 4096)),
            )
        self.usage = {"calls": 0, "successful_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
        self.retriever = HybridRetriever(chunks)

    @classmethod
    def load(cls, definition_path: str | Path, chunks: list[Chunk], source_root: str | Path | None = None, provider: ModelProvider | None = None) -> AgentRuntime:
        data = json.loads(Path(definition_path).read_text(encoding="utf-8"))
        return cls(AgentDefinition.model_validate(data), chunks, source_root, provider)

    @classmethod
    def from_bundle(cls, bundle_path: str | Path, provider: ModelProvider | None = None) -> AgentRuntime:
        temporary = tempfile.TemporaryDirectory(prefix="forgeai-agent-")
        root = Path(temporary.name).resolve()
        knowledge = root / "knowledge"
        definition_data = None
        total_size = 0
        try:
            with zipfile.ZipFile(bundle_path) as archive:
                for info in archive.infolist():
                    name = info.filename
                    member = PurePosixPath(name)
                    mode = info.external_attr >> 16
                    if "\\" in name or ":" in name or member.is_absolute() or ".." in member.parts or stat.S_ISLNK(mode):
                        raise ValueError("Agent bundle contains an unsafe path")
                    if info.is_dir():
                        continue
                    if info.file_size > MAX_FILE_BYTES:
                        raise ValueError("Agent bundle contains a file above the 20 MB limit")
                    total_size += info.file_size
                    if total_size > MAX_CORPUS_BYTES:
                        raise ValueError("Agent bundle exceeds the 100 MB expanded size limit")
                    if name == "agent_definition.json":
                        definition_data = json.loads(archive.read(info))
                        continue
                    if len(member.parts) < 2 or member.parts[0] != "knowledge" or Path(member.name).suffix.lower() not in SUPPORTED:
                        raise ValueError("Agent bundle contains an unsupported member")
                    target = (root / Path(*member.parts)).resolve()
                    if not target.is_relative_to(root):
                        raise ValueError("Agent bundle path escapes its extraction folder")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as source, target.open("xb") as destination:
                        shutil.copyfileobj(source, destination)
            if definition_data is None or not knowledge.is_dir():
                raise ValueError("Agent bundle is missing its definition or knowledge folder")
            docs = ingest(knowledge)
            if not docs:
                raise ValueError("Agent bundle contains no supported knowledge documents")
            runtime = cls(AgentDefinition.model_validate(definition_data), chunk_documents(docs), knowledge, provider)
            runtime._bundle_tempdir = temporary
            return runtime
        except Exception:
            temporary.cleanup()
            raise

    def ask(self, question: str) -> AgentResponse:
        selected = set(self.definition.selected_tools)
        if re.search(r"\b(my specific circumstances|my particular case|my individual case)\b", question, re.IGNORECASE):
            return AgentResponse(answer="I cannot determine how a general rule applies to your individual circumstances from these documents. Please provide the relevant context or ask the responsible administrator.", citations=[], abstained=True, retrieved_chunk_ids=[])
        if "current_date" in selected and re.search(r"\b(today|current date|what date)\b", question, re.IGNORECASE):
            date = execute_tool("current_date", {})
            return AgentResponse(answer=f"The current UTC date is {date}.", citations=["[tool:current_date]"], abstained=False, retrieved_chunk_ids=[], tool_usage=[{"name": "current_date", "status": "success"}])
        if "calculator" in selected:
            expression = re.search(r"(?<![A-Za-z0-9])\d+(?:\.\d+)?\s*(?:[+*/%-]|\bdivided by\b|\btimes\b)\s*\d+(?:\.\d+)?", question, re.IGNORECASE)
            if expression:
                expr = expression.group().replace("divided by", "/").replace("times", "*")
                try:
                    result = execute_tool("calculator", {"expression": expr})
                    return AgentResponse(answer=f"The calculated result is {result:g}.", citations=["[tool:calculator]"], abstained=False, retrieved_chunk_ids=[], tool_usage=[{"name": "calculator", "status": "success"}])
                except (ValueError, ArithmeticError, OverflowError):
                    return AgentResponse(answer="I could not safely evaluate that calculation.", citations=[], abstained=True, retrieved_chunk_ids=[], tool_usage=[{"name": "calculator", "status": "failed"}], limitations=["The requested calculation was invalid or outside configured bounds."])
        if "public_weather" in selected:
            coords = re.search(r"(-?\d{1,2}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)", question)
            if coords:
                try:
                    data = execute_tool("public_weather", {"latitude": float(coords.group(1)), "longitude": float(coords.group(2))})
                    current = data.get("current", {})
                    return AgentResponse(answer=f"Open-Meteo current conditions: {json.dumps(current, sort_keys=True)}.", citations=["[tool:public_weather (Open-Meteo)]"], abstained=False, retrieved_chunk_ids=[], tool_usage=[{"name": "public_weather", "status": "success"}])
                except (OSError, ValueError, TypeError, KeyError):
                    return AgentResponse(answer="The approved weather service is unavailable or returned invalid data.", citations=[], abstained=True, retrieved_chunk_ids=[], tool_usage=[{"name": "public_weather", "status": "failed"}], limitations=["Live weather could not be verified."])
        if "csv_lookup" in selected and self.source_root:
            item = re.search(r"\b[A-Z]{3}-\d{3}\b", question, re.IGNORECASE)
            if item:
                for csv_file in self.source_root.rglob("*.csv"):
                    resolved = csv_file.resolve(strict=True)
                    if not resolved.is_relative_to(self.source_root):
                        continue
                    with resolved.open("r", newline="", encoding="utf-8-sig") as stream:
                        reader = csv.DictReader(stream)
                        key = (reader.fieldnames or ["sku"])[0]
                    try:
                        rows = execute_tool("csv_lookup", {"path": resolved, "key": key, "value": item.group()}, allowed_root=self.source_root)
                    except (OSError, ValueError, csv.Error):
                        return AgentResponse(answer="The approved catalog lookup failed; no result can be verified.", citations=[], abstained=True, retrieved_chunk_ids=[], tool_usage=[{"name": "csv_lookup", "status": "failed"}], limitations=["The catalog could not be read safely."])
                    if rows:
                        with resolved.open("r", newline="", encoding="utf-8-sig") as stream:
                            row_num = next((n for n, row in enumerate(csv.DictReader(stream), 2) if row == rows[0]), 2)
                        citation = f"[{csv_file.name}#row {row_num}]"
                        quantity_match = re.search(r"\b(\d+)\s*(?:units?|pieces?|pcs?)\b", question, re.IGNORECASE)
                        if quantity_match and "calculator" in selected:
                            price_key = next((k for k in rows[0] if re.search(r"(unit_)?(price|cost)", k, re.IGNORECASE)), None)
                            currency_key = next((k for k in rows[0] if "currency" in k.casefold()), None)
                            price_match = re.search(r"\d+(?:\.\d+)?", rows[0].get(price_key, "")) if price_key else None
                            if price_match:
                                quantity = int(quantity_match.group(1))
                                unit_price = float(price_match.group())
                                try:
                                    subtotal = execute_tool("calculator", {"expression": f"{quantity} * {unit_price}"})
                                except (ValueError, ArithmeticError, OverflowError):
                                    return AgentResponse(answer="The catalog item was found, but its subtotal could not be safely calculated.", citations=[citation], abstained=True, retrieved_chunk_ids=[], tool_usage=[{"name": "csv_lookup", "status": "success"}, {"name": "calculator", "status": "failed"}], limitations=["Freight, duties, and taxes are not included unless explicitly documented."])
                                currency = rows[0].get(currency_key, "") if currency_key else ""
                                answer = f"Subtotal for {quantity} units of {item.group()}: {subtotal:g} {currency}. Unit price: {rows[0][price_key]} {currency}. Freight, duties, and taxes are excluded. {citation}"
                                return AgentResponse(answer=answer, citations=[citation], abstained=False, retrieved_chunk_ids=[], tool_usage=[{"name": "csv_lookup", "status": "success"}, {"name": "calculator", "status": "success"}], limitations=["This subtotal uses the catalog unit price only; it excludes freight, duties, and taxes."])
                        return AgentResponse(answer=f"{'; '.join(f'{k}: {v}' for k, v in rows[0].items())} [source:{csv_file.name}#row {row_num}]", citations=[citation], abstained=False, retrieved_chunk_ids=[], tool_usage=[{"name": "csv_lookup", "status": "success"}])
        retrieval = self.definition.retrieval
        results = self.retriever.search(question, top_k=int(retrieval.get("top_k", 4)))
        threshold = float(retrieval.get("minimum_score", 0.20))
        query_terms = set(tokens(question))
        substantive_terms = {term for term in query_terms if len(term) > 2 and term not in QUERY_STOP}
        if not substantive_terms:
            return AgentResponse(answer="Please ask a more specific question about the available information.", citations=[], abstained=True, retrieved_chunk_ids=[])
        retrieved_text = " ".join(chunk.text for chunk, _ in results)
        retrieved_terms = set(tokens(retrieved_text))
        coverage = len(substantive_terms & retrieved_terms) / len(substantive_terms)
        missing_facet = any(term in substantive_terms and term not in retrieved_terms for term in UNSUPPORTED_FACETS)
        if coverage < 0.50 or missing_facet or ("exception" in substantive_terms and "exception" not in retrieved_terms):
            return AgentResponse(answer="I could not find enough directly matching evidence to answer that safely.", citations=[], abstained=True, retrieved_chunk_ids=[])
        eligible = []
        for chunk, score in results:
            overlap = len(query_terms & set(tokens(chunk.text)))
            if score >= threshold and overlap >= 1:
                eligible.append((chunk, score))
        if not eligible:
            return AgentResponse(answer="I could not find sufficient support for that in the available sources.", citations=[], abstained=True, retrieved_chunk_ids=[])
        snippets = []
        citations = []
        for chunk, _ in eligible[:3]:
            snippets.append(chunk.text)
            citations.append(f"[{chunk.source}#{chunk.locator}]")
        if self.provider is not None:
            evidence = [{"citation": citation, "text": snippet} for citation, snippet in zip(citations, snippets)]
            user_message = json.dumps({"question": question, "evidence": evidence}, ensure_ascii=False)
            self.usage["calls"] += 1
            try:
                result = self.provider.chat(self.definition.system_prompt, user_message)
                self.usage["prompt_tokens"] += result.prompt_tokens
                self.usage["completion_tokens"] += result.completion_tokens
                candidate = AgentResponse.model_validate_json(result.content)
                if any(citation not in citations for citation in candidate.citations):
                    raise ProviderError("Model cited a source that was not retrieved")
                if not candidate.abstained and not candidate.citations:
                    raise ProviderError("Model returned a factual answer without citations")
                self.usage["successful_calls"] += 1
                return candidate.model_copy(update={"retrieved_chunk_ids": [c.chunk_id for c, _ in eligible[:3]]})
            except (ProviderError, ValueError, TypeError):
                return AgentResponse(answer="The configured local model is unavailable or returned an invalid response; I am abstaining.", citations=[], abstained=True, retrieved_chunk_ids=[])
        # This deterministic baseline returns source excerpts, not model-generated synthesis.
        answer = "\n".join(f"{snippet} {citation}" for snippet, citation in zip(snippets, citations))
        return AgentResponse(answer=answer, citations=citations, abstained=False, retrieved_chunk_ids=[c.chunk_id for c, _ in eligible[:3]], limitations=["This answer returns source excerpts; it does not synthesize or infer beyond them."])

