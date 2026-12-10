# Night Watch Operations Dashboard (Frontend)

Internal bank fraud operations dashboard for monitoring, inspecting, and replaying the Night Watch deterministic fraud-rule engine.

## Stack
- React 18 + TypeScript + Vite
- React Router v6 + TanStack Query v5
- Lucide Icons + local operations-room CSS token system
- Vitest + React Testing Library

## Quick Start
```powershell
cd frontend
npm install
npm run dev
```
The Vite dev server runs at `http://localhost:5173` and proxies `/health`, `/decide`, and `/api` to the local Night Watch backend at `http://127.0.0.1:8000`.

## Scripts
- `npm run typecheck` — strict TypeScript check (`tsc --noEmit`)
- `npm run test` — Vitest + RTL test suite
- `npm run build` — production bundle (`dist/`)

## API Assumptions & Demo Mode
- The official Night Watch competition backend exposes **`GET /health`** and **`POST /decide`**.
- **Replay lab** sends deliveries directly to live `POST /decide` and compares every graded field against expected Night 0 outputs.
- Operations views (`Command center`, `Sessions`, `Event stream`, `Rules and compiler`, `Ledger and holds`, `Diagnostics`) target the conceptual read-only `/api/admin/*` contract in **Live API** mode, or use an isolated in-memory Night 0–shaped **Demo data** adapter (clearly badged `Demo data`).
- Failed live API requests never silently fall back to demo data; they display an explicit error state with Retry.
