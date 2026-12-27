"""Offline deterministic mock runner for reproducible prompt regression suites.

No network requests or external SDKs are ever used. Prompts are rendered using
safe string substitution and mapped to deterministic fixture outputs via literal
strings, fixture files, or SHA-256 keyed response pools.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class MockRunnerError(RuntimeError):
    """Raised when the mock runner cannot produce an output for a case."""


def render_prompt_template(template: str, variables: dict[str, Any] | None = None) -> str:
    """Replace ``{{key}}`` placeholders without executing arbitrary expressions."""
    if not variables:
        return template
    rendered = template
    for key, value in variables.items():
        rendered = rendered.replace("{{" + str(key) + "}}", str(value))
    return rendered


def run_mock_case(
    case: dict[str, Any],
    *,
    base_dir: Path,
    defaults: dict[str, Any] | None = None,
) -> str:
    """Produce a deterministic candidate output string for a single suite case.

    Resolution order:
    1. ``actual`` (inline string)
    2. ``actual_file`` (path relative to ``base_dir``)
    3. ``mock.response`` (inline string or JSON object/list serialized cleanly)
    4. ``mock.responses`` (non-empty list, selected deterministically via SHA-256
       of rendered prompt + optional ``mock.seed``)
    5. ``mock.echo_template`` (simple template using ``{{prompt}}`` and case variables)
    6. Fallback deterministic digest stub if ``mock`` is empty or ``mode == "digest"``.
    """
    if "actual" in case:
        actual = case["actual"]
        return (
            json.dumps(actual, indent=2, sort_keys=True) if not isinstance(actual, str) else actual
        )

    if "actual_file" in case:
        file_path = base_dir / str(case["actual_file"])
        if not file_path.is_file():
            raise MockRunnerError(f"actual_file not found: {file_path}")
        return file_path.read_text(encoding="utf-8")

    prompt_text = str(case.get("prompt", ""))
    if "prompt_file" in case:
        prompt_path = base_dir / str(case["prompt_file"])
        if not prompt_path.is_file():
            raise MockRunnerError(f"prompt_file not found: {prompt_path}")
        prompt_text = prompt_path.read_text(encoding="utf-8")

    variables = case.get("variables")
    if isinstance(variables, dict):
        prompt_text = render_prompt_template(prompt_text, variables)

    mock_cfg = case.get("mock")
    if not isinstance(mock_cfg, dict):
        mock_cfg = {}
    default_mock = (defaults or {}).get("mock")
    if isinstance(default_mock, dict):
        merged = dict(default_mock)
        merged.update(mock_cfg)
        mock_cfg = merged

    if "response" in mock_cfg:
        resp = mock_cfg["response"]
        return json.dumps(resp, indent=2, sort_keys=True) if not isinstance(resp, str) else resp

    responses = mock_cfg.get("responses")
    if isinstance(responses, list) and responses:
        seed = str(mock_cfg.get("seed", "promptdiff"))
        digest = hashlib.sha256(f"{seed}:{prompt_text}".encode()).digest()
        idx = int.from_bytes(digest[:4], "big") % len(responses)
        chosen = responses[idx]
        return (
            json.dumps(chosen, indent=2, sort_keys=True) if not isinstance(chosen, str) else chosen
        )

    if "echo_template" in mock_cfg:
        ctx = dict(variables) if isinstance(variables, dict) else {}
        ctx["prompt"] = prompt_text
        return render_prompt_template(str(mock_cfg["echo_template"]), ctx)

    digest_hex = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()[:12]
    return f"[mock:{digest_hex}] {prompt_text.strip()}"
