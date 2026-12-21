# Spec 11: Online Evals & Quality Guardrails (`execution.evals`)

## 1. Overview
This specification defines the inline evaluation engine (`execution.evals`) executed immediately after an `AGENT` node produces output and before the workflow transitions to the next edge. It supports deterministic rule assertions, LLM-as-a-Judge rubric scoring, and configurable fallback policies (`RETRY`, `ESCALATE_HUMAN`, `FAIL`).

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/execution/evals/
├── __init__.py
├── domain/
│   ├── models.py          # EvalPolicy, EvalRule, EvalResult, EvalFallbackAction
│   ├── rule_checker.py    # Pure deterministic assertions (regex, numeric bounds, allowed enums)
│   └── exceptions.py      # EvalThresholdFailedError
├── application/
│   ├── ports.py           # EvalPolicyRepository protocol
│   └── evaluator.py       # Inline eval runner (deterministic checks + LLM-as-a-Judge)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models (eval_policies)
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/eval-policies)
```

## 3. Domain Models & Evaluation Rules
1. **Fallback Actions (`EvalFallbackAction` Enum):** `FAIL_RUN`, `RETRY_WITH_FEEDBACK`, `ESCALATE_TO_HUMAN`.
2. **`EvalPolicy` (`Pydantic v2`):**
   - Fields: `id: UUID`, `organization_id: UUID`, `name: str`, `deterministic_rules: list[DeterministicRule] = []`, `judge_llm_model_id: UUID | None = None`, `judge_rubric: str | None = None`, `min_passing_score: float = 0.8`, `fallback_action: EvalFallbackAction = EvalFallbackAction.FAIL_RUN`, `max_eval_retries: int = 1`.
3. **Evaluation Pipeline (`evaluator.py`):**
   - **Step 1 (Deterministic Rules — Zero Token Cost):** Evaluates field constraints on agent output (e.g., `field="discount"`, `max_value=15`, `forbidden_patterns=["garanto retorno"]`). Any failure yields `score = 0.0` immediately without calling a judge LLM.
   - **Step 2 (LLM-as-a-Judge — Optional):** If deterministic rules pass and `judge_llm_model_id` is configured, calls the judge model (routed through the FinOps-guarded LLM Gateway) returning structured `{"score": float (0.0-1.0), "critique": str}`.
   - **Step 3 (Policy Enforcement):**
     - If `score >= min_passing_score`: Returns `EvalResult(passed=True, score=score)` and records an `EVAL_CHECK` span.
     - If `score < min_passing_score`: Triggers `RETRY_WITH_FEEDBACK` (re-invoking the agent with `critique` up to `max_eval_retries`), `ESCALATE_TO_HUMAN` (suspending run into `WAITING_HUMAN`), or `FAIL_RUN`.

## 4. API Endpoints (`prefix="/api/v1/eval-policies"`)
1. `POST /` (`OWNER` or `BUILDER`): Creates a reusable `EvalPolicy` (HTTP `201`).
2. `GET /` & `GET /{policy_id}` (Any authenticated role): Lists/fetches eval policies scoped by `AuthContext.organization_id`.
3. `PUT /{policy_id}` (`OWNER` or `BUILDER`): Updates rules, rubric, or `min_passing_score` (HTTP `200`).

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/execution/test_online_evals.py`):**
   - Verifies deterministic rule failures short-circuit before calling the judge LLM.
   - Tests all three fallback actions (`RETRY_WITH_FEEDBACK`, `ESCALATE_TO_HUMAN`, `FAIL_RUN`) when `score < min_passing_score`.
2. **Integration Tests (`tests/integration/execution/test_evals_router.py`):**
   - Tests CRUD endpoints for `EvalPolicy` and verifies `EVAL_CHECK` spans appear in `ExecutionTrace`.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
