# Spec 08: MCP Client Runtime & Brazilian Built-in Connectors (`execution.mcp`)

## 1. Overview
This specification defines the live **Model Context Protocol (MCP)** execution runtime (`execution.mcp`) and the initial built-in Brazilian business connectors (`mcp-br-dados`, `mcp-asaas`, `mcp-whatsapp`). It handles `stdio` and `HTTP/SSE` MCP sessions, node-level tool Access Control Lists (ACLs), and automatic HITL interception for sensitive tools.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/execution/mcp/
├── __init__.py
├── domain/
│   ├── models.py          # ToolCallRequest, ToolCallResult, AllowedToolSet
│   ├── acl.py             # Pure ACL filter & approval-required checker
│   └── exceptions.py      # UnauthorizedMCPToolError, MCPToolTimeoutError, MCPConnectionError
├── application/
│   ├── ports.py           # MCPClientSession protocol
│   └── runtime.py         # Tool discovery & guarded tool execution service
└── infrastructure/
    ├── client_adapter.py  # Official `mcp` Python SDK adapter (stdio & SSE/Streamable HTTP)
    └── builtin_br/        # Built-in Brazilian MCP tool providers
        ├── br_dados.py    # consultar_cnpj, consultar_cep (BrasilAPI / ReceitaWS fallback)
        ├── asaas.py       # buscar_cliente_cpf_cnpj, listar_cobrancas_vencidas, gerar_link_pix
        └── whatsapp.py    # enviar_mensagem_texto, enviar_botoes_aprovacao
```

## 3. Domain & Security Rules
1. **Strict Node-Level ACL (`acl.py`):**
   - Before invoking any tool, `AllowedToolSet` verifies that `"{server_slug}:{tool_name}"` is explicitly listed in the executing node's `mcp_tool_refs`. Unauthorized calls raise `UnauthorizedMCPToolError`.
2. **Tool-Level HITL Interception:**
   - If `tool_name` is present in `MCPServerConfig.require_approval_tools` (e.g., `"gerar_link_pix"`), the runtime **must not execute** the tool immediately; instead, it returns a `ToolCallResult(requires_approval=True, pending_args=args)` so the engine suspends into `WAITING_HUMAN`.
3. **Process Sandboxing & Timeouts:**
   - `STDIO` subprocesses receive **only** the decrypted `env_secrets` configured for that `MCPServerConfig` (never inheriting host `os.environ` secrets like `MASTER_KEY` or `DATABASE_URL`).
   - Every tool execution enforces `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS: Final[int] = 30`.
4. **Built-in Brazilian Connectors (`builtin_br/`):**
   - `br_dados`: Validates 14-digit CNPJ / 8-digit CEP format before external HTTP calls; normalizes response schemas.
   - `asaas` & `whatsapp`: Async `httpx` clients using decrypted org credentials with structured error handling for HTTP `429` and `5xx`.

## 4. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/execution/test_mcp_runtime.py`):**
   - Blocks tools not present in `mcp_tool_refs` (`UnauthorizedMCPToolError`).
   - Intercepts tools flagged in `require_approval_tools` without invoking the underlying MCP session.
   - Validates CNPJ/CEP normalization and sanitization in `br_dados`.
2. **Integration Tests (`tests/integration/execution/test_mcp_connectors.py`):**
   - Tests `MCPClientSession` against a local mock MCP server (`stdio`) and mocks HTTP responses (`respx`/`httpx`) for BrasilAPI, Asaas, and WhatsApp endpoints.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
