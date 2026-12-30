# AGENTS.md — Project Overview, Engineering Rules & Coding Standards

This document defines the collaboration workflow, architecture conventions, and Python/SQL standards for all work in `ping-and-ring`.

---

## 0. Project Overview & Structure

**`ping-and-ring`** is an autonomous AI agent supporting both text chat (`ping`) and real-time voice calling (`ring`), built on Python 3.13+, LangGraph, FastAPI, and PostgreSQL (`pgvector` + SQL).

```text
ping-and-ring/
├── src/ping_and_ring/
│   ├── agent/
│   │   ├── model_garden/   # LLM/provider wrappers and model selection
│   │   ├── prompts/        # System and sub-agent prompt templates
│   │   ├── sub_agents/     # Ping (text) and Ring (voice) sub-agent graphs
│   │   └── ...             # graph.py, nodes.py, edges.py, state.py, tools.py, schema.py, ping_and_ring_agent.py
│   ├── configs/            # YAML configuration (config.yaml, logging.yaml)
│   ├── constants/          # Project-wide constants
│   ├── db/                 # Async PostgreSQL engine, query/service layer, and SQL DDL/DML (sql/ddl/, sql/dml/)
│   ├── rag/                # Document processing, pgvector store, and RAG pipeline
│   ├── utils/              # Shared helpers, custom exceptions, and logging
│   ├── config.py           # Settings & secret loaders
│   ├── schema.py           # Top-level shared schemas
│   └── main.py             # Application entry point
├── scripts/                # Dev/studio scripts, DB bootstrap SQL (enable_pgvector.sql), and one-off/seed DMLs (scripts/sql/)
├── data/                   # Reference datasets and KB docs
├── scratch/                # Scratch scripts and TODO.md
├── tests/                  # Pytest unit and integration tests
├── references/             # Reference materials
├── artifacts/              # Generated outputs (do not store source datasets or KB docs here)
├── .github/                # CI/workflow definitions
├── Dockerfile              # Container image definition
├── langgraph.json          # LangGraph CLI/server graph configuration
├── Makefile                # Cross-platform dev, lint, format, test, and run shortcuts
├── pyproject.toml          # Dependencies, ruff/pytest config, and CLI entry points
├── .pre-commit-config.yaml # Pre-commit hooks
└── .env.example            # Required environment variable template
```

---

## 1. Collaboration & Workflow (Always Follow)

- **Discuss → Plan → Step-by-step**:
  1. **Discuss first**: Before implementing non-trivial changes (new schemas, tools, state changes, or multi-file refactors), align on requirements, edge cases, and trade-offs.
  2. **Draft a phased plan**: Propose an ordered plan (e.g., Phase 1, Phase 2, ...) and wait for approval before writing code.
  3. **Implement one piece at a time**: Execute one approved step/phase at a time, verify it works, and confirm before moving to the next.
- **Evolving `AGENTS.md`**: Whenever a new convention, guardrail, or architectural pattern is agreed upon during discussion, propose the exact rule addition and ask for user confirmation before updating `AGENTS.md`.
- **Backlog tracking (`scratch/TODO.md`)**: Maintain `scratch/TODO.md` in tabular format (`TODO`, `Completed`, and `Removed` tables with `S.No | Title | Details | Priority`). Record newly discussed, deferred, or skipped tasks in `TODO`, and append newly completed items to the bottom of `Completed`.

---

## 2. Architecture & Code Organization

- **Class-based encapsulation**: Group related functions into cohesive domain/service classes (e.g., `PostgresDatabase`, `VectorStore`, `CatalogAndPricingService`, `CustomerVerificationService`, `OrderSupportService`) rather than leaving loose module-level functions.
- **Chronological ordering**: Order classes, methods, and file sections in execution/lifecycle order (e.g., setup/resources → core flow → post-processing/cleanup, or Tier 0 → Tier 1 → Tier 2) so any reader can follow how the code works top-to-bottom at a glance.
- **Numbered section dividers**: Use clear `# 1. ...`, `# 2. ...` section headers in multi-section modules (e.g., `state.py`, `tools.py`).
- **Keep production code clean of dev helpers**: Place development, studio, or one-off scripts in `scripts/` (e.g., `scripts/studio.py`), never in `src/ping_and_ring/`.
- **Directory conventions**: Keep source/reference datasets and KB docs in `data/`, not `artifacts/`.
- **Zero dead code**: Remove unused imports, unused parameters, and obsolete helpers promptly.

---

## 3. Python 3.13+ Coding Standards

