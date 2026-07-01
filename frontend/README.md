# NEET College Finder — Frontend (Phase 5)

Next.js 14 App Router frontend with a student-friendly purple theme and plain-English copy.

## Setup

```powershell
cd frontend
copy .env.local.example .env.local
corepack pnpm install
```

Start the API first (from `backend/`):

```powershell
uvicorn api.main:app --reload
```

Then start the frontend:

```powershell
corepack pnpm run dev
```

Open http://localhost:3001/predict

## Environment

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` | FastAPI base URL |

## Pages

- `/predict` — main college finder (hero, form, Good chance / Possible / Unlikely tiers)
- `/college/[id]` — historical cutoffs and trend chart
- `/about` — honest limitations, accuracy checks, data sources

## Design

- Purple brand palette (`#10002B` – `#EBC9FF`)
- Plus Jakarta Sans typography
- Plain English copy in `src/lib/student-copy.ts` — no jargon on the main path
