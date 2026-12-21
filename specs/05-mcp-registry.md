# Spec 05: MCP Server Registry (`registries.mcp`)

## 1. Overview
This specification defines the catalog for registering and managing **Model Context Protocol (MCP)** servers (`MCPServerConfig`) per organization—supporting both local `stdio` subprocess servers and remote `sse` / `streamable_http` servers, encrypted environment secrets, and tool-level approval policies.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/registries/mcp/
├── __init__.py
├── domain/
│   ├── models.py          # MCPTransport enum, MCPServerConfig, DiscoveredToolSchema
│   └── exceptions.py      # InvalidMCPTransportConfigError, DuplicateMCPServerError
├── application/
│   ├── ports.py           # MCPServerRepository protocol
│   └── services.py        # Use cases (register_mcp_server, update_tool_policies, decrypt_server_env)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/registries/mcp-servers)
```

## 3. Domain Models & Rules
1. **Transport Types (`MCPTransport` Enum):** `STDIO`, `SSE`, `STREAMABLE_HTTP`.
2. **`MCPServerConfig` (`Pydantic v2`):**
   - Fields: `id: UUID`, `organization_id: UUID`, `name: str`, `slug: str` (unique per org, e.g., `"asaas-br"`), `transport: MCPTransport`, `command: str | None = None` (required if `STDIO`), `args: list[str] = []`, `endpoint_url: str | None = None` (required if `SSE` or `STREAMABLE_HTTP`), `encrypted_env_secrets: dict[str, str] = {}`, `cached_tools: list[DiscoveredToolSchema] = []`, `require_approval_tools: list[str] = []`, `is_builtin: bool = False`, `is_active: bool = True`.
3. **Validation & Security Rules:**
   - `STDIO` servers must specify `command` and reject `endpoint_url`; HTTP/SSE servers must specify a valid `endpoint_url` and reject `command`.
   - All values in `env_secrets` (e.g., `ASAAS_API_KEY`, `BLING_TOKEN`) are encrypted with `AES-256-GCM` before storage; API responses return only the secret key names (`secret_keys: list[str]`), never their values.
   - `require_approval_tools` lists tool names (e.g., `["gerar_link_pagamento_pix"]`) that force human approval before execution.

## 4. API Endpoints (`prefix="/api/v1/registries/mcp-servers"`)
1. `POST /` (`OWNER` or `BUILDER`): Registers an MCP server config (HTTP `201`, or `422` if transport fields mismatch).
2. `GET /` & `GET /{server_id}` (Any authenticated role): Lists/fetches MCP servers for `AuthContext.organization_id` without exposing secret values.
3. `PATCH /{server_id}` (`OWNER` or `BUILDER`): Updates secrets, tool approval policies, or `cached_tools` (HTTP `200`).
4. `DELETE /{server_id}` (`OWNER` or `BUILDER`): Deactivates the MCP server (HTTP `204`).

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/registries/test_mcp_registry.py`):** Enforces `STDIO` vs `HTTP/SSE` field invariants, encrypts all `env_secrets` keys via `SecretCipher`, and validates `require_approval_tools` matching.
2. **Integration Tests (`tests/integration/registries/test_mcp_router.py`):** Verifies secret values are never returned in JSON payloads and enforces multi-tenant isolation.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
