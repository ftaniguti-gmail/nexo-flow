# Spec 00b: System Architecture

> **Scope:** This document establishes the system-level architecture for **NexoFlow**.
> It is the canonical cross-cutting reference for the bounded contexts defined in
> Specs 01–12 and is intentionally split into reviewable sections.
>
> **Status:** Approved — Complete (Sections 1–4).

## 1. Application Architecture

NexoFlow is a **modular monolith**: a single deployable FastAPI process composed of
independent bounded contexts that are compiled, type-checked, and tested together but
communicate only through well-defined ports. The monolith is preferred over microservices
at this stage because a single workflow run threads through many contexts (auth → registry
resolution → engine → execution → telemetry) with tightly coupled transactional boundaries
that benefit from in-process calls and a shared transaction.

### 1.1 Bounded Contexts

| Context | Package | Responsibility | Source Spec |
|---|---|---|---|
| Identity & Access Management | `iam` | Users, orgs, RBAC, JWT, API keys, `AuthContext` | 01 |
| Workflow Graph Domain | `workflows` | `WorkflowDefinition`, node/edge models, graph validation, versioning | 02 |
| LLM Registry | `registries.llm` | Per-org model configs, encrypted API keys, token pricing | 03 |
| Skill Registry | `registries.skills` | Reusable Markdown skills + prompt rendering | 04 |
| MCP Server Registry | `registries.mcp` | Per-org MCP server configs, encrypted env secrets, approval policy | 05 |
| Workflow Engine | `engine` | Deterministic async state machine, ROUTER evaluation, run lifecycle | 06 |
| HITL Checkpoints | `engine.hitl` | Approval requests, SLA expiry, audited resume | 07 |
| MCP Runtime | `execution.mcp` | Live MCP sessions, node ACL, HITL interception, BR connectors | 08 |
| Agent Executor + LLM Gateway | `execution.agents` | Multi-turn agent loop, structured output, `LLMGatewayProtocol` | 09 |
| Online Evals | `execution.evals` | Inline deterministic + LLM-as-a-Judge guardrails | 11 |
| Observability & FinOps | `telemetry` | Execution traces, spans, cost calculation, budget circuit breaker | 10 |

The frontend (`frontend/`, Spec 12) is the only component outside the monolith and speaks
exclusively to the FastAPI REST API.

### 1.2 Intra-Context Layering (Clean Architecture)

Every backend context follows the same three-layer layout, enforced by the strict rule that
`domain/` and `application/` **must never** import `fastapi` or `sqlalchemy`:

```text
<context>/
├── domain/          # Pure Pydantic models, enums, pure functions. No I/O, no framework.
├── application/     # ports.py (abstract protocols) + services.py (use cases)
└── infrastructure/  # SQLAlchemy ORM, repositories, FastAPI router, external adapters
```

- **`domain/`** is 100% pure (zero external imports) and holds the invariant logic:
  `validate_workflow_graph` (02), `evaluator` (06), `acl` (08), `prompt_builder` (09),
  `rule_checker` (11), `calculator` (10), `security` helpers (01), `SecretCipher` (03).
- **`application/`** defines ports as `typing.Protocol` repository/executor interfaces and
  orchestrates use cases against those ports only.
- **`infrastructure/`** is the only layer that touches Postgres, HTTP, or the OS, and it
  implements the ports defined by its own context.

### 1.3 Dependency Direction

Dependencies point **inward and upward** only:

1. `infrastructure → application → domain` within each context.
2. Cross-context dependencies flow **only through `application.ports`**, never into another
   context's `infrastructure` (except the two sanctioned seams below).
3. Shared contracts live in the *producer's* `domain`/`application` and are *imported* by
   consumers, so the dependency arrow always points from consumer → producer.

