# Spec 03: LLM Provider & Model Registry (`registries.llm`)

## 1. Overview
This specification defines the per-organization catalog of LLM providers and models (`LLMModelConfig`), including `AES-256-GCM` secret encryption for API keys and token cost tables (`USD per 1M tokens`) used by the FinOps engine.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/registries/llm/
├── __init__.py
├── domain/
│   ├── models.py          # LLMProvider enum, LLMModelConfig, TokenPricing, SecretCipher protocol
│   └── exceptions.py      # DuplicateModelAliasError, SecretDecryptionError
├── application/
│   ├── ports.py           # LLMModelRepository protocol
│   └── services.py        # Use cases (register_llm_model, list_llm_models, resolve_decrypted_credentials)
└── infrastructure/
    ├── crypto.py          # AES-256-GCM envelope encryption implementation using Master Key
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/registries/llm-models)
```

## 3. Domain Models & Rules
1. **Supported Providers (`LLMProvider` Enum):** `DEEPSEEK`, `ALIBABA_QWEN`, `OPENROUTER`, `OPENAI`, `ANTHROPIC`, `OLLAMA_LOCAL`.
2. **Models (`Pydantic v2`):**
   - `TokenPricing`: `input_cost_per_1m: Decimal`, `cached_input_cost_per_1m: Decimal`, `output_cost_per_1m: Decimal` (all `>= 0`).
   - `LLMModelConfig`: `id: UUID`, `organization_id: UUID`, `alias: str` (unique per org, e.g., `"deepseek-prod"`), `provider: LLMProvider`, `model_id: str` (e.g., `"deepseek-chat"`), `base_url: str | None = None`, `encrypted_api_key: str`, `masked_api_key: str` (e.g., `"sk-...9a2F"`), `default_temperature: float = 0.2`, `max_output_tokens: int = 4096`, `pricing: TokenPricing`, `is_active: bool = True`.
3. **Security Rules:**
   - Plaintext API keys are encrypted immediately via `SecretCipher` (`AES-256-GCM` with random 12-byte nonce) before persistence.
   - Public API responses must **never** return `encrypted_api_key` or plaintext keys—only `masked_api_key`.
   - `resolve_decrypted_credentials` is an internal application service restricted to the execution runtime.

## 4. API Endpoints (`prefix="/api/v1/registries/llm-models"`)
1. `POST /` (`OWNER` or `BUILDER`): Registers a new LLM model config with plaintext `api_key` and `pricing` (HTTP `201`).
2. `GET /` (Any authenticated role): Lists active models for `AuthContext.organization_id` with masked keys (HTTP `200`).
3. `PATCH /{model_config_id}` (`OWNER` or `BUILDER`): Updates pricing, temperature, or rotates `api_key` (HTTP `200`).
4. `DELETE /{model_config_id}` (`OWNER` or `BUILDER`): Soft-deletes (`is_active = False`) the config (HTTP `204`).

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/registries/test_llm_registry.py`):** Verifies AES-256-GCM round-trip encryption/decryption, unique nonces per encryption, key masking format, and negative pricing rejection.
2. **Integration Tests (`tests/integration/registries/test_llm_router.py`):** Verifies API responses never leak plaintext/encrypted secrets and enforces `organization_id` isolation.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
