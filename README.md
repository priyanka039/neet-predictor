# NEET UG College & Rank Predictor

A full-stack tool to predict NEET-UG (India) college admission probabilities and
rank from score, for both AIQ (All India Quota, run by MCC) and state-quota
counselling. This repository is built in phases; **Phase 1 (data pipeline
proof-of-concept)** is implemented first.

## Guiding principles (non-negotiable)

- Every prediction must show probability/confidence, never a bare promise.
- Every data point must be traceable to its source URL.
- Never fabricate or interpolate data for a college-year with no scraped record —
  show "no data" rather than guessing silently.
- Only backtested accuracy numbers — no marketing-style "99% accurate" claims.

## Phase 1 PoC scope (what is implemented now)

One end-to-end scraper for the **MCC archive, AIQ Round 1, 2025**:

1. Discover + download the live allotment PDF (respecting `robots.txt` + polite delay).
2. Store the raw PDF alongside a `.meta.json` sidecar (never discard the original).
3. Parse the per-candidate allotment table (text-vs-scanned detection first).
4. Validate rows; flag (not drop) rows missing rank/college/category.
5. Load raw allotments into SQLite, then **derive** cutoffs by aggregation.
6. Print a coverage summary.

### Key data modelling note

MCC publishes **per-candidate allotment lists** (rank, quota, institute, course,
allotted category, candidate category), not pre-computed cutoff tables. So we store
the raw allotment rows and **derive** `opening_rank` / `closing_rank` /
`total_seats_category` by grouping per `(college, course, category, quota, year, round)`:

- `opening_rank = min(rank)`, `closing_rank = max(rank)`, `total_seats_category = count(*)`
- Grouping uses **`allotted_category`** (the category of the seat awarded), NOT the
  candidate's home category. A reserved-category candidate allotted a UR seat counts
  toward the UR cutoff. `candidate_category` is stored only as an attribute.

College identity across years is resolved via a `college_aliases` table (alias lookup
-> normalized-name match -> create), because MCC naming is inconsistent year to year.

## Project structure

```
backend/
  pipeline/
    db.py            # sqlite engine + schema bootstrap
    schema.sql       # DDL for all tables
    scrapers/
      base.py        # AbstractScraper plugin interface (for future states)
      mcc.py         # MCC archive scraper (PoC)
    parsers/
      pdf_tables.py  # text-vs-scanned detection + pdfplumber extraction
    load.py          # validation, college/alias resolution, cutoff derivation
  scripts/
    init_db.py       # create data/neet.db from schema.sql
    run_mcc_poc.py   # end-to-end PoC entrypoint
  tests/
    test_parser.py
  requirements.txt
frontend/            # Phase 5 Next.js app (see frontend/README.md)
data/
  raw/               # original downloaded PDFs + .meta.json sidecars
  parsed/            # intermediate CSV + *_review.csv for flagged rows
  neet.db            # sqlite (created by init_db)
```

## Setup & run (Windows / PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# create the database
python scripts/init_db.py

# run the MCC AIQ Round 1 2025 proof-of-concept
python scripts/run_mcc_poc.py
```

If MCC blocks the automated download at runtime, manually download the AIQ Round 1
2025 allotment PDF into `data/raw/` and re-run with:

```powershell
python scripts/run_mcc_poc.py --pdf data/raw/<your_file>.pdf --source-url <url>
```

## Notes / deferred items

- **Camelot** table extraction is intentionally deferred (it needs a Ghostscript
  system install). The PoC uses `pdfplumber`; Camelot can be added later as a fallback.
- OCR for scanned PDFs is not implemented yet — scanned inputs are detected and
  reported rather than silently mis-parsed.

## Phase 2 — percentile normalization (implemented)

- **`normalized_percentile`**: closing AIR vs that year's NTA total **appeared**
  count. Primary cross-year modeling input for Phase 3+.
- **`category_percentile`**: approximate proxy only — **not** a true
  category-internal percentile. AIR is all-India; the denominator is the NTA
  category *qualified* pool. Only loosely meaningful when AIR ≪ pool size; NULL
  when AIR exceeds the pool. **Do not use for precise Phase 3 modeling.** If we
  need true category-internal ranks later, derive ordinal rank within each
  `(year, category)` from the `allotments` table.

Load verified NTA figures (dry-run by default):

```powershell
python scripts/load_nta_stats.py          # review only
python scripts/load_nta_stats.py --commit # insert + backfill cutoffs
```

## Phase 3 — admission probability model (implemented)

Logistic admission probability from historical closing `normalized_percentile`.
Point estimate = recency-weighted mean; band width derived from per-category
backtest MAE (wider for UR, narrower for OBC/EWS); `disruption_flag` years get
1.5× wider bands. **Isotonic calibration** (fit on [2021,2022]→2023) maps raw
sigmoid output to calibrated `p_admit_calibrated`. Cells with `<3` years history
or PwD categories are `low_confidence`.

```powershell
python scripts/admission_report.py
python scripts/isotonic_calibration_report.py   # calibration before/after
python scripts/backtest.py
```

Phase 4 API field contract is defined in `pipeline/admission.py` (`CollegeAdmissionResult`).

## Phase 4 — FastAPI (implemented)

```powershell
cd backend
uvicorn api.main:app --reload
# Swagger: http://127.0.0.1:8000/docs
```

## Phase 5 — Next.js frontend (implemented)

```powershell
cd frontend
copy .env.local.example .env.local
corepack pnpm install   # or npm install if npm works
corepack pnpm run dev   # http://localhost:3001/predict (port 3001 if 3000 busy)
```

Set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` (default `http://127.0.0.1:8000`).
