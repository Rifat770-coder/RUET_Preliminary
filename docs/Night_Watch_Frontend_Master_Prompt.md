# Night Watch Frontend — Full Admin Dashboard Master Prompt

```text
You are a senior product designer, frontend architect, data-visualization engineer, and accessibility-focused React developer.

I am building the frontend for the RUET CSE Fest 2K27 Byte City AI Hackathon project, Mission 01: Night Watch.

Night Watch is a deterministic, stateful banking fraud-rule engine. The frontend is an internal operations dashboard for the team to monitor, debug, replay, and demonstrate the engine. It is not a customer banking app and it is not a marketing landing page.

The official backend behavior is defined by:

1. Night_Watch_Problem_Statement.pdf
2. Night_Watch_Rule_Language.pdf
3. Night_Watch_Night_0.json

Do not change, simplify, or invent backend behavior. The frontend must visualize the backend accurately. If the backend does not expose a required field, show an explicit unavailable state instead of fabricating data.

## Primary goal

Build a polished, distinctive, competition-ready full admin dashboard that helps the team answer these questions quickly:

- Is the service healthy?
- What is happening in each simulated night?
- Which events are pending, processed, duplicated, delayed, stale, or out of order?
- Which rules matched and why?
- What facts/features were read by the rules?
- What happened to each account balance?
- Which holds are open, resolved, or capacity-exceeded?
- Which accounts are frozen?
- What did an analyst verdict change?
- Can we replay Night 0 and inspect the exact result?
- Where are hidden-test and production risks likely to appear?

## Technology requirements

Use this stack unless there is a strong reason to change it:

- React
- TypeScript
- Vite
- Tailwind CSS core utilities only, or a small locally defined CSS token system
- React Router
- TanStack Query for server state if a real backend API is available
- Recharts or another lightweight chart library only where charts improve understanding
- Lucide icons or another consistent icon set
- Vitest and React Testing Library

Do not use browser localStorage or sessionStorage in the Claude artifact environment. If persistence is needed in a local prototype, use in-memory React state. In the actual deployed application, use the backend or an explicit persistence API.

Do not use an LLM in the frontend runtime for decisions. The frontend displays backend decisions; it must never independently approve, hold, decline, freeze, or modify ledger state.

## Visual direction

Design the interface for fraud analysts and backend engineers, not generic SaaS users.

Create a distinctive visual identity inspired by a night operations room in a bank: deep midnight navy as the working canvas, restrained paper-white surfaces for readable data, and a single signal-orange accent for live risk attention. Use cool cyan only for healthy/active telemetry and muted violet only for ruleset/version context.

Suggested token direction:

- Canvas: #07111F
- Panel: #0D1B2A
- Raised panel: #12263A
- Text: #E8F0F7
- Muted text: #8EA5B8
- Signal orange: #FF9F43
- Healthy cyan: #59D9E8
- Risk red: #F06A6A
- Hold violet: #A78BFA
- Divider: #20394F

Use a highly legible UI typeface such as IBM Plex Sans, Inter, or Source Sans 3. Use a restrained monospace face only for event IDs, account IDs, seq numbers, timestamps, HTTP status, rule IDs, hashes, and machine facts. Do not use monospace for every label.

Avoid generic dashboard styling:

- Do not use a hero gradient.
- Do not make every section a rounded card.
- Do not use random decorative blobs.
- Do not use excessive all-caps labels.
- Do not use meaningless charts.
- Do not use large marketing-style headings.
- Do not make all data equally visually prominent.

The memorable element should be a compact “night signal” rail: a thin live status strip that shows service health, active session count, current risk pressure, and event latency without competing with the operational tables.

Use sentence case for interface copy. Use plain, descriptive labels. Make errors actionable and specific.

## Layout

Desktop layout:

- Fixed narrow left navigation rail with Night Watch mark and six primary destinations.
- Top utility bar with environment, connection status, refresh time, and selected session.
- Main content area with strong left alignment and dense but breathable data layout.
- Right-side detail drawer for event/rule/account inspection where appropriate.

Navigation:

1. Command center
2. Sessions
3. Event stream
4. Rules and compiler
5. Ledger and holds
6. Replay lab

The default page should be Command center.

Mobile behavior:

- Collapse left navigation into a top menu.
- Keep the selected session visible.
- Convert dense tables into stacked rows with expandable detail.
- Preserve keyboard accessibility and visible focus.

## Command center

Create a calm, high-information operations overview.

Show:

- Service health: healthy/degraded/offline
- API latency: p50, p95, p99
- Requests per minute
- Active sessions
- Events processed
- Duplicate events
- Out-of-order events
- Open holds
- Frozen accounts
- Rule compilation failures
- Recent decision distribution: APPROVE, HOLD, DECLINE, ACK

Use a compact time-series chart for latency and a clear decision distribution visualization. Do not overuse charts.

Add a “What needs attention” section with actionable items such as:

- 3 sessions waiting on a sequence gap
- 2 open holds near analyst capacity
- 1 ruleset compilation failure
- elevated stale-sequence responses

Each item must link to the relevant filtered view.

Add a recent activity table with:

- timestamp
- session ID
- seq
- event type
- decision/status
- account
- ruleset version
- latency

## Sessions page

Show all active and recently completed simulated nights.

Columns:

- session ID
- night/path
- status
- next expected seq
- last processed seq
- ruleset version
- account count
- open holds
- frozen account count
- last activity

Provide filters for:

- active/completed/error
- ruleset version
- session ID
- risk state

Clicking a session opens a session workspace containing:

- session summary
- event timeline
- account balances
- active ruleset
- open holds
- frozen accounts
- processing diagnostics

## Event stream page

Build a high-quality event inspection table.

Columns:

- arrival time
- event ts
- seq
- type
- session ID
- account ID
- customer ID
- processing state
- decision
- reason codes
- matched rules
- balance after
- latency

Use visual markers for:

- out-of-order arrival
- duplicate
- missing/gap
- stale sequence
- validation error
- 422 compilation failure
- HOLD
- DECLINE
- FREEZE action

Clicking a row opens a detail drawer with tabs:

1. Event payload
2. Response
3. Facts read
4. Rule trace
5. Ledger effect
6. Timing

Never hide important information behind color alone. Include text, icon, or status code.

## Rule and compiler page

Show the active ruleset for the selected session.

For every rule display:

- rule ID
- priority
- enabled state
- original English text
- compiled condition tree
- decision
- reason
- freeze flag
- stop/continue behavior
- compile status

Include a split view:

- left: original English rule text
- right: canonical compiled AST rendered as a readable tree

Use examples such as:

```text
f.failed_logins_45m >= 2
AND f.mins_since_sim_swap <= 60
→ HOLD / ACCOUNT_TAKEOVER
→ continue checking
```

Add a “facts used” panel showing which event fields, built-in facts, and features the rule reads.

Do not pretend to compile rules in the frontend. The frontend should render compiler output received from the backend. If compiler output is unavailable, show “Compiler trace unavailable”.

## Ledger and holds page

Show account-level financial state.

Account table:

- account ID
- customer ID
- available balance
- reserved amount
- opening balance
- frozen state
- incoming credits
- approved debits
- open holds
- last event

Hold table:

- hold seq
- session ID
- account ID
- amount
- event type
- created at
- analyst capacity hour
- status
- verdict
- resolution time

Use a waterfall or simple ledger timeline to show:

```text
Opening balance
+ incoming credit
- approved debit
- open reservation
= available balance
```

Do not use a decorative finance chart. The visual must help verify conservation and state transitions.

## Replay lab page

Make Night 0 replay a first-class feature.

Capabilities:

- upload or select Night_Watch_Night_0.json
- show delivery order
- show logical seq order
- replay step-by-step
- pause and resume
- inspect each request and response
- compare actual response with expected response
- highlight field-level differences
- show final balance and Taka result
- export a replay report

The replay page must make it obvious that Night 0 is a practice file and not the hidden test set.

Add an adversarial test mode for locally generated scenarios:

- duplicate delivery
- seq 1, 3, 2 ordering
- simultaneous withdrawals
- missing event gap
- ruleset update before a feature is first used
- HOLD followed by FRAUD or LEGIT verdict

The frontend may generate test payloads only when connected to an explicitly marked local/test backend. It must not mutate production state accidentally.

## Diagnostics page

Show engineering diagnostics without exposing secrets.

Include:

- request latency histogram
- response status distribution
- error code distribution
- rule compile failures
- duplicate rate
- out-of-order rate
- stale sequence rate
- memory/session counts if available
- feature calculation timing if available
- slowest requests
- recent structured log entries

Provide filters by session, event type, ruleset version, and time range.

## Data and API integration

Define a typed frontend API client. Do not scatter fetch calls through components.

Create adapters for these conceptual backend resources:

- health
- overview metrics
- sessions
- events
- event details
- rulesets
- accounts
- holds
- replay
- diagnostics

If the backend API is not yet available, create a mock adapter with realistic Night 0 data. Keep mock data clearly separated from production API code and add a visible “Demo data” indicator.

Never silently replace failed API data with fake successful data. Show the error state and offer retry.

Every loading, empty, error, and stale-data state must be designed.

## Component architecture

Use reusable components:

- AppShell
- NavigationRail
- TopBar
- NightSignalRail
- StatusBadge
- MetricTile
- DataTable
- FilterBar
- EventRow
- EventDetailDrawer
- RuleTree
- FactInspector
- LedgerTimeline
- HoldTable
- SessionWorkspace
- ReplayTimeline
- DiffViewer
- EmptyState
- ErrorState
- LoadingState
- Toast/Notification

Keep domain logic outside visual components. Use hooks for data fetching and state orchestration.

## Accessibility

Meet WCAG-minded practices:

- keyboard navigation for all interactive controls
- visible focus rings
- semantic table markup
- accessible drawer/dialog behavior
- screen-reader labels for icons
- color is never the only status indicator
- sufficient contrast
- reduced-motion support
- sensible tab order
- no flashing alerts

## Security and safety

- Never display API keys, tokens, credentials, or raw secrets.
- Redact sensitive headers and environment variables.
- Escape all user-provided memo/name text.
- Treat uploaded JSON as untrusted data.
- Do not execute uploaded scripts.
- Make destructive or state-changing actions impossible by default in the monitoring dashboard.
- Clearly separate read-only monitoring from local test/replay actions.

## Performance

- Virtualize large event tables.
- Paginate or window event history.
- Avoid rendering thousands of DOM nodes.
- Debounce filters.
- Memoize expensive rule-tree and fact displays.
- Refresh metrics at a controlled interval.
- Pause polling when the browser tab is hidden.
- Use stale-while-revalidate behavior where appropriate.
- Do not refetch the entire event history after every event.

## Testing

Create tests for:

- navigation and routing
- loading states
- error states
- empty states
- filters
- session selection
- event detail drawer
- rule AST rendering
- facts rendering
- ledger balance display
- hold status display
- Night 0 replay
- actual-vs-expected diff view
- responsive layout
- keyboard navigation
- accessibility labels
- API error handling
- demo data separation

## Deliverables

Produce:

1. A design token system.
2. A responsive application shell.
3. All six dashboard destinations.
4. Mock API adapters using Night 0-shaped data.
5. Typed API client interfaces ready for the real backend.
6. Loading, error, empty, and stale-data states.
7. Night 0 replay interface.
8. Tests for the important interactions.
9. README with setup, environment variables, API assumptions, and demo mode instructions.
10. A visual review checklist.

## Development workflow

Work in phases. Do not generate the whole frontend blindly in one step.

After every phase:

1. Show changed files.
2. Explain design decisions.
3. Run tests and type checking.
4. Report failures honestly.
5. Check responsive behavior.
6. Review keyboard accessibility.
7. Check that the frontend does not invent backend behavior.
8. Identify hidden-test/demo risks.

Start with a compact design plan, token system, ASCII wireframes, route map, component map, and API contract assumptions. Do not write implementation code until the design plan is reviewed for uniqueness and consistency.
```

