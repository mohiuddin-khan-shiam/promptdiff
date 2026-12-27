# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `0.1.x` | Yes |

## Security Model

- `promptdiff` makes **no network requests** and performs **no dynamic code execution** (`eval`/`exec` are never used).
- Template substitution (`{{key}}`) performs literal string replacement only.
- Suite and schema files should still be treated as untrusted input in shared CI runners (review user-supplied regular expressions for potential catastrophic backtracking / ReDoS).

## Reporting a Vulnerability

Please do not open a public issue for security vulnerabilities. Report suspected issues privately through GitHub Security Advisories or contact the maintainer directly with reproduction steps and impact details. We aim to acknowledge reports within 72 hours.