```text
                       ┌────────────────────────────────────────────┐
                       │                iam (foundation)            │
                       │  AuthContext, get_current_context, RBAC    │
                       └──────────────────┬─────────────────────────┘
                                          │ (every router depends on
                                          │  iam for auth injection)
      ┌───────────────┬───────────────────┼───────────────────┬──────────────┐
      ▼               ▼                   ▼                   ▼              ▼
┌───────────┐  ┌────────────┐  ┌──────────────────┐  ┌────────────┐  ┌───────────┐
│ workflows │  │ registries │  │     engine        │  │ execution  │  │ telemetry │
│ (graph)   │  │ .llm .skills│  │  state machine    │  │ .mcp .agents│  │  .finops  │
└─────┬─────┘  │  .mcp      │  └────────┬─────────┘  │  .evals    │  └─────▲─────┘
      │        └──────┬─────┘           │            └──────┬─────┘        │
      │               │                 │                   │              │
      │               │        NodeExecutorProtocol         │              │
      │               │         (engine ← execution)        │              │
      └───────────────┴─────────────────────────────────────┘              │
                       ▲                                                   │
                       │         finops_guard (pre-flight budget check)    │
                       └───────────────────────────────────────────────────┘
```

Dependency arrows (consumer → producer):

- `iam` ← **all contexts** (routers obtain `AuthContext` via `get_current_context`).
- `workflows.domain` ← `engine` (loads `WorkflowDefinition` + `WorkflowRepository` port).
- `registries.llm` ← `execution.agents` (decrypted credentials) and `telemetry` (pricing).
- `registries.skills` ← `execution.agents` (`render_skills_prompt`).
- `registries.mcp` ← `execution.mcp` (server config, decrypted env, approval policy).
- `engine.application.ports` ← `execution.agents`, `execution.mcp` (implement
  `NodeExecutorProtocol`) and `execution.evals` (implements `EvalRunnerProtocol`);
  the engine itself never imports execution.
- `engine` ← `engine.hitl` (extends it via `RunResumerProtocol`).
- `telemetry` ← `execution.agents` (`finops_guard`), `execution.evals` (judge calls).

### 1.4 Ports & Contracts

These are the sanctioned seams. No cross-context call may bypass them.

| Port / Contract | Declared In | Implemented By | Consumed By |
|---|---|---|---|
| `AuthContext` + `get_current_context` | `iam` | `iam.infrastructure.router` | every FastAPI router |
| `UserRepository`, `OrganizationRepository`, `ApiKeyRepository` | `iam.application.ports` | `iam.infrastructure.repositories` | `iam` use cases |
| `WorkflowRepository` | `workflows.application.ports` | `workflows.infrastructure.repositories` | workflows use cases, `engine` |
| `LLMModelRepository` | `registries.llm.application.ports` | `registries.llm.infrastructure.repositories` | llm use cases |
| `SkillRepository` | `registries.skills.application.ports` | `registries.skills.infrastructure.repositories` | skills use cases |
| `MCPServerRepository` | `registries.mcp.application.ports` | `registries.mcp.infrastructure.repositories` | mcp use cases |
| `SecretCipher` | `registries.llm.domain` | `registries.llm.infrastructure.crypto` (AES-256-GCM) | llm + mcp registries, execution |
| `WorkflowRunRepository` | `engine.application.ports` | `engine.infrastructure.repositories` | engine runner |
| `RunDispatcher` (enqueue) / `RunClaimer` (lease) | `engine.application.ports` | `engine.infrastructure.dispatcher` (Postgres `SKIP LOCKED`) | API router, worker, reconciler |
| `NodeExecutorProtocol` | `engine.application.ports` | `execution.agents` (AgentExecutor), `execution.mcp` (tool runtime) | engine runner |
| `EvalRunnerProtocol` | `engine.application.ports` | `execution.evals` (evaluator) | engine runner (post-AGENT step) |
| `ApprovalRepository`, `RunResumerProtocol` | `engine.hitl.application.ports` | hitl repositories, engine runner | hitl services |
| `MCPClientSession` | `execution.mcp.application.ports` | `execution.mcp.infrastructure.client_adapter` (mcp SDK) | mcp runtime |
| `LLMGatewayProtocol` | `execution.agents.application.ports` | `execution.agents.infrastructure.litellm_gateway` | agent executor, evals judge |
| `EvalPolicyRepository` | `execution.evals.application.ports` | `execution.evals.infrastructure.repositories` | evals evaluator |
| `TraceRepository`, `BudgetRepository` | `telemetry.application.ports` | `telemetry.infrastructure.repositories` | tracer, finops guard |
| `finops_guard` (pre-flight budget check) | `telemetry.application.finops_guard` | — | `LLMGatewayProtocol` adapter |

