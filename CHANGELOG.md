# Changelog

All notable changes to `promptdiff` will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-27

### Added
- Zero-dependency Python 3.10+ package (`hatchling`, `src/promptdiff/` layout).
- CLI commands: `init`, `diff`, `test`, `score`, and `--version`.
- Offline token estimator and token-delta reporting.
- Text similarity scoring: exact/normalized match, word-level Jaccard, and ROUGE-L (precision/recall/F1 + LCS).
- JSON Schema subset validator and structural JSON diff engine.
- Rubric evaluator for keywords, regex rules, token bounds, similarity gates, and JSON/schema validation.
- Deterministic offline mock runner with safe `{{var}}` substitution and SHA-256 response selection.
- Output formatters for `terminal`, `json`, `markdown`, and `sarif` (SARIF 2.1.0).
- Example prompt/schema/suite fixtures and full unit/integration/CLI test suite.
- GitHub Actions CI (`pytest`, `ruff`, `mypy`) and scheduled maintenance check workflow.
