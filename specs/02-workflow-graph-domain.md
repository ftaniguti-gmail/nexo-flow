# Spec 02: Workflow Graph Domain & Validation (`workflows`)

## 1. Overview
This specification defines the pure domain models and structural validation rules for **NexoFlow** workflows (`workflows` bounded context). It establishes the versioned graph contract (`WorkflowDefinition`) shared between backend execution and visual graph editors.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/workflows/
├── __init__.py
├── domain/
│   ├── models.py          # Pure Pydantic models (WorkflowDefinition, Node variants, Edge, Position)
│   ├── validator.py       # Pure graph validation rules (single trigger, valid edges, cycle checks)
│   └── exceptions.py      # Domain exceptions (InvalidWorkflowGraphError, WorkflowAlreadyPublishedError)
├── application/
│   ├── ports.py           # WorkflowRepository protocol
│   └── services.py        # Use cases (create_workflow, update_draft, publish_version)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models
    ├── repositories.py    # Async SQLAlchemy repository implementations
    └── router.py          # FastAPI endpoints scoped by organization_id
```
**Strict Rule:** `domain/` and `application/` must NEVER import `fastapi` or `sqlalchemy`.

## 3. Domain Models & Rules
1. **Node Types (`NodeType` Enum & Discriminated Union):**
   - `TRIGGER`: Entry point (`webhook`, `schedule`, `manual`). Exactly **one** `TRIGGER` node is required per workflow.
   - `AGENT`: Cognitive LLM node referencing `llm_model_id: UUID`, `skill_ids: list[UUID]`, `mcp_tool_refs: list[str]`, `system_prompt: str`, `output_schema: dict[str, Any]`, `eval_policy_id: UUID | None`, and `max_iterations: int = 5`.
   - `ROUTER`: Deterministic conditional branching node with `conditions: list[ConditionRule]` (`field_path`, `operator`, `expected_value`, `target_edge_id`) and a mandatory `default_edge_id`.
   - `HUMAN_APPROVAL`: Pause checkpoint with `instructions: str`, `sla_minutes: int = 1440`, and required `approved` / `rejected` outgoing edge handles.
   - `ACTION`: Deterministic MCP tool call node (`mcp_server_id: UUID`, `tool_name: str`, `input_mapping: dict[str, str]`).
2. **Graph Structure (`WorkflowDefinition`):**
   - Fields: `id: UUID`, `organization_id: UUID`, `name: str`, `version: int = 1`, `status: Literal["draft", "published"] = "draft"`, `nodes: list[WorkflowNode]`, `edges: list[WorkflowEdge]`, `budget_limit_usd: Decimal | None = None`.
   - `WorkflowEdge`: `id: str`, `source_node_id: str`, `target_node_id: str`, `source_handle: str | None = None`.
3. **Validation Rules (`validate_workflow_graph`):**
   - Must contain at least 2 nodes and **exactly 1** `TRIGGER` node (which cannot have incoming edges).
   - Every `source_node_id` and `target_node_id` in `edges` must reference existing nodes in `nodes`.
   - No orphan nodes allowed (every non-trigger node must be reachable from the `TRIGGER` node).
   - Published workflows are **immutable**; editing requires creating a new `draft` version (`version + 1`).

## 4. API Endpoints (`prefix="/api/v1/workflows"`)
1. `POST /` (`BUILDER` or `OWNER`): Creates a new `draft` workflow after validating graph structure (HTTP `201`, or `422` if invalid graph).
2. `PUT /{workflow_id}` (`BUILDER` or `OWNER`): Updates a `draft` workflow; returns HTTP `409` if status is `published`.
3. `POST /{workflow_id}/publish` (`BUILDER` or `OWNER`): Validates and transitions status to `published` (HTTP `200`).
4. `GET /` & `GET /{workflow_id}` (Any authenticated role): Lists/fetches workflows strictly filtered by `AuthContext.organization_id`.

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/workflows/`):** Rejects graphs with 0 or >1 triggers, dangling edges, unreachable nodes, or missing `default_edge_id` on `ROUTER` nodes; blocks mutation of `published` workflows.
2. **Integration Tests (`tests/integration/workflows/`):** Enforces multi-tenant isolation (Org A cannot read/update Org B's workflows) and RBAC (`APPROVER` gets HTTP `403` on create/publish).
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