**Key seam:** `NodeExecutorProtocol` is the Dependency-Inversion boundary between the
deterministic `engine` and the cognitive/tool `execution` layer. The engine dispatches
`AGENT`, `ACTION`, and (via the runtime) tool calls against the protocol; concrete executors
are wired in at composition root (`main.py`/DI), so the engine has zero knowledge of
litellm, the MCP SDK, or any provider. Online evals run as an engine-orchestrated post-step
via `EvalRunnerProtocol` immediately after an `AGENT` step.

### 1.5 Event & Coordination Model

NexoFlow uses **no distributed message bus**. Coordination is synchronous and imperative
within a run, with a deliberate *checkpoint-and-exit* pattern for the only genuinely
asynchronous boundary — human interaction:

1. **In-run step dispatch** is a direct in-process call loop in `engine.application.runner`.
2. **HITL suspension** is not a queued event but a persisted checkpoint: the runner writes
   `current_node_id` + `context_data`, creates an `ApprovalRequest`, sets
   `RunStatus.WAITING_HUMAN`, and *returns cleanly* (releases the worker).
3. **Resume** is an external HTTP trigger (`POST /api/v1/approvals/{id}/decide`) that injects
   the decision into `context_data` and re-enters the runner via `RunResumerProtocol`.
4. **Observability** is side-effectful and append-only: `telemetry.tracer` records `StepSpan`s
   and `TokenUsage` as steps complete; there are no fire-and-forget event emissions.
5. **Durable dispatch** is a Postgres-backed claim queue: runs are enqueued as `WorkflowRun`
   rows (`PENDING`) transactionally and claimed by workers via `FOR UPDATE SKIP LOCKED` with a
   `heartbeat_at` lease; a reconciler re-drives `PENDING`/`RUNNING` rows whose lease is stale.
   The engine's step loop itself remains in-process and deterministic.

All asynchronous work is bounded to I/O boundaries (Postgres, LLM providers, MCP sessions)
and is explicitly modeled with `pytest-asyncio`-verified `async`/`await` contracts. Run
durability is guaranteed by checkpointing `context_data`/`current_node_id` to Postgres after
every step, so a crashed worker can be resumed from the last persisted snapshot.

## 2. Technical Architecture

### 2.1 Component Topology & End-to-End Runtime Flow

```text
┌────────────────────────────┐
│  Next.js 15 + React Flow   │  frontend/  (Spec 12)
│  canvas, inspector, inbox  │
└────────────┬───────────────┘
             │ HTTPS (REST, JWT Bearer / X-API-Key)
             ▼
┌─────────────────────────────────────────────────────┐
│  FastAPI (Uvicorn, 100% async)                      │
│  routers: iam · workflows · registries · runs ·     │
│           approvals · telemetry · eval-policies     │
│  composition root: get_current_context + DI         │
└───────┬──────────────────────────────┬──────────────┘
        │                              │
        │ (publish/edit/read)          │ (start run: insert PENDING run row)
        ▼                              ▼
┌───────────────────────┐   ┌──────────────────────────────────────────────┐
│ PostgreSQL (asyncpg)  │   │  Worker process (nexoflow-worker)            │
│ + SQLAlchemy 2.0      │◄──┤  claims runs via FOR UPDATE SKIP LOCKED     │
│ + Alembic migrations  │   │  (heartbeat lease + reconciler re-drive)     │
│ + durable run queue   │   │                                              │
└───────────────────────┘   │  engine → NodeExecutorProtocol               │
                            │     ├─ ACTION  → execution.mcp runtime       │
                            │     │    └─ MCPClientSession (stdio/HTTP/SSE)│
                            │     ├─ AGENT   → execution.agents executor   │
                            │     │    └─ LLMGatewayProtocol → litellm     │
                            │     ├─ ROUTER  → deterministic evaluator     │
                            │     └─ HUMAN_APPROVAL → hitl checkpoint      │
                            └──────────────┬───────────────────────────────┘
                                           │
                     ┌─────────────────────┼─────────────────────────┐
                     ▼                     ▼                         ▼
              ┌──────────────┐    ┌──────────────────┐    ┌───────────────────┐
              │ LLM Gateway  │    │  MCP Servers     │    │ Built-in BR       │
              │ (litellm)    │    │  stdio subprocess│    │ connectors (httpx)│
              │ DeepSeek ·   │    │  sse / HTTP      │    │ BrasilAPI · Asaas │
              │ Qwen · ORO · │    │  (decrypted env) │    │ · WhatsApp        │
              │ OpenAI · ... │    └──────────────────┘    └───────────────────┘
              └──────────────┘
```

