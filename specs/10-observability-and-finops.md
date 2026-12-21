# Spec 10: Execution Observability & FinOps Token Budget Control (`telemetry`)

## 1. Overview
This specification defines the `telemetry` bounded context for **NexoFlow**. It provides granular OpenTelemetry-style execution tracing (`ExecutionTrace` and `StepSpan`) for every workflow run and node invocation, alongside a real-time **FinOps Circuit Breaker** (`OrganizationBudget`) that enforces monthly organization spending caps and per-workflow USD limits.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/telemetry/
├── __init__.py
├── domain/
│   ├── models.py          # ExecutionTrace, StepSpan, SpanType, OrganizationBudget, CostSummary
│   ├── calculator.py      # Pure USD cost calculation from TokenUsage + TokenPricing
│   └── exceptions.py      # MonthlyBudgetExceededError, WorkflowBudgetExceededError
├── application/
│   ├── ports.py           # TraceRepository, BudgetRepository protocols
│   ├── tracer.py          # Context-managed async trace & span recorder
│   └── finops_guard.py    # Pre-flight budget check & post-execution cost accumulator
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models (execution_traces, step_spans, org_budgets)
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/telemetry)
```
**Strict Rule:** `domain/` and `application/` must NEVER import `fastapi` or `sqlalchemy`.

## 3. Domain Models & FinOps Rules
1. **Tracing Models (`Pydantic v2`):**
   - `SpanType` Enum: `WORKFLOW_RUN`, `NODE_EXECUTION`, `LLM_CALL`, `MCP_TOOL_CALL`, `EVAL_CHECK`, `HUMAN_APPROVAL`.
   - `StepSpan`: `id: UUID`, `trace_id: UUID`, `parent_span_id: UUID | None`, `node_id: str | None`, `span_type: SpanType`, `name: str`, `input_snapshot: dict[str, Any]`, `output_snapshot: dict[str, Any]`, `token_usage: TokenUsage | None`, `cost_usd: Decimal = Decimal("0")`, `latency_ms: int`, `status: Literal["ok", "error", "waiting"]`, `started_at: datetime`.
   - `ExecutionTrace`: `id: UUID`, `organization_id: UUID`, `run_id: UUID`, `workflow_id: UUID`, `total_prompt_tokens: int`, `total_cached_tokens: int`, `total_completion_tokens: int`, `total_cost_usd: Decimal`, `spans: list[StepSpan]`.
2. **Exact Cost Formula (`calculator.py`):**
   - Non-cached input tokens = `prompt_tokens - cached_tokens`.
   - `cost_usd = ((non_cached_input * input_cost_per_1m) + (cached_tokens * cached_input_cost_per_1m) + (completion_tokens * output_cost_per_1m)) / 1_000_000` rounded to 6 decimal places (`ROUND_HALF_UP`).
3. **FinOps Circuit Breaker (`finops_guard.py`):**
   - `OrganizationBudget`: `organization_id: UUID`, `monthly_limit_usd: Decimal`, `current_month_spend_usd: Decimal`, `alert_threshold_pct: int = 80`, `hard_stop_enabled: bool = True`.
   - **Pre-Flight Check:** Invoked by the LLM Gateway before every LLM call. If `hard_stop_enabled` is `True` and `current_month_spend_usd >= monthly_limit_usd`, raises `MonthlyBudgetExceededError` immediately. Similarly, if `run_cost_usd >= workflow.budget_limit_usd`, raises `WorkflowBudgetExceededError`.
   - **Atomic Spend Increment:** Updates `current_month_spend_usd` atomically upon each LLM completion.

## 4. API Endpoints (`prefix="/api/v1/telemetry"`)
1. `GET /runs/{run_id}/trace` (Any authenticated role): Returns the complete `ExecutionTrace` with nested `StepSpans` and per-node cost/latency breakdown.
2. `GET /finops/summary` (`OWNER` or `BUILDER`): Returns current month spend, remaining budget, and cost grouped by workflow and LLM model.
3. `PUT /finops/budget` (`OWNER` only): Sets/updates `monthly_limit_usd`, `alert_threshold_pct`, and `hard_stop_enabled`.

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/telemetry/`):**
   - Validates exact 6-decimal USD cost calculation including `cached_tokens` discounts.
   - Verifies `finops_guard` raises `MonthlyBudgetExceededError` and `WorkflowBudgetExceededError` when limits are reached, and allows execution when `hard_stop_enabled=False`.
2. **Integration Tests (`tests/integration/telemetry/`):**
   - Verifies full trace persistence across multi-step runs and enforces `OWNER`-only access on `PUT /finops/budget`.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
