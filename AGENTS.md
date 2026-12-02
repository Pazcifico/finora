# Permanent Development Rules

## Scope

These rules apply to all Finora implementation work. The first stage establishes architecture only; do not add unplanned domain features.

## Engineering

- Use TypeScript strict mode in the frontend and Python 3.11 type hints in the backend.
- Keep modules small and responsibilities explicit.
- Avoid abstractions that are not needed by a current requirement.
- Reuse established project patterns instead of introducing parallel patterns.
- Update documentation when architecture or setup changes.
- Never present unexecuted tests as passing.

## Backend

- FastAPI routes belong in versioned API modules under `app/`.
- Pydantic validates external input.
- SQLAlchemy owns database access and Alembic owns migrations.
- Use parameterized SQLAlchemy queries only.
- Use `Decimal` for financial calculations and PostgreSQL `NUMERIC` for stored monetary values.
- Never store passwords or secrets in plain text or source control.
- Use environment variables and `.env.example` for configuration.
- Apply least privilege and tenant isolation when authentication is implemented.

## Frontend

- Components must be reusable and typed.
- Use TanStack Query for server state.
- Use React Router for navigation.
- Use i18next for user-facing text in English and Portuguese.
- Do not mix BRL, USD, or EUR values without explicit conversion and source currency metadata.
- Preserve responsive behavior and keyboard accessibility.
- Use Lucide icons and existing design patterns.

## Security

- Restrict CORS origins explicitly.
- Never use real financial information in demo mode.
- Never implement custom cryptography.
- Never log secrets or authorization tokens.
- Validate every external input on the backend.
- Review configuration changes for secret exposure.

## Quality

- Run focused tests before and after behavioral changes.
- Run backend Ruff and MyPy before completion.
- Run frontend lint, tests, and build before completion.
- Docker validation is required when Docker Desktop is available.
- Do not change dependencies to incompatible major versions without documenting the decision.

## Git

- Never commit `.env`, credentials, private keys, database dumps, or generated build output.
- Keep commits and changes focused.
- Do not rewrite history or discard unrelated user changes.

## Dependencies

- Do not install global tools without explicit authorization.
- Prefer pinned versions for reproducible builds.
- Use stable compatible versions and document major dependency decisions.
