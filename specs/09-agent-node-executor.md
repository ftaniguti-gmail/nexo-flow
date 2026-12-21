# Spec 09: Cognitive Agent Node Executor & LLM Gateway (`execution.agents`)

## 1. Overview
This specification defines the execution runtime for `AGENT` nodes (`execution.agents`) and the internal **LLM Gateway**. It combines rendered system prompts, attached `Skills`, resolved `LLMModelConfig` credentials, allowed `MCP` tools, multi-turn tool-calling loops, and strict Pydantic structured output validation.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/execution/agents/
├── __init__.py
├── domain/
│   ├── models.py          # AgentExecutionInput, AgentExecutionOutput, LLMCompletionResponse, TokenUsage
│   ├── prompt_builder.py  # Pure prompt compiler (System Prompt + XML Skills + Context variables)
│   └── exceptions.py      # AgentMaxIterationsError, StructuredOutputValidationError, LLMProviderError
├── application/
│   ├── ports.py           # LLMGatewayProtocol
│   └── executor.py        # Multi-turn agent reasoning + MCP tool-calling loop
└── infrastructure/
    └── litellm_gateway.py # Unified async adapter (DeepSeek, Alibaba Qwen, OpenRouter, Ollama)
```

## 3. Domain & Execution Rules
1. **Prompt Compilation (`prompt_builder.py`):**
   - Compiles: (1) Node `system_prompt`, (2) Rendered `<skill>` blocks from `Spec 04`, (3) Explicit instruction enforcing JSON output matching `output_schema`, and (4) Safely delimited `<context_data>` JSON from previous workflow steps.
2. **Multi-Turn Tool-Calling Loop (`executor.py`):**
   - Calls `LLMGatewayProtocol.complete(...)` passing available MCP tool schemas.
   - If the LLM requests tool calls, invokes `MCPRuntime` for each call, appends tool outputs to the conversation history, and loops up to `node.max_iterations` (default `5`).
   - If a tool triggers `requires_approval=True`, immediately halts the agent loop and returns `AgentExecutionOutput(status="WAITING_HUMAN", pending_tool_call=...)`.
   - Exceeding `node.max_iterations` raises `AgentMaxIterationsError`.
3. **Structured Output Validation:**
   - The final assistant response must be parsed as JSON and validated against `node.output_schema`.
   - On malformed JSON or schema mismatch, performs **1 automatic self-correction retry** passing the validation error back to the LLM; if it still fails, raises `StructuredOutputValidationError`.
4. **Accurate Token Accounting:**
   - Aggregates `prompt_tokens`, `cached_tokens`, and `completion_tokens` across all turns in the loop into a single `TokenUsage` summary.

## 4. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/execution/test_agent_executor.py`):**
   - Verifies prompt assembly with multiple skills and context variables.
   - Simulates a 2-turn tool-calling flow (LLM requests tool -> MCP executes -> LLM returns valid structured JSON) and verifies aggregated `TokenUsage`.
   - Tests self-correction retry on invalid JSON output and abort when `max_iterations` is exceeded.
   - Verifies immediate pause when an MCP tool returns `requires_approval=True`.
2. **Integration Tests (`tests/integration/execution/test_llm_gateway.py`):**
   - Validates `litellm_gateway` request/response mapping and `cached_tokens` extraction using mocked HTTP responses for DeepSeek and OpenAI-compatible endpoints.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
