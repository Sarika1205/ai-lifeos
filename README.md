# AI LifeOS

Privacy-first behavioural monitoring for older adults who live independently. AI LifeOS learns each person's own daily routine (sleep, activity, meals, medication confirmations, calls, mood), flags sustained deviations from that personal baseline with a plain-language explanation, and helps family members and caregivers coordinate a human check-in. The person being monitored decides which signals are shared.

> **Not a medical device.** AI LifeOS does not diagnose, treat or predict any medical condition. It only reports changes relative to a person's own recorded routine and always asks a human to verify. In an emergency, call your local emergency number.

[![CI](https://github.com/Sarika1205/ai-lifeos/actions/workflows/ci.yml/badge.svg)](https://github.com/Sarika1205/ai-lifeos/actions/workflows/ci.yml)

## Live demo

- **API (interactive docs):** https://ai-lifeos-api.onrender.com/docs
- The API runs on Render's free tier and sleeps when idle; the first request after a pause can take 30-60 seconds.
- Without `DATABASE_URL` the demo stores data on the instance disk, so it is reset on redeploy. Use **Generate SYNTHETIC demo data** (labelled as synthetic everywhere) to explore alerts without real data.

## Features

- **Three roles, one care circle.** Elders, family members and caregivers register separately. Family members create a profile or are invited by the elder / profile owner; every elder-scoped endpoint checks membership and returns 403 otherwise.
- **Elder-controlled consent.** Per-signal consent (activity, sleep, meals, medication, communication, mood, location) plus a switch to pause all sharing. Non-consented signals are rejected on write and hidden on read.
- **Personal baseline.** Observations are aggregated per day; for each metric the baseline is the mean, standard deviation and sample count over the person's own history (the two most recent days excluded).
- **Explainable anomaly detection.** See [Anomaly engine](#anomaly-engine). Each alert states what changed, the normal pattern, the current observation, a confidence score, severity, possible benign explanations and a suggested human action. Re-running analysis on the same evidence never creates duplicate alerts.
- **Weekly report.** Period averages versus baseline, a 0-100 routine stability score, recent alerts, unconfirmed medication doses and the share of synthetic data.
- **Grounded Q&A.** Answers common questions ("anything unusual?", "what changed this month?", "when should I check in?", "medication reminders?") from stored observations only and returns the dates and values used as evidence. Questions are routed by keyword to fixed queries; no LLM is involved, so it cannot invent observations.
- **Medications.** Schedules and reminders; only the elder can self-confirm a dose, and a confirmation is recorded as `self_confirmed`, never as "taken".
- **Care tasks.** Shared task list with claim / complete; a second claim on the same task returns 409 so two people do not unknowingly duplicate work.
- **SOS.** Creates a high-severity alert and returns a four-level escalation plan (elder, family, caregiver, emergency number).
- **Audit and data rights.** Audit log of profile, consent, analysis, export and deletion actions; full JSON export; deletion of observations, alerts and medication history.
- **Synthetic demo data.** Generated only by an explicit endpoint, stored with `source=synthetic`, and flagged in every alert, report and answer.

### Anomaly engine

Implemented in [`backend/lifeos/anomaly.py`](backend/lifeos/anomaly.py):

1. Requires at least 7 days of data. Builds the per-metric baseline from all days except the two most recent.
2. Scores the mean of the two most recent days with a z-score against the baseline. The standard deviation is floored per metric (for example 0.5 h for wake time, 600 steps) so a very regular routine does not turn small changes into alerts.
3. Direction-aware: for steps, meals, calls, mood and medication confirmations only decreases are flagged.
4. Flags `|z| >= 2.5`. A change is "sustained" when both recent days individually exceed the threshold. Severity is `high` for `|z| >= 5` and sustained, `medium` for `|z| >= 3.5`, otherwise `low`. Confidence is a heuristic in `[0.4, 0.95]` that grows with `|z|`, persistence and history length; it is not a calibrated probability.
5. With 21 or more days of history, a scikit-learn Isolation Forest is fitted on the daily metric vectors and its anomaly score for the latest day is attached to each finding as a secondary multivariate signal. It does not by itself trigger alerts.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React + TypeScript SPA<br/>elder / family / caregiver views"]
    end
    subgraph Vercel
        SPA["Static build (Vite)"]
        RW["Rewrite /api/* to Render"]
    end
    subgraph Render
        API["FastAPI<br/>JWT auth, role + consent checks"]
        ENG["Baseline + anomaly engine<br/>z-score, Isolation Forest"]
    end
    DB[("PostgreSQL<br/>or SQLite fallback")]

    UI --> SPA
    UI -- "fetch /api/..." --> RW --> API
    API --> ENG
    API --> DB
```

`backend/app.py` creates the FastAPI app and mounts the routers in `backend/lifeos/routers/` (`auth`, `elders`, `insights`, `care`, `data`). Access control is centralised in `lifeos/security.py`; ORM models are in `lifeos/models.py`.

## Privacy and ethics

| Concern | Mitigation |
|---|---|
| Family over-monitoring | The elder controls per-signal consent and can pause sharing; only the elder (or an owner, for a profile with no elder account) can change consent |
| Access to another person's data | Every elder-scoped endpoint checks care-circle membership |
| Credential theft | PBKDF2-SHA256 salted password hashes; signed JWTs that expire (default 12 hours); HTTPS on Vercel and Render |
| Fabricated care claims | Family members cannot confirm medication; only elder self-confirmation, labelled as such |
| Silent data access | Audit log of profile, consent, analysis, export and deletion actions, visible to the care circle |
| Retention | Export and delete endpoints |
| Misleading output | Synthetic data is labelled everywhere; alerts list benign explanations and recommend a human check-in rather than a conclusion |

## Tech stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, PyJWT, NumPy, scikit-learn
- **Database:** PostgreSQL (production) or SQLite (local / fallback)
- **Hosting:** Vercel (frontend), Render via Docker (API)
- **CI:** GitHub Actions (pytest, TypeScript build)

## Local setup

Prerequisites: Python 3.11+ and Node.js 20+.

```bash
# Backend: http://localhost:8000 (docs at /docs)
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload

# Frontend: http://localhost:5173 (second terminal)
cd frontend
npm ci
npm run dev
```

In development the frontend calls `http://localhost:8000`. Register a family account, add a person, then use **Generate SYNTHETIC demo data** and **Run analysis** to see alerts.

## Configuration

Backend environment variables (see [`backend/.env.example`](backend/.env.example)):

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | No | PostgreSQL connection string. Unset: SQLite file `lifeos.db` |
| `JWT_SECRET` | Yes, in production | Secret used to sign access tokens |
| `JWT_EXPIRE_MINUTES` | No | Access-token lifetime in minutes, default 720 |
| `CORS_ORIGINS` | No | Comma-separated allowed origins, default `*` (bearer-token auth, no cookies) |

Frontend build variables (see [`frontend/.env.example`](frontend/.env.example)):

| Variable | Required | Description |
|---|---|---|
| `VITE_API_URL` | No | API base URL. Unset in a production build: requests go to same-origin `/api`, proxied by `vercel.json` |

## Tests

```bash
cd backend
pytest -q
```

The suite covers the end-to-end family flow (access control, synthetic data, baseline, alert generation and de-duplication, acknowledgement, report, Q&A, task claim conflicts, medication confirmation rules, SOS, deletion rights), elder consent enforcement, and JWT expiry and signature validation. CI also type-checks and builds the frontend.

## Deployment

- **API:** [`render.yaml`](render.yaml) is a Render Blueprint that builds `backend/Dockerfile` and generates `JWT_SECRET`. Set `DATABASE_URL` in the service environment for persistent storage.
- **Frontend:** [`vercel.json`](vercel.json) builds `frontend/` and rewrites `/api/*` to the Render service, so the browser talks to a single origin and no CORS setup is needed. If the Vercel project's root directory is set to `frontend`, [`frontend/vercel.json`](frontend/vercel.json) applies the same rewrite.

## Project structure

```
backend/
  app.py                 FastAPI app, middleware, router registration
  lifeos/
    config.py            environment configuration
    models.py            SQLAlchemy engine, session, models
    security.py          password hashing, JWT, access control, audit log
    anomaly.py           daily aggregation, baselines, anomaly detection
    signals.py           consentable signals and metric labels
    routers/             auth, elders, insights, care, data
  tests/                 pytest suite
  Dockerfile
frontend/
  src/api.ts             fetch wrapper and API base URL
  src/pages/             Login, ElderHome, Family, Consent
  vercel.json
.github/workflows/ci.yml
render.yaml
vercel.json
```

## Limitations

- Observations are entered manually or generated as synthetic demo data; there are no wearable or sensor integrations yet.
- Thresholds are fixed heuristics and have not been evaluated for precision or recall on real-world data.
- The Q&A assistant is keyword-routed, not a language model, and handles a fixed set of question types.
- No notifications (email, SMS, push); SOS escalation is represented in the API response and the alert list.
- No database migrations; the schema is created on start-up.
- Access tokens cannot be revoked before they expire, and there is no refresh-token flow.
- The free-tier deployment sleeps when idle and, without `DATABASE_URL`, loses data on redeploy.

## License

No license file is included, so default copyright applies (all rights reserved by the author).