## Frontend Phase Prompts

### Phase 1 — Product and visual architecture

```text
Using the Night Watch frontend master prompt, produce only the frontend product/design architecture.

Deliver:

1. Design token system
2. Color, typography, spacing, and density decisions
3. Route map
4. Desktop and mobile ASCII wireframes
5. Component hierarchy
6. Typed API resource assumptions
7. Mock data shape
8. Loading/error/empty/stale states
9. Accessibility plan
10. Performance plan

The design must feel like a bank fraud operations room, not a generic SaaS dashboard. Identify and remove any generic AI-dashboard patterns before implementation.
Do not write UI code yet.
```

### Phase 2 — Application shell

```text
Implement the Night Watch frontend shell only.

Build:

- React + TypeScript + Vite setup
- routing
- dark operations-room design tokens
- NavigationRail
- TopBar
- NightSignalRail
- responsive desktop/mobile layout
- keyboard focus styles
- reduced-motion support
- loading, error, and empty state primitives

Use realistic static data only for layout. Do not invent backend decisions.
Run type checking and tests before continuing.
```

### Phase 3 — Typed API and mock adapter

```text
Implement a typed API client and a separate mock adapter.

Resources:

- health
- overview metrics
- sessions
- events
- event details
- rulesets
- accounts
- holds
- replay
- diagnostics

Use Night 0-shaped data in demo mode.
Show a visible Demo data indicator.
Never silently substitute mock data when the real API fails.
Add loading, error, stale, and retry behavior.
Add tests for the adapters and error handling.
```

