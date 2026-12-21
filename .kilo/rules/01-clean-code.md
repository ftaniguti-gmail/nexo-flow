# Clean Code & Maintainability Standards

You must strictly enforce the following code quality and readability rules across all files in `src/nexoflow/` and `tests/`:

1. **Function & Method Size (< 15 LOC):**
   - Every function and method body must be **strictly under 15 lines of code (LOC)** (excluding docstrings and blank lines).
   - Apply the Single Responsibility Principle (SRP): if a function exceeds 15 LOC or does more than one logical step, extract well-named private helper functions (`_helper_name`).

2. **Meaningful Naming (Self-Documenting Code):**
   - **Functions/Methods:** Must start with clear action verbs describing exact intent and return behavior (e.g., `validate_workflow_transition`, `build_mcp_tool_schema`, `resolve_next_node`). Never use vague names like `process`, `handle`, `do_work`, or `manager`.
   - **Variables:** Use descriptive domain nouns (`pending_approval_token`, `remaining_retry_attempts`). Avoid single-letter names (`x`, `d`, `i`) or cryptic abbreviations (`tmp`, `val`, `res`, `cfg`), except standard loop indices or idiomatic comprehensions.
   - **Constants:** Define all magic numbers and fixed strings as module-level `UPPER_SNAKE_CASE` constants with `Final` typing (e.g., `MAX_AGENT_TOOL_ITERATIONS: Final[int] = 5`).

3. **Low Cyclomatic Complexity & Guard Clauses:**
   - Prefer early returns (guard clauses) over nested `if/else` blocks. Maximum nesting depth is **2 levels**.
   - Avoid boolean flag arguments in functions; split into two explicit functions instead.
