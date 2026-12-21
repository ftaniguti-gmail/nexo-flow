# Spec 12: Visual Workflow Canvas & Management Console (`frontend`)

## 1. Overview
This specification defines the **NexoFlow** web frontend (`frontend/`), a Next.js + TypeScript application built around **React Flow (`@xyflow/react`)**. It connects exclusively to the FastAPI REST API (`/api/v1/...`) to provide visual BPMN-style workflow modeling, registry management (LLMs, Skills, MCP Servers), Human-in-the-Loop approval queues, live execution trace overlays, FinOps dashboards, and **Vibe-Flow** (natural language prompt-to-graph generation).

## 2. Tech Stack & Directory Structure
- **Framework:** Next.js 15 (App Router), React 19, TypeScript (`strict: true`)
- **Canvas & Layout:** `@xyflow/react` + `@dagrejs/dagre` (auto-layout)
- **UI & State:** Tailwind CSS, Shadcn UI, TanStack Query, Zustand (canvas editor state), Zod
```text
frontend/
├── src/
│   ├── app/
│   │   ├── (auth)/login/              # Login & registration pages
│   │   └── (dashboard)/
│   │       ├── workflows/[id]/        # Visual Canvas Studio & Live Trace mode
│   │       ├── approvals/             # Human-in-the-Loop inbox
│   │       ├── registries/            # LLM Models, Skills, and MCP Servers CRUD
│   │       └── finops/                # Token spend, traces, and monthly budget controls
│   ├── components/
│   │   ├── canvas/                    # Custom React Flow nodes (Trigger, Agent, Router, HITL, Action)
│   │   └── inspector/                 # Dynamic right-hand property drawer per selected node
│   └── lib/
│       └── api-client.ts              # Typed HTTP client with JWT attachment & error handling
```

## 3. Core Functional Views
1. **Visual Canvas Studio (`/workflows/[id]`):**
   - **Left Palette:** Drag-and-drop node library (`Trigger`, `Agent`, `Router`, `Human Approval`, `Action`).
   - **Center Canvas:** Renders `WorkflowDefinition` (`nodes` + `edges`) with custom node cards displaying attached LLM alias, Skill count, MCP tool badges, and Eval indicator.
   - **Right Property Inspector:** Context-sensitive form editing the selected node's prompt, LLM dropdown, multi-select Skills, MCP tool checkboxes, `Router` conditions, or `Human Approval` SLA.
   - **Vibe-Flow Bar:** Text prompt input (*"Describe your workflow..."*) calling `POST /api/v1/workflows/generate-from-prompt` to populate valid React Flow nodes/edges automatically.
2. **Live Trace & Replay Overlay:**
   - Toggling **Run History** overlays execution telemetry directly onto canvas nodes: status border colors (`green` = completed, `amber` = `WAITING_HUMAN`, `red` = failed/eval blocked), latency badge (`ms`), USD cost (`\$0.0042`), and Eval score (`0.94`), plus a slide-over drawer inspecting raw `StepSpan` inputs/outputs.
3. **Human-in-the-Loop Inbox (`/approvals`):**
   - Lists `PENDING` approval checkpoints showing the agent's context snapshot, instructions, SLA countdown, and one-click **Approve** / **Reject** actions with comment input.
4. **Registries & FinOps Console (`/registries`, `/finops`):**
   - Forms to register LLM models (with masked keys & pricing), Markdown Skill editor, MCP Server config (`stdio`/`HTTP` + tool approval toggles), and FinOps budget bar with per-workflow cost breakdown.

## 4. Acceptance Criteria (TDD & E2E)
1. **Component & State Tests (`Vitest` + `React Testing Library`):**
   - Graph serializer converts React Flow `Node[]`/`Edge[]` state into valid `WorkflowDefinition` JSON matching `Spec 02` without data loss.
   - Property Inspector updates node configuration in Zustand store and validates required fields via Zod.
   - Live Trace overlay maps `ExecutionTrace` spans to the matching `node_id` badges accurately.
2. **End-to-End Smoke Tests (`Playwright`):**
   - Covers login -> creating an LLM/Skill -> building a 3-node workflow on canvas -> publishing -> approving a `WAITING_HUMAN` run.
