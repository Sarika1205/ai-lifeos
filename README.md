# AI LifeOS — privacy-first behavioural intelligence for elderly people living independently

**Not a medical device.** It detects changes from a person's *own* routine and asks humans to verify; it never diagnoses.

## Architecture
- `frontend/` React + TypeScript + Vite + Tailwind (Vercel). Separate elder, family and caregiver experiences.
- `backend/` FastAPI + SQLAlchemy (Render, PostgreSQL; SQLite locally). JWT auth, role-based access, audit log.
  - Behavioural digital twin: per-day aggregation of consented signals → personal baseline (mean/std/n per metric).
  - Anomaly engine: robust z-score vs personal baseline (min-std floors, direction-aware, 2-day sustain check), plus Isolation Forest score once ≥21 days exist. Each alert carries what changed, normal pattern, current observation, confidence, severity, possible explanations and a suggested human check-in. Duplicate alerts on the same evidence are suppressed.
  - Grounded assistant: answers only from stored observations and cites dates/values; flags synthetic data.
- Synthetic data is generated only by an explicit endpoint, stored with `source=synthetic`, and labelled in every alert, report and answer.

## Data model
users, elders (consent JSON), members (owner/family/caregiver), observations (ts, type, value, source), alerts, medications, med_log (reminded / self_confirmed — never "taken"), tasks (open/claimed/done, claim conflicts → 409), audit.

## Threat model (summary)
| Threat | Mitigation |
|---|---|
| Family member over-monitoring | Elder controls per-signal consent and can pause all sharing; non-consented signals are rejected on write and hidden on read |
| Unauthorised access to another elder | Every endpoint checks membership; 403 otherwise |
| Credential theft | PBKDF2 password hashes, signed JWTs, HTTPS on Vercel/Render |
| Fabricated care claims | Family cannot confirm medication; only elder self-confirmation, labelled as such |
| Silent data access | Audit log of profile, consent, analysis, export and deletion actions |
| Data retention | Export and delete endpoints |

## Run
```
cd backend && pip install -r requirements.txt && uvicorn app:app --reload && pytest
cd frontend && npm i && npm run dev
```

## Roadmap
Done (MVP): auth, profiles, consent, observations, baselines, anomaly detection, alerts and acknowledgement, weekly reports, medications, care tasks, SOS escalation levels, assistant, audit, export and delete.
Next: Spring Boot gateway per the original spec, LLM phrasing over grounded facts, wearable and sensor adapters, notifications, configurable thresholds UI, multilingual UI, precision/recall evaluation on consented real data, security audit.
