# Spec 06: Deterministic Workflow Execution Engine (`engine`)

## 1. Overview
This specification defines the core asynchronous state machine (`WorkflowEngine`) for **NexoFlow** (`engine` bounded context). It manages `WorkflowRun` lifecycles, shared execution context (`variables`), deterministic `ROUTER` rule evaluation, direct `ACTION` node invocation, and step transition dispatch.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/engine/
├── __init__.py
├── domain/
│   ├── models.py          # RunStatus enum, WorkflowRun, StepResult, RunContext
│   ├── evaluator.py       # Pure deterministic expression evaluator for ROUTER conditions
│   └── exceptions.py      # WorkflowNotPublishedError, MaxStepsExceededError, EdgeResolutionError
├── application/
│   ├── ports.py           # WorkflowRunRepository, NodeExecutorProtocol
│   └── runner.py          # Async state machine loop (start_run, step_execution, resolve_next_node)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models (workflow_runs)
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/runs)
```
**Strict Rule:** `domain/` and `application/` must NEVER import `fastapi` or `sqlalchemy`.

## 3. Domain Models & State Machine Rules
1. **Run Lifecycle States (`RunStatus` Enum):**
   - `PENDING` -> `RUNNING` -> `WAITING_HUMAN` -> `COMPLETED` / `FAILED` / `CANCELLED`.
2. **`WorkflowRun` (`Pydantic v2`):**
   - Fields: `id: UUID`, `organization_id: UUID`, `workflow_id: UUID`, `workflow_version: int`, `status: RunStatus`, `current_node_id: str | None`, `context_data: dict[str, Any]` (trigger payload + accumulated node outputs keyed by `node_id`), `error_message: str | None = None`, `started_at: datetime`, `finished_at: datetime | None = None`.
3. **Execution & Safety Rules:**
   - Only `published` workflows can be started; attempting to run a `draft` raises `WorkflowNotPublishedError` (HTTP `409`).
   - **Infinite Loop Protection:** Enforce `MAX_WORKFLOW_STEPS: Final[int] = 100` per run; exceeding this limit immediately transitions the run to `FAILED` with `MaxStepsExceededError`.
   - **Deterministic Router (`evaluator.py`):** Evaluates safe operators (`eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `contains`, `in`) against `context_data` using dot-notation paths (e.g., `"classify_node.output.amount"`). Never uses Python `eval()`.
   - When a node returns `status="WAITING_HUMAN"`, the runner persists the exact `current_node_id` and `context_data` snapshot and exits the execution loop cleanly.

## 4. API Endpoints (`prefix="/api/v1/runs"`)
1. `POST /workflows/{workflow_id}/runs` (`OWNER`, `BUILDER`, or `X-API-Key`): Starts a new execution with `{"input_data": dict[str, Any]}` (HTTP `201`).
2. `GET /` & `GET /{run_id}` (Any authenticated role): Lists/fetches runs and current `context_data` scoped by `AuthContext.organization_id`.
3. `POST /{run_id}/cancel` (`OWNER` or `BUILDER`): Transitions an active (`PENDING`/`RUNNING`/`WAITING_HUMAN`) run to `CANCELLED` (HTTP `200`).

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/engine/`):**
   - Evaluates all `ROUTER` operators safely with nested dot-paths and falls back to `default_edge_id`.
   - Executes a multi-node linear & branched graph end-to-end using mocked node executors.
   - Halts cleanly at `MAX_WORKFLOW_STEPS` on cyclic graphs and transitions to `FAILED`.
2. **Integration Tests (`tests/integration/engine/`):**
   - Rejects running `draft` workflows (HTTP `409`) and enforces strict `organization_id` isolation on `GET /runs`.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