**End-to-end flow (one full lifecycle):**

1. **Model:** In the React Flow canvas, the user builds a graph; the serializer converts
   `Node[]`/`Edge[]` into a `WorkflowDefinition` JSON payload (Spec 12 §4.1).
2. **Persist:** `PUT /api/v1/workflows/{id}` → FastAPI validates via
   `validate_workflow_graph` (Spec 02) → persisted to `workflows`.
3. **Publish:** `POST /{id}/publish` transitions `draft → published` (immutable version).
4. **Trigger:** `POST /api/v1/runs` (or webhook `X-API-Key`) → engine inserts a
   `WorkflowRun` (`PENDING`) transactionally; a worker process claims it via
   `FOR UPDATE SKIP LOCKED` and executes the state-machine loop.
5. **Step dispatch:** the runner loads the published definition, transitions
   `PENDING → RUNNING`, and iterates nodes through `NodeExecutorProtocol`:
   - `AGENT`: render prompt (`system_prompt` + `<skill>` blocks + `<context_data>`) →
     `LLMGatewayProtocol.complete(...)` with MCP tool schemas → multi-turn tool loop (≤
     `max_iterations`) → structured output validation (1 self-correction retry) →
     inline evals → fallback on failure.
   - `ACTION`/tool calls: `execution.mcp` runtime checks the node ACL, intercepts
     `require_approval_tools`, then calls `MCPClientSession`.
   - `ROUTER`: deterministic evaluator resolves the next edge from `context_data`.
   - `HUMAN_APPROVAL`: create `ApprovalRequest`, persist snapshot, set `WAITING_HUMAN`,
     exit loop.
6. **FinOps guard:** before **every** LLM call, `finops_guard` checks
   `current_month_spend_usd` against `monthly_limit_usd` and `run_cost` against
   `workflow.budget_limit_usd`; spend increments atomically after completion.
7. **Telemetry:** each step appends a `StepSpan` with `TokenUsage` and computed `cost_usd`
   to the `ExecutionTrace`.
8. **HITL resume:** approver submits a decision → `engine.hitl` validates token/SLA →
   injects decision → `RunResumerProtocol` resumes on the `approved`/`rejected` edge.
9. **Terminate:** `COMPLETED` / `FAILED` / `CANCELLED` with `finished_at` and a complete
   trace; the frontend reads `GET /api/v1/telemetry/runs/{id}/trace` for the live overlay.

### 2.2 Core PostgreSQL Table Relationships

All tables carry `organization_id` (tenant scoping) and are queried strictly through
`AuthContext.organization_id`. Secrets are stored only as ciphertext/`SHA-256` hashes;
graphs and snapshots are stored as JSONB.

```text
users ──< memberships >── organizations ──< api_keys
                          │
        ┌─────────────────┼─────────────────────────────┬───────────────┬─────────────┐
        │                 │                             │               │             │
   workflows       llm_model_configs             mcp_servers       skills      org_budgets
        │                 │ (encrypted_api_key)  (encrypted_env)   (markdown)  (1:1 org)
        │                 │
   workflow_runs ──< approval_requests          eval_policies ── judge → llm_model_configs
        │                 (run_id FK, node_id)
        │
   execution_traces ──< step_spans (trace_id FK, parent_span_id self-FK)
        (run_id FK)
```

**Relationship definitions:**

