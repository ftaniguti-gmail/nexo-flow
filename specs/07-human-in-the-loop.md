# Spec 07: Human-in-the-Loop (HITL) Checkpoints & Audited Resume (`engine.hitl`)

## 1. Overview
This specification extends the workflow engine with **Human-in-the-Loop (HITL)** governance. It manages execution suspension at `HUMAN_APPROVAL` nodes (or tool-level approval gates), SLA expiration checks, single-use approval tokens, and audited human decisions (`APPROVE` / `REJECT`) that resume workflow execution.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/engine/hitl/
├── __init__.py
├── domain/
│   ├── models.py          # ApprovalStatus enum, ApprovalRequest, ApprovalDecision
│   └── exceptions.py      # ApprovalAlreadyResolvedError, ApprovalExpiredError, InvalidApprovalTokenError
├── application/
│   ├── ports.py           # ApprovalRepository protocol, RunResumerProtocol
│   └── services.py        # Use cases (create_checkpoint, submit_decision, expire_overdue_checkpoints)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models (approval_requests)
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/approvals)
```

## 3. Domain Models & Governance Rules
1. **`ApprovalStatus` Enum:** `PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`.
2. **`ApprovalRequest` (`Pydantic v2`):**
   - Fields: `id: UUID`, `organization_id: UUID`, `run_id: UUID`, `node_id: str`, `instructions: str`, `payload_snapshot: dict[str, Any]`, `status: ApprovalStatus = ApprovalStatus.PENDING`, `approval_token_hash: str`, `expires_at: datetime`, `decided_by_user_id: UUID | None = None`, `decision_comment: str | None = None`, `decided_at: datetime | None = None`.
3. **Business & Audit Rules:**
   - **Idempotency & Immutability:** Once an `ApprovalRequest` leaves `PENDING`, any subsequent decision attempt must raise `ApprovalAlreadyResolvedError` (HTTP `409`).
   - **SLA Expiration:** Submitting a decision past `expires_at` transitions the request to `EXPIRED`, marks the parent `WorkflowRun` as `FAILED` (`"Approval SLA expired"`), and raises `ApprovalExpiredError` (HTTP `410`).
   - **Resuming Execution:**
     - `APPROVED`: Records `decided_by_user_id`, injects `{"decision": "approved", "comment": ...}` into `run.context_data`, and triggers `RunResumerProtocol` along the `"approved"` outgoing edge.
     - `REJECTED`: Records `decided_by_user_id`, injects `{"decision": "rejected", "comment": ...}` into `run.context_data`, and routes along the `"rejected"` outgoing edge (or completes as rejected if no edge is attached).

## 4. API Endpoints (`prefix="/api/v1/approvals"`)
1. `GET /` (Any authenticated role): Lists pending/historical approval requests for `AuthContext.organization_id`.
2. `GET /{approval_id}` (Any authenticated role): Fetches full `payload_snapshot` and instructions for review.
3. `POST /{approval_id}/decide` (`OWNER`, `BUILDER`, or `APPROVER`):
   - **Input:** `{"decision": "APPROVED" | "REJECTED", "comment": str | None}`
   - **Output (HTTP `200`):** Updated `ApprovalRequest` + resumed `WorkflowRun` status.

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/engine/test_hitl.py`):**
   - Verifies `APPROVED` resumes the run on the `"approved"` edge and `REJECTED` routes to `"rejected"`.
   - Rejects double-decisions with `ApprovalAlreadyResolvedError` and expired requests with `ApprovalExpiredError`.
   - Records `decided_by_user_id` and `decided_at` accurately.
2. **Integration Tests (`tests/integration/engine/test_hitl_router.py`):**
   - Tests full pause-and-resume flow via HTTP endpoints, verifying `APPROVER` role can decide while cross-org users receive HTTP `404`.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
