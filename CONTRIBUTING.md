# Contributing

## Setup

```bash
make setup    # uv sync + enable pre-commit hooks
make check    # ruff, format check and mypy (same as CI)
make test     # unit tests
```

Without `make` (Windows), run the `uv run ...` commands from the Makefile directly.

## Workflow

- `main` always stays working; no direct pushes.
- Every piece of work lives on its own branch: `feat/...`, `fix/...`, `chore/...`, `docs/...`.
- Changes arrive through pull requests and are merged only when CI is green.
- Renames, logic changes and formatting fixes go into **separate** commits.

## Commit messages

English, imperative mood, short subject; the body explains **why**. Follow
[Conventional Commits](https://www.conventionalcommits.org/).

```
type(scope): short subject

Why this was done and, if relevant, how it affects the results.
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `style`, `ci`.

## Language policy (ADR-0006)

- **English:** identifiers, code comments, commit messages, pull requests, issues, README and
  other documentation.
- **Turkish:** docstrings and ADRs (`docs/adr/`), because they are written for the course instructor
  and the team.

## Code rules

- Every behaviour change comes with a test. A change that affects results (F1 etc.) says so in the
  PR description.
- A significant technical decision is recorded as an ADR using `docs/adr/0000-sablon.md`.
- No secrets (API keys, passwords) in commits; use `.env`.
