"""Tests for zero-dependency JSON Schema validator and structural diff."""

from __future__ import annotations

from promptdiff.schema import diff_json_values, parse_json_text, validate_json_schema


def test_parse_json_text_valid_empty_and_malformed() -> None:
    data, err = parse_json_text('{"ok": true}')
    assert err is None
    assert data == {"ok": True}

    data, err = parse_json_text("   \n  ")
    assert data is None
    assert err is not None and "empty" in err

    data, err = parse_json_text('{"broken": [1, 2}')
    assert data is None
    assert err is not None and "malformed JSON" in err


def test_validate_json_schema_bool_is_not_integer_or_number() -> None:
    schema = {"type": "integer"}
    violations = validate_json_schema(True, schema)
    assert len(violations) == 1
    assert violations[0].keyword == "type"

    num_violations = validate_json_schema(False, {"type": "number"})
    assert len(num_violations) == 1


def test_validate_json_schema_complex_object() -> None:
    schema = {
        "type": "object",
        "required": ["id", "status", "items"],
        "additionalProperties": False,
        "properties": {
            "id": {"type": "string", "pattern": "^ORD-[0-9]{4}$"},
            "status": {"type": "string", "enum": ["open", "closed"]},
            "score": {"type": "number", "minimum": 0, "maximum": 1},
            "items": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {
                    "type": "object",
                    "required": ["sku", "qty"],
                    "properties": {
                        "sku": {"type": "string", "minLength": 2},
                        "qty": {"type": "integer", "minimum": 1},
                    },
                },
            },
        },
    }

    valid = {
        "id": "ORD-1234",
        "status": "open",
        "score": 0.75,
        "items": [{"sku": "AB", "qty": 2}],
    }
    assert validate_json_schema(valid, schema) == []

    invalid = {
        "id": "BAD",
        "status": "pending",
        "score": 1.5,
        "extra": True,
        "items": [{"sku": "A", "qty": 0}, {"sku": "A", "qty": 0}],
    }
    violations = validate_json_schema(invalid, schema)
    keywords = {v.keyword for v in violations}
    assert {"pattern", "enum", "maximum", "additionalProperties", "uniqueItems"} <= keywords
    assert {"minLength", "minimum"} <= keywords


def test_validate_json_schema_one_of_and_any_of() -> None:
    schema = {
        "oneOf": [
            {"type": "string", "minLength": 5},
            {"type": "integer", "minimum": 10},
        ]
    }
    assert validate_json_schema("hello", schema) == []
    assert validate_json_schema(12, schema) == []
    assert len(validate_json_schema(3, schema)) == 1

    any_schema = {"anyOf": [{"type": "null"}, {"type": "string"}]}
    assert validate_json_schema(None, any_schema) == []
    assert validate_json_schema("abc", any_schema) == []
    assert len(validate_json_schema(42, any_schema)) == 1


def test_diff_json_values_structural() -> None:
    base = {"a": 1, "b": "old", "c": [1, 2], "drop": True}
    cand = {"a": 1, "b": "new", "c": [1, 2, 3], "added": "x"}
    entries = diff_json_values(base, cand)
    by_path = {e.path: e.kind for e in entries}
    assert by_path == {
        "$.added": "added",
        "$.b": "changed",
        "$.c[2]": "added",
        "$.drop": "removed",
    }

    type_entries = diff_json_values({"x": 1}, {"x": "1"})
    assert len(type_entries) == 1
    assert type_entries[0].kind == "type_changed"
