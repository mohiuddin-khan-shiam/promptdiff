# Contributing to `promptdiff`

Thank you for contributing!

## Principles

1. **Zero mandatory runtime dependencies.** Keep `src/promptdiff/` pure Python 3.10+ stdlib.
2. **Typed and tested.** Maintain `mypy --strict` compatibility and add unit or CLI tests for behavior changes.
3. **Deterministic offline execution.** Tests must never call external LLM APIs or require network access.

## Local Workflow

```bash
uv pip install -e ".[dev]"
pytest
ruff check .
ruff format --check .
mypy src
```

## Pull Requests

- Keep changes focused and small.
- Describe the motivation, behavioral impact, and verification commands run.
- Update `CHANGELOG.md` and `README.md` when changing CLI flags, schemas, or output formats.