| Table | Key Columns | Relationships |
|---|---|---|
| `users` | `id PK`, `email UQ`, `hashed_password`, `is_active` | `1:N` `memberships` |
| `organizations` | `id PK`, `slug UQ` | `1:N` memberships, api_keys, workflows, llm_model_configs, mcp_servers, skills, workflow_runs, execution_traces; `1:1` org_budgets |
| `memberships` | `user_id FK→users`, `organization_id FK→organizations`, `role` | composite `(user_id, organization_id)` unique |
| `api_keys` | `id PK`, `organization_id FK`, `key_hash`, `key_prefix`, `created_by FK→users` | `N:1` organizations |
| `workflows` | `id PK`, `organization_id FK`, `version`, `status`, `nodes JSONB`, `edges JSONB`, `budget_limit_usd` | `1:N` workflow_runs; `(organization_id, id)` unique versioning |
| `llm_model_configs` | `id PK`, `organization_id FK`, `alias` (UQ per org), `encrypted_api_key`, `pricing` columns | `1:N` referenced by eval_policies (`judge_llm_model_id`) |
| `skills` | `id PK`, `organization_id FK`, `slug` (UQ per org), `instructions_markdown`, `version` | referenced by `AGENT` node `skill_ids` (JSON) |
| `mcp_servers` | `id PK`, `organization_id FK`, `slug` (UQ per org), `transport`, `encrypted_env_secrets`, `require_approval_tools` | referenced by `ACTION`/`AGENT` node `mcp_tool_refs` (JSON) |
| `workflow_runs` | `id PK`, `organization_id FK`, `workflow_id FK`, `workflow_version`, `status`, `current_node_id`, `context_data JSONB`, `heartbeat_at`, `lease_owner`, `attempt_count`, `started_at`, `finished_at` | `1:N` approval_requests, `1:1` execution_traces; `heartbeat_at`/`lease_owner`/`attempt_count` back the durable queue |
| `approval_requests` | `id PK`, `organization_id FK`, `run_id FK→workflow_runs`, `node_id`, `status`, `approval_token_hash`, `expires_at`, `decided_by_user_id FK→users` | `N:1` workflow_runs |
| `execution_traces` | `id PK`, `organization_id FK`, `run_id FK`, `workflow_id FK`, token totals, `total_cost_usd` | `1:N` step_spans |
| `step_spans` | `id PK`, `trace_id FK→execution_traces`, `parent_span_id FK→step_spans (nullable)`, `node_id`, `span_type`, `token_usage`, `cost_usd`, `latency_ms`, `status` | self-referential parent/child tree |
| `org_budgets` | `organization_id PK FK→organizations`, `monthly_limit_usd`, `current_month_spend_usd`, `alert_threshold_pct`, `hard_stop_enabled` | `1:1` organizations |
| `eval_policies` | `id PK`, `organization_id FK`, `deterministic_rules JSONB`, `judge_llm_model_id FK→llm_model_configs`, `min_passing_score`, `fallback_action` | `N:1` organizations |

**Design invariants:** (1) every row is tenant-scoped via `organization_id`; (2) referential
integrity is enforced with FKs and composite uniqueness on slug/alias per org; (3) mutable
graph/context/policy structures are JSONB to preserve the versioned `WorkflowDefinition`
contract; (4) no plaintext secret or private key is ever persisted — only ciphertext
(AES-256-GCM) or irreversible hashes (SHA-256 for API keys, approval tokens).

**Execution semantics & failure modes (durable queue):** node execution is **at-least-once**
(a worker may crash mid-node). Safety relies on per-step checkpoints (resume from
`current_node_id` + `context_data`), HITL decision idempotency (`ApprovalAlreadyResolvedError`),
and the reconciler re-driving stale leases with a bounded `attempt_count`. FinOps spend
increments and telemetry spans must be keyed to `run_id` + `node_id` (idempotent upserts) so
re-execution does not double-count cost or traces.

## 3. Security Architecture

### 3.1 Multi-Tenant Isolation

- **Row-level tenancy:** every persisted row carries `organization_id`; all repository queries
  filter on `AuthContext.organization_id` (enforced at the infrastructure/repository layer,
  never in domain logic). No cross-organization joins are permitted.
- **Identity resolution:** `AuthContext` is derived from either a JWT (`sub` = user_id,
  `org_id`, `role`, `exp`) or an organization-scoped API key (`X-API-Key: nx_live_...`, which
  grants `BUILDER`-level rights strictly within its own organization).
- **RBAC:** `OWNER` (admin/billing/keys), `BUILDER` (build & run), `APPROVER` (read + approve).
  Routers enforce role checks; unauthorized mutations return `403`.
- **Existence-hiding:** cross-tenant reads return `404` (not `403`) to avoid leaking resource
  existence (Specs 02, 06, 07).
- **Defense-in-depth (Enterprise phase):** optional PostgreSQL Row-Level Security policies keyed
  on `current_setting('app.org_id')` as a second enforcement layer beyond application filtering.

### 3.2 Secret Encryption (AES-256-GCM Envelope)

