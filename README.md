# NexoFlow

**NexoFlow** is a multi-tenant enterprise workflow orchestration engine built in Python. It combines deterministic state-machine execution, durable database-backed queuing, audited Human-in-the-Loop (HITL) approval checkpoints, pluggable external business connectors, and granular execution tracing.

---

## Key Capabilities

- **Multi-Tenant Identity & RBAC (`iam`):** Organization-scoped isolation, Argon2 password hashing, JWT authentication, role-based permissions (`OWNER`, `BUILDER`, `APPROVER`), and machine API keys (`nx_live_...`).
- **Modular Monolith Architecture:** Cleanly separated bounded contexts (`iam`, `workflows`, `registries`, `engine`, `execution`, `telemetry`) enforcing strict dependency inversion (`domain/` and `application/` have zero framework coupling).
- **Crash-Resilient Execution Engine:** Asynchronous state machine backed by PostgreSQL (`FOR UPDATE SKIP LOCKED` with heartbeat leases) and step-level JSONB snapshots.
- **Human-in-the-Loop (HITL) Governance:** Native workflow suspension (`WAITING_HUMAN`), single-use approval tokens, SLA expiration tracking, and audited human decisions.
- **Security & FinOps Guardrails:** AES-256-GCM envelope encryption for third-party credentials, tool-level Access Control Lists (ACLs), and pre-flight spending circuit breakers.

---

## Tech Stack

- **Backend:** Python 3.12+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0 (async), Alembic
- **Database:** PostgreSQL 16 (`asyncpg`; `aiosqlite` for fast integration testing)
- **Quality & Testing:** `pytest`, `pytest-asyncio`, `mypy --strict`, `ruff` (enforcing cyclomatic complexity ≤ 5 and functions < 15 LOC)
- **Frontend (Planned):** Next.js 15, TypeScript, React Flow (`@xyflow/react`), Tailwind CSS

---

## Project Structure

```text
nexo-flow/
├── .kilo/rules/       # Spec-Driven & Clean Code engineering rules
├── specs/             # Technical specifications & system architecture blueprints
├── src/
│   └── nexoflow/
│       ├── iam/       # Identity, authentication, multi-tenancy, and RBAC
│       ├── config.py  # Pydantic Settings configuration
│       └── main.py    # FastAPI application entrypoint
└── tests/
    ├── unit/          # Pure domain & service unit tests
    └── integration/   # API & persistence integration tests
```

---

## Running Locally

### 1. Install Dependencies
```bash
uv sync
```

### 2. Run Test Suite & Static Analysis
```bash
uv run pytest
uv run mypy src
uv run ruff check src tests
```

### 3. Start Development Server
```bash
uv run uvicorn nexoflow.main:app --reload
```
Interactive API documentation is available at `http://localhost:8000/docs`.

---

## License

This project is licensed under the [MIT License](LICENSE).
