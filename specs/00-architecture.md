# Spec 00: Base Architecture and Setup for NexoFlow

## 1. Overview
NexoFlow is an enterprise-grade Agentic Workflow Orchestration engine in Python featuring native Human-in-the-Loop checkpoints and Model Context Protocol (MCP) server integrations.

## 2. Tech Stack
- **Language:** Python 3.12+
- **Package Manager:** `uv` (or `pip` with `pyproject.toml`)
- **Web API:** FastAPI + Uvicorn (100% async)
- **Data Modeling & Validation:** Pydantic v2 (`pydantic`, `pydantic-settings`)
- **Database:** PostgreSQL + SQLAlchemy 2.0 (async) + Alembic
- **Testing & Code Quality:** `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `mypy` (strict mode)

## 3. Directory Structure
```text
nexo-flow/
├── .kilo/
│   └── rules/                 # Engineering & Clean Code rules (SDD + TDD)
├── specs/                     # Technical specifications
├── src/
│   └── nexoflow/
│       ├── __init__.py
│       ├── main.py            # FastAPI entrypoint and /health route
│       ├── config.py          # Configuration via Pydantic Settings
│       ├── iam/               # Identity, auth, RBAC, multi-tenancy (Spec 01)
│       ├── workflows/         # Workflow graph domain & validation (Spec 02)
│       ├── registries/        # LLM, Skills, and MCP server registries (Specs 03–05)
│       ├── engine/            # Execution engine + HITL checkpoints (Specs 06–07)
│       ├── execution/         # MCP runtime, agent executor, online evals (Specs 08–09, 11)
│       └── telemetry/         # Observability & FinOps (Spec 10)
└── tests/
    ├── unit/                  # Pure domain unit tests
    └── integration/           # API, database, and MCP integration tests
```

Each bounded context internally follows the `domain/` / `application/` / `infrastructure/` layering defined in `specs/00b-system-architecture.md` §1.2.

## 4. Code Quality & Tooling Configuration (`pyproject.toml`)
- **`mypy`:** Must run with `strict = true` targeting `src/nexoflow`.
- **`ruff`:** Must enable linter rules `E`, `F`, `I`, `N`, `UP`, `B`, `SIM`, `C90`, and `PL` with the following strict thresholds enforced on `src/`:
  - `PLR0915` (`max-statements = 12`) to ensure every function/method stays under 15 LOC.
  - `PLR0913` (`max-args = 4`) to prevent bloated function signatures.
  - `PLR2004` to forbid magic numbers/values and enforce named `UPPER_SNAKE_CASE` constants.
  - `C901` (`max-complexity = 5`) to enforce low cyclomatic complexity and guard clauses.
- **`pytest`:** Must configure `asyncio_mode = "auto"` and `pythonpath = ["src"]`.

## 5. Acceptance Criteria (TDD)
1. `pyproject.toml` declares all production and dev dependencies (`fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `sqlalchemy`, `asyncpg`, `alembic`, `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `mypy`) and configures `pytest`, `ruff`, and `mypy` according to Section 4.
2. `nexoflow.config` defines a `Settings` class (`BaseSettings`) loading `APP_NAME: str = "NexoFlow"`, `ENV: str = "development"`, and `DATABASE_URL: str` with safe defaults for local/test execution, plus a cached `get_settings()` factory function.
3. `nexoflow.main` exposes a `create_app()` factory and `app` instance with a `GET /health` endpoint returning HTTP `200` and JSON payload `{"status": "ok", "service": "NexoFlow"}`.
4. All domain packages (`domain`, `engine`, `mcp`, `agents`) contain valid `__init__.py` files and follow the strict layer boundaries defined in `.kilo/rules/`.
5. Running `pytest`, `mypy src`, and `ruff check src tests` succeeds with zero errors or warnings.