- **Envelope scheme (per-record DEK):** each secret record (LLM API key, MCP env secret) is
  encrypted with a random 256-bit Data Encryption Key (DEK) using AES-256-GCM and a fresh
  12-byte nonce; the DEK itself is encrypted by the Master Key (AES-256-GCM) and stored
  alongside the ciphertext. `SecretCipher` (Spec 03) is the sole encrypt/decrypt seam.
- **Master Key lifecycle:** `MASTER_KEY` env var in the local MVP phase → cloud KMS/secret
  manager (AWS KMS / GCP KMS / Azure Key Vault) with automatic versioning in PaaS/K8s phases.
  The key is accessed only through a `KeyProvider` port, so application code never changes.
- **Rotation:** rotating the Master Key creates a new key version; DEKs are re-encrypted lazily
  on first access after rotation (or by a background sweep). Per-record DEKs enable targeted
  re-encryption of a single secret without touching others.
- **Never persisted in plaintext:** API responses expose only `masked_api_key` (LLM) and
  `secret_keys` names (MCP), never ciphertext or plaintext (Specs 03, 05). Decryption is
  restricted to `resolve_decrypted_credentials` / `decrypt_server_env` in the execution runtime.
- **Key separation:** the JWT signing key, the password hash (argon2/bcrypt, Spec 01), the API
  key `SHA-256` hash, and the Master Key are independent secrets with independent lifecycles.

### 3.3 Per-Node MCP Tool ACLs

- **Allowlist enforcement:** `AllowedToolSet` (Spec 08) verifies `"{server_slug}:{tool_name}"`
  is explicitly present in the executing node's `mcp_tool_refs` before any invocation; otherwise
  it raises `UnauthorizedMCPToolError`.
- **Tool-level HITL:** tools listed in `MCPServerConfig.require_approval_tools` (e.g.,
  `gerar_link_pix`) are intercepted and returned as `requires_approval=True` instead of
  executing, forcing the run into `WAITING_HUMAN` (Specs 05, 08).
- **Least-privilege credential access:** decrypted credentials are resolved on demand only for
  the specific node execution and never cached in plaintext beyond the call scope.

### 3.4 Subprocess Sandboxing

- **Environment isolation:** `STDIO` MCP subprocesses receive only the `env_secrets` decrypted
  for that `MCPServerConfig`; they never inherit host `os.environ` (so `MASTER_KEY`,
  `DATABASE_URL`, etc. are unreachable) (Spec 08).
- **Timeouts:** every tool call is bounded by `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS = 30`.
- **Process isolation:** one subprocess per live session, a dedicated working directory, and no
  shell interpolation (`subprocess` with an argv list, `shell=False`).
- **Enterprise hardening (K8s):** optional containerized/namespaced MCP sidecars with CPU/memory
  limits, read-only root filesystems, and egress network policies that allowlist only the
  built-in BR connector domains (BrasilAPI, Asaas, WhatsApp).

### 3.5 Prompt-Injection Delimiters

- **Skills:** rendered as XML-delimited `<skill name="..." version="...">...</skill>` blocks
  (Spec 04) to preserve instruction boundaries against prompt injection.
- **Context data:** previous-step outputs are wrapped in a dedicated `<context_data>` JSON block
  (Spec 09), clearly separated from system instructions.
- **Structured output enforcement:** the system prompt requires JSON matching `output_schema`;
  malformed/schema-violating output is rejected and re-validated (Spec 09), containing any
  injection that would break the contract.
- **Input sanitization:** built-in BR connectors validate and normalize formats (CNPJ/CEP)
  before external HTTP calls (Spec 08).

### 3.6 Authentication Hardening

- JWT access tokens (default 60-minute `exp`), password hashing via argon2/bcrypt, API keys as
  `nx_live_` + `SHA-256` hash with plaintext shown once (Spec 01).
