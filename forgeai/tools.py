"""Four bounded tools; uploaded text can never call them directly."""

from __future__ import annotations

import ast
import csv
import datetime as dt
import json
import math
import operator
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOOL_REGISTRY = {
    "csv_lookup": {"description": "Look up an exact row or field in a configured CSV", "tags": ["catalog", "inventory", "structured_lookup"], "input_schema": {"type": "object", "required": ["path", "key", "value"], "properties": {"path": "string", "key": "string", "value": "string"}}, "output_schema": {"type": "array", "items": "row mapping"}, "timeout_seconds": 2, "errors": ["unknown key", "invalid CSV", "file unavailable"]},
    "calculator": {"description": "Evaluate a bounded arithmetic expression", "tags": ["arithmetic", "calculation", "totals"], "input_schema": {"type": "object", "required": ["expression"], "properties": {"expression": "string"}}, "output_schema": {"type": "number"}, "timeout_seconds": 1, "errors": ["unsupported syntax", "range exceeded", "division by zero"]},
    "current_date": {"description": "Return the current UTC date", "tags": ["current_date", "today", "date"], "input_schema": {"type": "object", "required": []}, "output_schema": {"type": "string", "format": "date"}, "timeout_seconds": 1, "errors": ["system clock unavailable"]},
    "public_weather": {"description": "Get current conditions from Open-Meteo", "tags": ["weather", "forecast", "temperature"], "input_schema": {"type": "object", "required": ["latitude", "longitude"], "properties": {"latitude": "number", "longitude": "number"}}, "output_schema": {"type": "object", "properties": ["current", "latitude", "longitude"]}, "timeout_seconds": 5, "errors": ["invalid coordinates", "API timeout", "API response invalid"]},
}


def safe_calculate(expression: str) -> float:
    if len(expression) > 200:
        raise ValueError("Expression is too long")
    tree = ast.parse(expression, mode="eval")
    allowed: dict[type[ast.AST], Any] = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
    }

    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in allowed:
            return allowed[type(node.op)](visit(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in allowed:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 8:
                raise ValueError("Exponent limit exceeded")
            result = allowed[type(node.op)](left, right)
            if not math.isfinite(result) or abs(result) > 1e100:
                raise ValueError("Result out of permitted range")
            return result
        raise ValueError("Only basic arithmetic is permitted")

    return visit(tree)


def csv_lookup(path: str | Path, key: str, value: str, allowed_root: str | Path | None = None) -> list[dict[str, str]]:
    if allowed_root is None:
        raise ValueError("CSV lookup requires a configured knowledge root")
    base = Path(allowed_root).resolve(strict=True)
    candidate = Path(path).resolve(strict=True)
    if not candidate.is_relative_to(base) or not candidate.is_file() or candidate.suffix.lower() != ".csv":
        raise ValueError("CSV lookup path must stay inside the configured knowledge root")
    with candidate.open("r", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if key not in (reader.fieldnames or []):
            raise ValueError("Unknown CSV key column")
        return [row for row in reader if row.get(key, "").casefold() == value.casefold()]


def current_date() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def public_weather(latitude: float, longitude: float, timeout: float = 5.0) -> dict[str, Any]:
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Coordinates are out of range")
    query = urllib.parse.urlencode({"latitude": latitude, "longitude": longitude, "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m"})
    url = "https://api.open-meteo.com/v1/forecast?" + query
    request = urllib.request.Request(url, headers={"User-Agent": "ForgeAI/0.1"})
    class ApprovedRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if urllib.parse.urlparse(newurl).hostname != "api.open-meteo.com":
                raise ValueError("Weather API redirect to an unapproved host was blocked")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(ApprovedRedirect())
    with opener.open(request, timeout=timeout) as response:
        if urllib.parse.urlparse(response.url).hostname != "api.open-meteo.com":
            raise ValueError("Unexpected weather API redirect")
        return json.loads(response.read(100_000))


def execute_tool(name: str, arguments: dict[str, Any], allowed_root: str | Path | None = None) -> Any:
    """Dispatch only registry members and validate their bounded argument shapes."""
    if name not in TOOL_REGISTRY:
        raise ValueError("Tool is not registered")
    schema = TOOL_REGISTRY[name]["input_schema"]
    required = schema["required"]
    properties = schema.get("properties", {})
    if not isinstance(arguments, dict) or any(key not in arguments for key in required) or set(arguments) - set(properties):
        raise ValueError("Tool arguments do not match the required input schema")
    if name == "csv_lookup":
        return csv_lookup(arguments["path"], arguments["key"], arguments["value"], allowed_root)
    if name == "calculator":
        return safe_calculate(arguments["expression"])
    if name == "current_date":
        return current_date()
    return public_weather(float(arguments["latitude"]), float(arguments["longitude"]))