### Phase 4 — Command center and sessions

```text
Implement:

- Command center
- Sessions page
- session selection
- metric tiles
- latency chart
- decision distribution
- what-needs-attention list
- recent activity table
- session workspace entry point

Use compact, high-information layouts. Avoid decorative charts and repeated rounded cards.
Add filters and keyboard-accessible interactions.
```

### Phase 5 — Event stream and detail inspection

```text
Implement:

- Event stream page
- filters
- virtualized or paginated event table
- out-of-order/duplicate/gap/stale/error markers
- event detail drawer
- payload tab
- response tab
- facts tab
- rule trace tab
- ledger effect tab
- timing tab

Use backend-provided values only. Clearly show unavailable fields instead of fabricating them.
Add tests for filtering, drawer behavior, keyboard navigation, and error states.
```

### Phase 6 — Rules and compiler visualization

```text
Implement the Rules and compiler page.

Show:

- active ruleset
- rule ID
- priority
- enabled state
- original English text
- canonical compiled AST
- outcome
- reason
- freeze
- stop/continue
- compile status
- facts used

Build a readable rule tree and split original-text/compiled-AST view.
Do not compile rules in the frontend. Render compiler output from the backend or show Compiler trace unavailable.
```

### Phase 7 — Ledger, holds, and freezes