- Recommended additions (to be spec'd later): login rate-limiting/account-lockout, TLS
  termination at the load balancer (cloud phases), and audited secret-access logging.

## 4. Infrastructure Architecture

NexoFlow's infrastructure evolves in three phases. Phase 1 (local Docker Compose) is the
immediate target — the user runs the frontend and backend on a local machine — while Phases 2
and 3 (managed PaaS, then Kubernetes) are cloud-agnostic and selected later.

### 4.1 Phase Overview

| Phase | Environment | Secrets | Postgres | Compute | Observability |
|---|---|---|---|---|---|
| 1 — MVP | Local Docker Compose | `.env` (dev only) | `postgres` container | `api` + `worker` containers + Next.js dev server | structured logs + optional Jaeger |
| 2 — PaaS | Managed cloud | cloud KMS/secret manager | managed Postgres (RDS/Cloud SQL/Azure) | managed container service (Fargate/Cloud Run/Container Apps) | managed metrics/logs + OpenTelemetry |
| 3 — Enterprise | Kubernetes | K8s Secrets + External Secrets/KMS CSI | managed or operator Postgres | HPA-scaled Deployments + CDN | Prometheus + Grafana + Tempo/Loki |

### 4.2 Phase 1 — Local Docker Compose (MVP)

Services defined in a single `compose.yml`:

- `postgres` — PostgreSQL 16 with a named volume for persistence.
- `api` — FastAPI/Uvicorn; runs Alembic migrations on startup; exposes `/health`.
- `worker` — `nexoflow-worker` (same image, different entrypoint) running the engine claim loop
  and the lease reconciler.
- `frontend` — Next.js dev server (`next dev`) proxying `/api` to the `api` container.
- `jaeger` (optional) — local trace viewer fed by an OpenTelemetry Collector.

Configuration comes from a `.env` file: `DATABASE_URL`, `MASTER_KEY`, JWT signing secret, and
provider base URLs. `MASTER_KEY` here is a dev-only convenience and is explicitly not for
production. The worker and API connect to the same Postgres, so the durable-queue semantics
(enqueue → `FOR UPDATE SKIP LOCKED` claim → heartbeat → reconciler) are exercised locally.

### 4.3 Phase 2 — Managed PaaS

- **Managed Postgres** with automated backups, point-in-time recovery, and TLS.
- **Managed KMS + secret manager** supplies the Master Key (auto-rotation); the `KeyProvider`
  port switches from env-var to KMS with no application-code change.
- **Managed container service** runs `api` and `worker` as independently scaled services; the
  worker scales horizontally because job claims use `SKIP LOCKED`.
- **Object storage** (S3/GCS/Blob) optionally archives execution traces/artifacts.
- **Observability** via managed metrics/logs plus OpenTelemetry export (aligns with Spec 10's
  `StepSpan`/`ExecutionTrace` model).
- **Frontend** served via CDN/edge with TLS termination at the load balancer.

### 4.4 Phase 3 — Kubernetes (Enterprise)

- **Namespaces:** dev / staging / prod; multi-tenancy remains logical (single Postgres) at this
  stage — per-tenant schemas are out of scope.
- **Workloads:** `api` (HPA on CPU/RPS), `worker` (HPA on queue depth), `frontend` (static build
  + CDN), plus the OpenTelemetry Collector as a DaemonSet/Deployment.
- **Secrets:** Kubernetes Secrets populated by External Secrets Operator or the Secrets Store
  CSI driver, backed by the cloud KMS; the Master Key never lives in plaintext in manifests.
- **Postgres:** managed PaaS or an in-cluster operator (e.g., CloudNativePG) with backups.
- **MCP sandboxing:** `STDIO` servers run as containerized sidecars with resource limits,
  read-only root filesystems, and egress network policies allowlisting only BR connector domains.
- **Platform:** GitOps (ArgoCD/Flux), network policies, Pod Security Standards (restricted),
  and container image scanning.

### 4.5 Cross-Phase Invariants

- **Configuration:** Pydantic Settings + environment variables — no code changes between phases.
- **Key abstraction:** `KeyProvider`/`SecretCipher` ports isolate KMS vs env-var sources.
- **Data:** the same Postgres schema and Alembic migration chain run in every phase.
- **Execution:** the at-least-once runner, heartbeat lease, and reconciler are identical across
  phases; only the compute substrate changes.

### 4.6 Rollout / Migration Path

- **Phase 1 → 2:** lift-and-shift the same images; swap `MASTER_KEY` env var for KMS; migrate
  Postgres via dump/restore or logical replication with a zero-downtime cutover.
- **Phase 2 → 3:** reuse the same images; add manifests; adopt GitOps and External Secrets.
- **Validation:** health checks plus a smoke test (login → create LLM/Skill → build a 3-node
  workflow → publish → run → approve a `WAITING_HUMAN` step) at each phase boundary.
