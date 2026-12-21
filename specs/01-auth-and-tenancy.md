# Spec 01: Identity, Authentication, and Multi-Tenancy (`iam`)

## 1. Overview
This specification defines the Identity and Access Management (`iam`) bounded context for **NexoFlow**. It establishes user registration, password authentication, multi-tenant organization isolation, Role-Based Access Control (RBAC), JWT issuance, and organization-scoped API Keys (`nx_live_...`) for webhook/machine triggers.

## 2. Architecture & Layer Boundaries
All code for this module must follow Clean Architecture inside `src/nexoflow/iam/`:
```text
src/nexoflow/iam/
├── __init__.py
├── domain/
│   ├── models.py          # Pure Pydantic models & Enums (User, Organization, Membership, Role, ApiKey)
│   ├── security.py        # Pure password hashing, JWT, and API key generation contracts/helpers
│   └── exceptions.py      # Domain exceptions (InvalidCredentialsError, InsufficientPermissionsError, etc.)
├── application/
│   ├── ports.py           # Abstract repository protocols (UserRepository, OrganizationRepository, ApiKeyRepository)
│   └── services.py        # Use cases (register_user, authenticate_user, create_api_key, verify_access)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models
    ├── repositories.py    # Async SQLAlchemy repository implementations
    └── router.py          # FastAPI endpoints & dependency injectors (get_current_context)
```
**Strict Rule:** `src/nexoflow/iam/domain/` and `src/nexoflow/iam/application/` must NEVER import `fastapi` or `sqlalchemy`.

## 3. Domain Models & Rules
1. **Roles (`Role` Enum):**
   - `OWNER`: Full administrative control (manage members, billing/budgets, API keys, workflows, approvals).
   - `BUILDER`: Can create/edit workflows, LLM configs, Skills, and MCP Servers, and trigger runs.
   - `APPROVER`: Read-only access to workflows/traces plus permission to approve/reject `WAITING_HUMAN` checkpoints.
2. **Entities (`Pydantic v2`):**
   - `User`: `id: UUID`, `email: EmailStr`, `full_name: str`, `hashed_password: str`, `is_active: bool = True`, `created_at: datetime`.
   - `Organization`: `id: UUID`, `name: str`, `slug: str`, `created_at: datetime`.
   - `Membership`: `user_id: UUID`, `organization_id: UUID`, `role: Role`.
   - `ApiKey`: `id: UUID`, `organization_id: UUID`, `name: str`, `key_prefix: str` (first 12 chars), `key_hash: str`, `created_by: UUID`, `is_active: bool = True`, `created_at: datetime`.
   - `AuthContext`: `user_id: UUID | None`, `organization_id: UUID`, `role: Role`, `auth_method: Literal["jwt", "api_key"]`.
3. **Business Rules:**
   - **Registration:** Creating a new user automatically creates a default `Organization` (e.g., `"{full_name}'s Workspace"`) and assigns the user the `OWNER` role in that organization.
   - **Duplicate Email:** Registering an email that already exists must raise `EmailAlreadyRegisteredError` (HTTP `409`).
   - **Password Security:** Passwords must be at least 8 characters and hashed using `argon2` or `bcrypt` (`pwdlib` or `passlib`). Plaintext passwords must never be stored or logged.
   - **JWT Tokens:** Access tokens must embed `sub` (`user_id`), `org_id` (`organization_id`), `role`, and `exp` (default 60 minutes).
   - **API Keys:** Generated keys must follow the format `nx_live_<32_random_urlsafe_chars>`. Only the `SHA-256` hash and `key_prefix` are persisted; the full plaintext key is returned **once** upon creation. Keys grant `BUILDER` level execution permissions scoped strictly to their `organization_id`.

## 4. API Endpoints (`prefix="/api/v1/iam"`)
1. `POST /auth/register`
   - **Input:** `{"email": str, "password": str, "full_name": str, "organization_name": str | None}`
   - **Output (HTTP `201`):** `{"user": UserPublicResponse, "organization": OrganizationResponse, "access_token": str, "token_type": "bearer"}`
2. `POST /auth/login`
   - **Input:** `{"email": str, "password": str}`
   - **Output (HTTP `200`):** `{"access_token": str, "token_type": "bearer"}` (Returns HTTP `401` on invalid email/password).
3. `GET /me`
   - **Auth:** Requires valid `Authorization: Bearer <jwt>` or `X-API-Key: nx_live_...` header.
   - **Output (HTTP `200`):** `{"user_id": UUID | None, "organization_id": UUID, "role": Role, "auth_method": str}`
4. `POST /api-keys`
   - **Auth:** Requires JWT with role `OWNER`. (Returns HTTP `403` if role is `BUILDER` or `APPROVER`).
   - **Input:** `{"name": str}`
   - **Output (HTTP `201`):** `{"id": UUID, "name": str, "key_prefix": str, "plain_key": str}`

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/iam/`):**
   - Password hashing verifies valid passwords and rejects wrong passwords.
   - JWT encoding/decoding preserves `user_id`, `organization_id`, and `role`, and rejects expired or tampered tokens.
   - API key generator produces `nx_live_` prefixed keys, deterministic SHA-256 hashes, and never exposes plaintext in domain models.
   - Use-case services verify duplicate email rejection, automatic `OWNER` workspace creation, and RBAC permission checks (`OWNER` vs `BUILDER` vs `APPROVER`).
2. **Integration Tests (`tests/integration/iam/`):**
   - `POST /api/v1/iam/auth/register` creates user + org and returns HTTP `201` with a working JWT.
   - `POST /api/v1/iam/auth/login` returns HTTP `200` with valid credentials and HTTP `401` with invalid credentials.
   - `GET /api/v1/iam/me` succeeds with both `Bearer` JWT and `X-API-Key` header, and returns HTTP `401` when missing/invalid.
   - `POST /api/v1/iam/api-keys` succeeds for `OWNER` and returns HTTP `403` for `BUILDER`/`APPROVER`.
3. **Clean Code & Tooling:**
   - All functions/methods in `src/nexoflow/iam/` stay strictly under 15 LOC (`ruff` `PLR0915` max-statements = 12) and pass `uv run pytest`, `uv run mypy src`, and `uv run ruff check src tests` with zero errors.