```text
Implement the Ledger and holds page.

Show:

- account balances
- opening balance
- reserved amount
- frozen status
- credits
- approved debits
- open holds
- resolved holds
- analyst verdicts
- ledger timeline

Make the balance equation visually inspectable:
opening balance + credits - approved debits - open reservations = available balance.

Do not introduce a decorative finance chart. Focus on auditability and correctness.
```

### Phase 8 — Replay lab

```text
Implement the Night 0 Replay Lab.

Features:

- select/upload Night_Watch_Night_0.json
- delivery-order timeline
- logical seq-order timeline
- step-by-step replay
- pause/resume
- request/response inspection
- actual-vs-expected field diff
- final balance
- Taka result
- exportable replay report
- explicit Practice night / not hidden test set messaging

Add local-only adversarial test controls for duplicate, out-of-order, gap, concurrent withdrawal, ruleset update, and analyst verdict scenarios.
Never allow test controls to mutate production state.
```

### Phase 9 — Diagnostics and competition polish

```text
Implement the Diagnostics page and perform a competition-grade frontend review.

Check:

- latency histogram
- status and error distribution
- duplicate/out-of-order/stale rates
- compiler failures
- slow requests
- recent structured logs without secrets
- filters and time range controls
- responsive behavior
- accessibility
- reduced motion
- keyboard navigation
- API failure handling
- large-table performance
- demo-mode separation

Run tests, type checking, build, and a manual visual review. Produce a final risk report and list every remaining assumption about backend endpoints.
```

## Important frontend rules

```text
Do not change the official Night Watch backend specification.
Do not add customer-facing banking features.
Do not make decisions in the frontend.
Do not use an LLM at runtime for fraud decisions.
Do not hide unavailable data by showing fake values.
Do not use Night 0 answers as hardcoded production logic.
Do not expose secrets.
Do not use browser storage in the artifact prototype.
Do not claim backend integration is complete until the actual API contract is verified.
```
