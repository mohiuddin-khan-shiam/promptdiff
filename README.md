# promptdiff

Zero-dependency regression testing and semantic diffing CLI for LLM prompts, JSON schemas, and structured model outputs.

`promptdiff` runs completely offline with Python 3.10+ stdlib only, making it fast, auditable, and easy to drop into CI pipelines that guard prompt changes before they reach production.

## Features

- **Golden snapshot locking** (`promptdiff init`, `promptdiff test --update-golden`)
- **Estimated token counts & deltas** (deterministic BPE-inspired heuristic, zero tokenizer download)
- **Zero-dependency JSON Schema subset validator** (`type`, `required`, `properties`, `additionalProperties`, `items`, `minItems`/`maxItems`/`uniqueItems`, `minLength`/`maxLength`, `pattern`, `minimum`/`maximum`, `enum`, `const`, `anyOf`, `oneOf`)
- **Structural JSON diff** (added, removed, changed, and type-changed paths)
- **Rubric evaluation** (required/forbidden keywords, regex match/exclude, token bounds, similarity thresholds)
- **Similarity metrics** (exact match, whitespace-normalized match, word-level Jaccard, token-level ROUGE-L precision/recall/F1)
- **Offline deterministic mock runner** (inline responses, fixture files, SHA-256 seeded response selection, safe `{{var}}` substitution)
- **CI-ready outputs** (`terminal`, `json`, `markdown`, and **SARIF 2.1.0**) with explicit exit codes (`0` pass, `1` regression, `2` input/usage error)

## Installation

```bash
pip install -e ".[dev]"
```

With `uv`:

```bash
uv venv
uv pip install -e ".[dev]"
```

## Quick Start

```bash
# 1. Scaffold a starter suite, JSON schema, and golden snapshot
promptdiff init --dir ./my-prompts

# 2. Run the bundled passing example suite
promptdiff test examples/suite.json

# 3. Export SARIF 2.1.0 from an intentionally failing regression suite (exit code 1)
promptdiff test examples/suite_regression.json --format sarif --output regression.sarif

# 4. Diff two prompt or structured output files with regression gates
promptdiff diff examples/base_prompt.txt examples/candidate_prompt.txt --max-token-delta 20 --min-rouge-l 0.6

# 5. Score expected vs. actual JSON structurally
promptdiff diff examples/expected_output.json examples/actual_output.json --json-diff --format markdown

# 6. Score two literal strings directly
promptdiff score --text "alpha beta gamma" "alpha beta delta" --format json
```

## CLI Exit Codes

| Exit Code | Meaning |
| --- | --- |
| `0` | All checks passed (or command completed successfully) |
| `1` | One or more assertions/thresholds regressed |
| `2` | Usage error, missing file, or malformed suite/JSON input |

## Project Layout

```text
promptdiff/
├── pyproject.toml
├── src/promptdiff/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── formatters.py
│   ├── mock_runner.py
│   ├── rubric.py
│   ├── schema.py
│   ├── similarity.py
│   ├── suite.py
│   └── tokens.py
├── tests/
└── examples/
```

## Development Checks

```bash
pytest
ruff check .
ruff format --check .
mypy src
```

## License

MIT © 2026 S. M. Mohiuddin Khan Shiam. See [LICENSE](LICENSE).