- **Modern type annotations**:
  - Annotate all function/method parameters and return types.
  - Use built-in generics and union syntax (`str | None`, `list[str]`, `dict[str, Any]`) rather than legacy `typing.Optional`, `List`, or `Dict`.
- **Google-style docstrings**:
  - Include a concise module-level docstring, class docstring, and function/method docstring in every Python file, written in **Google style** (`Args:`, `Returns:`, `Raises:` where applicable).
- **Clean control flow & DRY**:
  - Use **early returns** and shallow nesting (validate inputs, lockouts, and auth tiers at the top of methods).
  - Extract shared helpers or data-driven mappings instead of duplicating `if/elif` blocks.
  - Use `Decimal` for all INR/currency math—never `float` arithmetic.
- **Async & resource safety**:
  - Keep database, vector store, and LLM calls `async` end-to-end; never block the event loop with sync I/O inside `async` functions.
  - Guard lazy singletons with `asyncio.Lock` and provide a clean `dispose()` / teardown method.
  - On Windows CLI scripts using async `psycopg`, pass `loop_factory=asyncio.SelectorEventLoop`.
- **Paths, errors & logging**:
  - Use `pathlib.Path` instead of string path concatenation.
  - Catch specific exceptions (never bare `except:`), log via `get_logger(...)` (never `print()` in `src/`), and raise `AgentException` or return structured error payloads—never swallow errors silently.
- **Config-driven setup**:
  - Keep settings in `src/ping_and_ring/configs/config.yaml` and secrets in `SecretSettings`; use explicit builders like `URL.create(...)` over ad-hoc string concatenation.

---

## 4. LangGraph, State & Security Guardrails

- **Minimal, documented subgraph state**:
  - Only share parent state keys with sub-agents (`PingAgentState`, `RingAgentState`) when required, and document *why* each shared key exists in the class docstring.
  - Keep parent-only flow flags (such as `escalate_to_human`) on the parent state (`PingAndRingAgentState`).
- **Traceability tags**: Tag subgraphs (`sub_agent:ping`, `sub_agent:ring`) for LangSmith trace filtering.
- **Pydantic schemas in `schema.py`**:
  - Define structured models and strict field types (`IndianMobile`, `EmailStr`, `CustomerVerification`, `HandoffSummary`) as Pydantic `BaseModel`s in `agent/schema.py`.
  - Store `.model_dump()` `dict`s in LangGraph `TypedDict` state (not raw `BaseModel` instances) for clean checkpointer serialization.
- **Customer verification & PII protection (Doc 06)**:
  - Enforce Tier 0 / Tier 1 / Tier 2 verification rules strictly; mask full street address, email, and phone until Tier 2 succeeds, and lock out after 2 consecutive failed attempts.
  - Never log or request card numbers, CVVs, UPI PINs, net-banking passwords, or bank OTPs.

---

## 5. SQL & PostgreSQL Conventions

- **DDL, DML & bootstrap SQL organization**:
  - Keep one DDL file per table under `src/ping_and_ring/db/sql/ddl/<schema>/<table>.sql`, and project DML files under `src/ping_and_ring/db/sql/dml/`.
  - Keep one-off DB-admin/bootstrap scripts (such as `enable_pgvector.sql`) and one-off/seed DMLs under `scripts/sql/` (and clean up temporary seed scripts if requested).
- **Schema documentation**: Include `COMMENT ON TABLE` and `COMMENT ON COLUMN` descriptions on every table and column.
- **Idempotency & safety**:
  - Use `CREATE SCHEMA IF NOT EXISTS`, `CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, and `ON CONFLICT DO NOTHING`.
  - Always use parameterized SQL (`sqlalchemy.text` with `:param` bindings)—never interpolate user input into SQL.
  - Build optional `WHERE` predicates dynamically in Python instead of `(:param IS NOT NULL AND ...)` to avoid `psycopg.errors.AmbiguousParameter`.
- **Clear engine naming**: Name DB accessors unambiguously by purpose (e.g., `get_sql_engine` vs. `get_vector_engine`).

---

## 6. Tooling & Verification

- **Package & command runner**: Always use `uv run` to execute scripts/tests, `uv add` for runtime dependencies, and `uv add --dev` for development dependencies.
- **Formatting & linting**: Follow `pyproject.toml` `ruff` settings (`target-version = "py313"`, `line-length = 120`, `select = ["E", "F", "I", "UP"]`, `ignore = ["E501"]`). Use `make lint-fix` → `make format` → `make check` (or the underlying `uv run ruff` / `uv run pytest` commands).
- **Testing**: Add and run `pytest` tests in `tests/` for new tools, state transitions, and edge cases before wrapping up.
