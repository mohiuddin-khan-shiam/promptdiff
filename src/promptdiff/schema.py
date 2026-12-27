"""Zero-dependency JSON Schema subset validator and structural JSON diff engine."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SchemaViolation:
    """Single validation violation against a JSON schema."""

    path: str
    message: str
    keyword: str

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message, "keyword": self.keyword}


@dataclass(frozen=True)
class JsonDiffEntry:
    """Single structural difference between two JSON values."""

    path: str
    kind: str  # "added" | "removed" | "changed" | "type_changed"
    base_value: Any = None
    candidate_value: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "base": self.base_value,
            "candidate": self.candidate_value,
        }


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _matches_type(value: Any, expected_type: str) -> bool:
    if expected_type == "null":
        return value is None
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return (isinstance(value, (int, float))) and not isinstance(value, bool)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "object":
        return isinstance(value, dict)
    return False


def _validate_node(
    value: Any,
    schema: dict[str, Any],
    path: str,
    violations: list[SchemaViolation],
) -> None:
    expected_type = schema.get("type")
    if expected_type is not None:
        allowed_types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_matches_type(value, t) for t in allowed_types):
            violations.append(
                SchemaViolation(
                    path=path,
                    message=(
                        f"expected type {' | '.join(str(t) for t in allowed_types)}, "
                        f"got {_json_type_name(value)}"
                    ),
                    keyword="type",
                )
            )
            return

    if "const" in schema and (value != schema["const"] or type(value) is not type(schema["const"])):
        violations.append(
            SchemaViolation(
                path=path,
                message=f"expected constant {schema['const']!r}, got {value!r}",
                keyword="const",
            )
        )

    if "enum" in schema:
        enum_values = schema["enum"]
        if isinstance(enum_values, list) and not any(
            value == opt and type(value) is type(opt) for opt in enum_values
        ):
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"value {value!r} is not in enum {enum_values!r}",
                    keyword="enum",
                )
            )

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"string length {len(value)} < minLength {schema['minLength']}",
                    keyword="minLength",
                )
            )
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"string length {len(value)} > maxLength {schema['maxLength']}",
                    keyword="maxLength",
                )
            )
        if "pattern" in schema:
            pattern = schema["pattern"]
            try:
                if re.search(pattern, value) is None:
                    violations.append(
                        SchemaViolation(
                            path=path,
                            message=f"string {value!r} does not match pattern {pattern!r}",
                            keyword="pattern",
                        )
                    )
            except re.error as exc:
                violations.append(
                    SchemaViolation(
                        path=path,
                        message=f"invalid schema regex pattern {pattern!r}: {exc}",
                        keyword="pattern",
                    )
                )

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"value {value} < minimum {schema['minimum']}",
                    keyword="minimum",
                )
            )
        if "maximum" in schema and value > schema["maximum"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"value {value} > maximum {schema['maximum']}",
                    keyword="maximum",
                )
            )
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"value {value} <= exclusiveMinimum {schema['exclusiveMinimum']}",
                    keyword="exclusiveMinimum",
                )
            )
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"value {value} >= exclusiveMaximum {schema['exclusiveMaximum']}",
                    keyword="exclusiveMaximum",
                )
            )

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"array length {len(value)} < minItems {schema['minItems']}",
                    keyword="minItems",
                )
            )
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"array length {len(value)} > maxItems {schema['maxItems']}",
                    keyword="maxItems",
                )
            )
        if schema.get("uniqueItems") is True:
            seen: list[str] = []
            for item in value:
                encoded = json.dumps(item, sort_keys=True)
                if encoded in seen:
                    violations.append(
                        SchemaViolation(
                            path=path,
                            message="array contains duplicate items",
                            keyword="uniqueItems",
                        )
                    )
                    break
                seen.append(encoded)
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(value):
                _validate_node(item, item_schema, f"{path}[{idx}]", violations)

    if isinstance(value, dict):
        required = schema.get("required")
        if isinstance(required, list):
            for key in required:
                if key not in value:
                    violations.append(
                        SchemaViolation(
                            path=f"{path}.{key}",
                            message=f"missing required property {key!r}",
                            keyword="required",
                        )
                    )

        properties = schema.get("properties")
        props_dict = properties if isinstance(properties, dict) else {}
        for key, prop_schema in props_dict.items():
            if key in value and isinstance(prop_schema, dict):
                _validate_node(value[key], prop_schema, f"{path}.{key}", violations)

        additional = schema.get("additionalProperties", True)
        if additional is False:
            for key in value:
                if key not in props_dict:
                    violations.append(
                        SchemaViolation(
                            path=f"{path}.{key}",
                            message=f"additional property {key!r} is not allowed",
                            keyword="additionalProperties",
                        )
                    )
        elif isinstance(additional, dict):
            for key, item_val in value.items():
                if key not in props_dict:
                    _validate_node(item_val, additional, f"{path}.{key}", violations)

    any_of = schema.get("anyOf")
    if isinstance(any_of, list) and any_of:
        matched = False
        for branch in any_of:
            if isinstance(branch, dict):
                branch_violations: list[SchemaViolation] = []
                _validate_node(value, branch, path, branch_violations)
                if not branch_violations:
                    matched = True
                    break
        if not matched:
            violations.append(
                SchemaViolation(
                    path=path,
                    message="value does not match any schema in anyOf",
                    keyword="anyOf",
                )
            )

    one_of = schema.get("oneOf")
    if isinstance(one_of, list) and one_of:
        matches = 0
        for branch in one_of:
            if isinstance(branch, dict):
                branch_violations = []
                _validate_node(value, branch, path, branch_violations)
                if not branch_violations:
                    matches += 1
        if matches != 1:
            violations.append(
                SchemaViolation(
                    path=path,
                    message=f"value matched {matches} schemas in oneOf (expected exactly 1)",
                    keyword="oneOf",
                )
            )


def validate_json_schema(data: Any, schema: dict[str, Any]) -> list[SchemaViolation]:
    """Validate parsed JSON ``data`` against a JSON Schema subset dictionary."""
    violations: list[SchemaViolation] = []
    _validate_node(data, schema, "$", violations)
    return violations


def parse_json_text(text: str) -> tuple[Any | None, str | None]:
    """Parse JSON safely, returning ``(data, error_message)``."""
    if not text.strip():
        return None, "input is empty; expected valid JSON"
    try:
        return json.loads(text), None
    except json.JSONDecodeError as exc:
        return None, f"malformed JSON at line {exc.lineno} column {exc.colno}: {exc.msg}"


def diff_json_values(base: Any, candidate: Any, path: str = "$") -> list[JsonDiffEntry]:
    """Compute a structural diff between two parsed JSON values."""
    diffs: list[JsonDiffEntry] = []
    if type(base) is not type(candidate) and _json_type_name(base) != _json_type_name(candidate):
        diffs.append(
            JsonDiffEntry(
                path=path,
                kind="type_changed",
                base_value=base,
                candidate_value=candidate,
            )
        )
        return diffs

    if isinstance(base, dict) and isinstance(candidate, dict):
        all_keys = sorted(set(base.keys()) | set(candidate.keys()))
        for key in all_keys:
            child_path = f"{path}.{key}"
            if key not in base:
                diffs.append(
                    JsonDiffEntry(path=child_path, kind="added", candidate_value=candidate[key])
                )
            elif key not in candidate:
                diffs.append(JsonDiffEntry(path=child_path, kind="removed", base_value=base[key]))
            else:
                diffs.extend(diff_json_values(base[key], candidate[key], child_path))
        return diffs

    if isinstance(base, list) and isinstance(candidate, list):
        max_len = max(len(base), len(candidate))
        for idx in range(max_len):
            child_path = f"{path}[{idx}]"
            if idx >= len(base):
                diffs.append(
                    JsonDiffEntry(path=child_path, kind="added", candidate_value=candidate[idx])
                )
            elif idx >= len(candidate):
                diffs.append(JsonDiffEntry(path=child_path, kind="removed", base_value=base[idx]))
            else:
                diffs.extend(diff_json_values(base[idx], candidate[idx], child_path))
        return diffs

    if base != candidate:
        diffs.append(
            JsonDiffEntry(path=path, kind="changed", base_value=base, candidate_value=candidate)
        )
    return diffs
