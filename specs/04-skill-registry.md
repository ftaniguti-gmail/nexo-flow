# Spec 04: Reusable Agent Skills Registry (`registries.skills`)

## 1. Overview
This specification defines the catalog of reusable **Skills** (`SkillDefinition`)—structured Markdown playbooks, domain rules, and output guidelines that organizations attach to one or more `AgentNodes`.

## 2. Architecture & Layer Boundaries
```text
src/nexoflow/registries/skills/
├── __init__.py
├── domain/
│   ├── models.py          # SkillDefinition, SkillVersion
│   └── exceptions.py      # SkillNotFoundError, DuplicateSkillSlugError
├── application/
│   ├── ports.py           # SkillRepository protocol
│   └── services.py        # Use cases (create_skill, update_skill_version, render_skills_prompt)
└── infrastructure/
    ├── db_models.py       # SQLAlchemy 2.0 async ORM models
    ├── repositories.py    # Async SQLAlchemy repositories
    └── router.py          # FastAPI endpoints (/api/v1/registries/skills)
```

## 3. Domain Models & Rules
1. **`SkillDefinition` (`Pydantic v2`):**
   - Fields: `id: UUID`, `organization_id: UUID`, `name: str`, `slug: str` (unique per org), `description: str`, `instructions_markdown: str` (non-empty, max 32,000 chars), `recommended_mcp_tools: list[str] = []`, `version: int = 1`, `updated_at: datetime`.
2. **Prompt Rendering (`render_skills_prompt`):**
   - Pure domain function that takes an ordered `list[SkillDefinition]` attached to an `AgentNode` and compiles them into a structured XML-delimited system block (`<skill name="..." version="...">...</skill>`) to prevent prompt injection and preserve clear instruction boundaries.
   - Updating `instructions_markdown` automatically increments `version` by 1.

## 4. API Endpoints (`prefix="/api/v1/registries/skills"`)
1. `POST /` (`OWNER` or `BUILDER`): Creates a new Skill (HTTP `201`, or `409` on duplicate `slug` within the same org).
2. `GET /` & `GET /{skill_id}` (Any authenticated role): Lists/fetches skills scoped by `AuthContext.organization_id`.
3. `PUT /{skill_id}` (`OWNER` or `BUILDER`): Updates instructions/metadata and increments `version` (HTTP `200`).
4. `DELETE /{skill_id}` (`OWNER` or `BUILDER`): Deletes a skill (HTTP `204`).

## 5. Acceptance Criteria (TDD)
1. **Unit Tests (`tests/unit/registries/test_skills.py`):** Validates deterministic XML-delimited rendering of multiple skills, version auto-increment on update, and empty/oversized markdown validation.
2. **Integration Tests (`tests/integration/registries/test_skills_router.py`):** Tests full CRUD lifecycle, duplicate slug rejection per org, and tenant isolation.
3. **Clean Code:** All functions < 15 LOC (`ruff` `PLR0915`), `mypy --strict` passing.
