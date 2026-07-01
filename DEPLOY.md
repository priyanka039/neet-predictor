# Deployment: Render free (API) + Vercel (frontend)

## Render free plan limits

**No Shell. No persistent disk.** You cannot SSH in or upload files after deploy.

The database (`data/neet.db`, ~22 MB) is gitignored locally, so Render had an empty DB
and crashed with `no such table: cutoffs`.

You must ship `neet.db` **inside the deploy** using one of the two options below.

---

## Option A — Commit `neet.db` to git (easiest)

GitHub allows files up to 100 MB. Your DB is ~22 MB.

**On your PC:**

```powershell
cd c:\Users\priya\OneDrive\Desktop\neet-predictor

# Stop ignoring the database (one-time edit to .gitignore — remove the neet.db lines)
git add data/neet.db
git add .
git commit -m "Add neet.db for Render deploy"
git push
```

**Render settings:**

| Field | Value |
|---|---|
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt && python scripts/init_db.py && python scripts/fetch_db.py` |
| Start Command | `uvicorn api.main:app --host 0.0.0.0 --port $PORT` |
| Health Check | `/health` |

`fetch_db.py` sees the file in the cloned repo and skips download.

**Verify:** `https://YOUR-API.onrender.com/health` → `"prediction_data_ready": true`

---

## Option B — GitHub Release + `NEET_DB_URL` (keep DB out of git)

1. On GitHub → your repo → **Releases** → **Create release**
2. Upload `data/neet.db` as a release asset
3. Copy the **direct download URL** (ends in `/neet.db`, not the release page HTML)

**Render → Environment:**

| Key | Value |
|---|---|
| `NEET_DB_URL` | `https://github.com/YOU/REPO/releases/download/v1.0/neet.db` |

Same build command as Option A. `fetch_db.py` downloads the DB during **build**.

Re-downloads on every deploy (~22 MB) — slower builds but keeps git small.

---

## Render service settings (copy-paste)

```
Root Directory:  backend
Build Command:   pip install -r requirements.txt && python scripts/init_db.py && python scripts/fetch_db.py
Start Command:   uvicorn api.main:app --host 0.0.0.0 --port $PORT
Health Check:    /health
```

Push the latest code (startup fixes + `fetch_db.py`) before redeploying.

---

## Vercel (frontend)

| Field | Value |
|---|---|
| Root Directory | `frontend` |
| Install | `pnpm install` |
| Build | `pnpm build` |

**Environment variable:**

| Key | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `https://YOUR-API.onrender.com` |

Redeploy after setting. Open `https://YOUR-PROJECT.vercel.app/predict`

---

## Free tier gotchas

| Issue | What to do |
|---|---|
| API sleeps after ~15 min idle | Wait 30–60s on first request |
| No disk = DB reset on redeploy | DB must come from git or `NEET_DB_URL` every build |
| `prediction_data_ready: false` | DB not shipped — redo Option A or B |
| Vercel form broken | Wrong `NEXT_PUBLIC_API_URL` or API still waking up |

---

## Checklist

- [ ] Code pushed (includes `fetch_db.py` + startup fixes)
- [ ] `neet.db` shipped via **Option A** or **Option B**
- [ ] Render build succeeds (check logs for “neet.db already present” or “Saved neet.db”)
- [ ] `/health` → `prediction_data_ready: true`
- [ ] Vercel `NEXT_PUBLIC_API_URL` set → redeploy frontend
