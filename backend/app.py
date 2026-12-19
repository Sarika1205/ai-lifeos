"""AI LifeOS backend: consent-aware routine intelligence, explainable anomaly detection, family coordination."""
import os, json, hashlib, hmac, random, statistics, datetime as dt
import jwt
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker, Session

DB_URL = (os.getenv("DATABASE_URL") or "sqlite:///./lifeos.db").replace("postgres://", "postgresql://")
SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()
now = lambda: dt.datetime.utcnow()
SIGNALS = ["activity", "sleep", "meals", "medication", "communication", "mood", "location"]
METRIC_SIGNAL = {"wake_hour": "sleep", "sleep_hour": "sleep", "steps": "activity", "meals": "meals",
                 "med_confirm": "medication", "calls": "communication", "mood": "mood"}
LABEL = {"wake_hour": "wake-up time", "sleep_hour": "bedtime", "steps": "daily activity (steps)", "meals": "meals reported",
         "med_confirm": "medication confirmations", "calls": "family calls", "mood": "self-reported mood"}


def default_consent():
    return json.dumps({"signals": {s: s != "location" for s in SIGNALS}, "share_with_family": True})


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True); email = Column(String, unique=True); name = Column(String); role = Column(String); pw = Column(String)
class Elder(Base):
    __tablename__ = "elders"
    id = Column(Integer, primary_key=True); name = Column(String); birth_year = Column(Integer); user_id = Column(Integer, nullable=True)
    consent = Column(Text, default=default_consent)
class Member(Base):
    __tablename__ = "members"
    id = Column(Integer, primary_key=True); elder_id = Column(Integer, index=True); user_id = Column(Integer); role = Column(String)
class Obs(Base):
    __tablename__ = "observations"
    id = Column(Integer, primary_key=True); elder_id = Column(Integer, index=True); ts = Column(DateTime); type = Column(String); value = Column(Float); source = Column(String)
class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True); elder_id = Column(Integer, index=True); created_at = Column(DateTime, default=now)
    data = Column(Text); status = Column(String, default="open"); acknowledged_by = Column(String, nullable=True)
class Med(Base):
    __tablename__ = "medications"
    id = Column(Integer, primary_key=True); elder_id = Column(Integer); name = Column(String); dose = Column(String); times = Column(Text)
class MedLog(Base):
    __tablename__ = "med_log"
    id = Column(Integer, primary_key=True); med_id = Column(Integer); elder_id = Column(Integer); status = Column(String); ts = Column(DateTime, default=now)
class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True); elder_id = Column(Integer); title = Column(String); due = Column(String, nullable=True)
    status = Column(String, default="open"); assignee = Column(String, nullable=True)
class Audit(Base):
    __tablename__ = "audit"
    id = Column(Integer, primary_key=True); elder_id = Column(Integer, index=True); ts = Column(DateTime, default=now); actor = Column(String); action = Column(String)


Base.metadata.create_all(engine)
app = FastAPI(title="AI LifeOS API")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","), allow_methods=["*"], allow_headers=["*"])


def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


def hpw(p, salt=None):
    salt = salt or os.urandom(8).hex()
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 100_000).hex()


def me(authorization: str = Header(None), s: Session = Depends(db)) -> User:
    try:
        uid = jwt.decode((authorization or "").replace("Bearer ", ""), SECRET, algorithms=["HS256"])["sub"]
    except Exception:
        raise HTTPException(401, "Not authenticated")
    u = s.get(User, int(uid))
    if not u:
        raise HTTPException(401, "Unknown user")
    return u


def access(s, u, elder_id):
    e = s.get(Elder, elder_id)
    if not e:
        raise HTTPException(404, "Not found")
    if e.user_id == u.id:
        return e, "self"
    m = s.query(Member).filter_by(elder_id=elder_id, user_id=u.id).first()
    if not m:
        raise HTTPException(403, "No access to this person")
    if not json.loads(e.consent).get("share_with_family", True) and m.role != "owner":
        raise HTTPException(403, "The elder has paused sharing")
    return e, m.role


def log(s, eid, u, action):
    s.add(Audit(elder_id=eid, actor=u.name, action=action)); s.commit()


def tok(u):
    return {"token": jwt.encode({"sub": str(u.id)}, SECRET, algorithm="HS256"),
            "user": {"id": u.id, "email": u.email, "name": u.name, "role": u.role}}


class Reg(BaseModel):
    email: str; password: str; name: str = ""; role: str = "family"


@app.post("/api/auth/register")
def register(r: Reg, s: Session = Depends(db)):
    if r.role not in ("elder", "family", "caregiver"):
        raise HTTPException(400, "bad role")
    if len(r.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if s.query(User).filter_by(email=r.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    u = User(email=r.email.lower(), name=r.name or r.email, role=r.role, pw=hpw(r.password)); s.add(u); s.commit()
    if r.role == "elder":
        s.add(Elder(name=u.name, user_id=u.id)); s.commit()
    return tok(u)


@app.post("/api/auth/login")
def login(r: Reg, s: Session = Depends(db)):
    u = s.query(User).filter_by(email=r.email.lower()).first()
    if not u or not hmac.compare_digest(hpw(r.password, u.pw.split("$")[0]), u.pw):
        raise HTTPException(401, "Invalid credentials")
    return tok(u)


@app.get("/api/me")
def get_me(u: User = Depends(me)):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role}


@app.get("/api/health")
def health():
    return {"ok": True}


class ElderIn(BaseModel):
    name: str; birth_year: int | None = None


@app.get("/api/elders")
def elders(u: User = Depends(me), s: Session = Depends(db)):
    out = [{"id": e.id, "name": e.name, "birth_year": e.birth_year, "my_role": "self"} for e in s.query(Elder).filter_by(user_id=u.id)]
    for m in s.query(Member).filter_by(user_id=u.id):
        e = s.get(Elder, m.elder_id)
        out.append({"id": e.id, "name": e.name, "birth_year": e.birth_year, "my_role": m.role})
    return out


@app.post("/api/elders")
def create_elder(b: ElderIn, u: User = Depends(me), s: Session = Depends(db)):
    e = Elder(name=b.name, birth_year=b.birth_year); s.add(e); s.commit()
    s.add(Member(elder_id=e.id, user_id=u.id, role="owner")); s.commit(); log(s, e.id, u, "created profile")
    return {"id": e.id, "name": e.name, "birth_year": e.birth_year, "my_role": "owner"}


class MemIn(BaseModel):
    email: str; role: str = "family"


@app.post("/api/elders/{eid}/members")
def add_member(eid: int, b: MemIn, u: User = Depends(me), s: Session = Depends(db)):
    _, r = access(s, u, eid)
    if r not in ("self", "owner"):
        raise HTTPException(403, "Only the elder or profile owner can invite")
    if b.role not in ("family", "caregiver"):
        raise HTTPException(400, "bad role")
    t = s.query(User).filter_by(email=b.email.lower()).first()
    if not t:
        raise HTTPException(404, "That person must register first")
    s.add(Member(elder_id=eid, user_id=t.id, role=b.role)); s.commit(); log(s, eid, u, f"invited {t.name} as {b.role}")
    return {"ok": True}


@app.get("/api/elders/{eid}/members")
def members(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid)
    out = []
    for m in s.query(Member).filter_by(elder_id=eid):
        t = s.get(User, m.user_id); out.append({"user_id": t.id, "name": t.name, "email": t.email, "role": m.role})
    return out


@app.get("/api/elders/{eid}/consent")
def get_consent(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); return json.loads(e.consent)


@app.put("/api/elders/{eid}/consent")
def put_consent(eid: int, b: dict, u: User = Depends(me), s: Session = Depends(db)):
    e, r = access(s, u, eid)
    # The elder controls consent. An owner may manage it only for a profile with no elder account yet.
    if r != "self" and not (r == "owner" and e.user_id is None):
        raise HTTPException(403, "Only the elder can change their consent")
    e.consent = json.dumps({"signals": {k: bool(b.get("signals", {}).get(k, False)) for k in SIGNALS},
                            "share_with_family": bool(b.get("share_with_family", True))})
    s.commit(); log(s, eid, u, "updated consent"); return json.loads(e.consent)


def allowed(e):
    return {m for m, sig in METRIC_SIGNAL.items() if json.loads(e.consent)["signals"].get(sig)}


class ObsIn(BaseModel):
    type: str; value: float; ts: dt.datetime | None = None; source: str = "manual"


@app.post("/api/elders/{eid}/observations")
def add_obs(eid: int, b: ObsIn, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    if b.type not in METRIC_SIGNAL:
        raise HTTPException(400, "unknown type")
    if b.type not in allowed(e):
        raise HTTPException(403, "The elder has not consented to this signal")
    if b.source not in ("manual", "device"):
        raise HTTPException(400, "source must be manual or device")
    ts = (b.ts.replace(tzinfo=None) if b.ts else now())
    o = Obs(elder_id=eid, ts=ts, type=b.type, value=b.value, source=b.source); s.add(o); s.commit()
    return {"id": o.id}


@app.get("/api/elders/{eid}/observations")
def get_obs(eid: int, days: int = 14, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); ok = allowed(e)
    q = s.query(Obs).filter(Obs.elder_id == eid, Obs.ts >= now() - dt.timedelta(days=days)).order_by(Obs.ts)
    return [{"id": o.id, "ts": o.ts.isoformat(), "type": o.type, "value": o.value, "source": o.source} for o in q if o.type in ok]


@app.post("/api/elders/{eid}/synthetic")
def synthetic(eid: int, days: int = 30, u: User = Depends(me), s: Session = Depends(db)):
    """Clearly-labelled SYNTHETIC demo data: a stable routine, with the last 2 days deviating."""
    access(s, u, eid); rnd = random.Random(eid); n = 0
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    for d in range(days, 0, -1):
        day = today - dt.timedelta(days=d - 1); off = d <= 2
        vals = {"wake_hour": rnd.gauss(9.6 if off else 7.0, 0.3), "sleep_hour": rnd.gauss(22.0, 0.4),
                "steps": max(0, rnd.gauss(1400 if off else 5200, 500)), "meals": 2 if off else 3,
                "med_confirm": 1 if off else 2, "calls": 0 if off else rnd.choice([1, 1, 2]), "mood": rnd.choice([3, 4] if off else [4, 4, 5])}
        for k, v in vals.items():
            s.add(Obs(elder_id=eid, ts=day + dt.timedelta(hours=12), type=k, value=round(v, 2), source="synthetic")); n += 1
    s.commit(); log(s, eid, u, f"generated {days} days of SYNTHETIC demo data"); return {"created": n}


# ---------------- Behavioural digital twin & anomaly detection ----------------
def daily(s, e, days=90):
    rows = s.query(Obs).filter(Obs.elder_id == e.id, Obs.ts >= now() - dt.timedelta(days=days)).all(); ok = allowed(e)
    agg, syn = {}, {}
    for o in rows:
        if o.type not in ok:
            continue
        d = o.ts.date().isoformat(); agg.setdefault(d, {})
        if o.type in ("wake_hour", "sleep_hour", "mood"):
            agg[d][o.type] = o.value
        else:
            agg[d][o.type] = agg[d].get(o.type, 0) + o.value
        syn[d] = syn.get(d, False) or o.source == "synthetic"
    return dict(sorted(agg.items())), syn


def baseline_of(days_map, exclude_last=2):
    keys = list(days_map)[:-exclude_last] if len(days_map) > exclude_last + 3 else list(days_map)
    out = {}
    for m in METRIC_SIGNAL:
        v = [days_map[k][m] for k in keys if m in days_map[k]]
        if len(v) >= 3:
            out[m] = {"mean": round(statistics.mean(v), 2), "std": round(max(statistics.pstdev(v), 0.01), 2), "n": len(v)}
    return out


@app.get("/api/elders/{eid}/baseline")
def baseline(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); dm, _ = daily(s, e); return {"metrics": baseline_of(dm), "days_of_data": len(dm)}


EXPL = {"steps": ["A planned rest day or bad weather", "An outing or visitors not captured", "Device not worn", "Feeling unwell"],
        "wake_hour": ["A late night before", "A change in schedule", "Feeling tired or unwell"],
        "sleep_hour": ["A social event", "Watching something late", "Difficulty sleeping"],
        "calls": ["Family busy", "Phone issue", "Spending time with people in person"],
        "med_confirm": ["Took it but forgot to confirm", "Ran out of medication", "Missed the reminder"],
        "meals": ["Ate but did not report", "Ate out", "Low appetite"], "mood": ["A difficult day", "Loneliness", "Physical discomfort"]}
MIN_STD = {"wake_hour": 0.5, "sleep_hour": 0.5, "steps": 600, "meals": 0.5, "med_confirm": 0.5, "calls": 0.5, "mood": 0.5}
LOW_ONLY = {"calls", "meals", "med_confirm", "steps", "mood"}  # increases in these are not a concern


def fmt(m, x):
    if "hour" in m:
        return f"{int(x)}:{int(round((x % 1) * 60)) % 60:02d}"
    return f"{x:.0f}" if abs(x) >= 10 else f"{x:.1f}"


def detect(dm, syn, z_thr=2.5):
    if len(dm) < 7:
        return []
    base = baseline_of(dm); recent = list(dm)[-2:]; found = []
    iso = None
    try:
        import numpy as np
        from sklearn.ensemble import IsolationForest
        ms = list(base); keys = list(dm)
        if len(keys) >= 21 and ms:
            X = np.array([[dm[k].get(m, base[m]["mean"]) for m in ms] for k in keys])
            f = IsolationForest(random_state=0, contamination="auto").fit(X[:-2])
            iso = round(float(-f.score_samples(X[-1:])[0]), 3)
    except Exception:
        pass
    for m, b in base.items():
        cur = [dm[k][m] for k in recent if m in dm[k]]
        if not cur:
            continue
        c = statistics.mean(cur); sd = max(b["std"], MIN_STD[m]); z = (c - b["mean"]) / sd
        if abs(z) < z_thr or (m in LOW_ONLY and z > 0):
            continue
        sustained = all(abs((dm[k].get(m, b["mean"]) - b["mean"]) / sd) >= z_thr for k in recent)
        conf = min(0.95, 0.4 + 0.08 * min(abs(z), 5) + (0.15 if sustained else 0) + (0.05 if b["n"] >= 21 else 0))
        sev = "high" if abs(z) >= 5 and sustained else "medium" if abs(z) >= 3.5 else "low"
        found.append({"metric": m,
                      "what_changed": f"{LABEL[m].capitalize()} is {'lower' if z < 0 else 'later' if 'hour' in m else 'higher'} than usual" + (" for 2 days in a row" if sustained else ""),
                      "normal_pattern": f"Usually {fmt(m, b['mean'])} (±{fmt(m, b['std'])}) over {b['n']} days",
                      "current_observation": f"{fmt(m, c)} on {', '.join(recent)}",
                      "confidence": round(conf, 2), "severity": sev, "z_score": round(z, 2), "isolation_forest_score": iso,
                      "possible_explanations": EXPL[m],
                      "suggested_action": "Please check in today; if you cannot reach them, contact the nearby caregiver." if sev == "high" else "Consider a friendly check-in call to ask how things are going.",
                      "synthetic": any(syn.get(k) for k in recent), "dates": recent})
    return found


def alert_out(a):
    d = json.loads(a.data)
    d.update({"id": a.id, "created_at": a.created_at.isoformat(), "status": a.status, "acknowledged_by": a.acknowledged_by})
    return d


@app.post("/api/elders/{eid}/analyze")
def analyze(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); dm, syn = daily(s, e); out = []
    existing = s.query(Alert).filter_by(elder_id=eid).all()
    for f in detect(dm, syn):
        dup = [a for a in existing if json.loads(a.data)["metric"] == f["metric"] and json.loads(a.data).get("dates") == f["dates"]]
        if dup:  # noise reduction: never re-alert on the same evidence
            out.append(alert_out(dup[0])); continue
        a = Alert(elder_id=eid, data=json.dumps(f)); s.add(a); s.commit(); out.append(alert_out(a))
    log(s, eid, u, "ran behavioural analysis"); return out


@app.get("/api/elders/{eid}/alerts")
def alerts(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid); return [alert_out(a) for a in s.query(Alert).filter_by(elder_id=eid).order_by(Alert.id.desc())]


@app.post("/api/alerts/{aid}/ack")
def ack(aid: int, u: User = Depends(me), s: Session = Depends(db)):
    a = s.get(Alert, aid)
    if not a:
        raise HTTPException(404, "Not found")
    access(s, u, a.elder_id); a.status = "acknowledged"; a.acknowledged_by = u.name; s.commit()
    log(s, a.elder_id, u, f"acknowledged alert #{aid}"); return alert_out(a)


def med_counts(s, eid, days):
    meds = s.query(Med).filter_by(elder_id=eid).all()
    expected = sum(len(json.loads(m.times)) for m in meds) * days
    confirmed = s.query(MedLog).filter(MedLog.elder_id == eid, MedLog.status == "self_confirmed", MedLog.ts >= now() - dt.timedelta(days=days)).count()
    return meds, expected, confirmed


@app.get("/api/elders/{eid}/report")
def report(eid: int, days: int = 7, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); dm, syn = daily(s, e); base = baseline_of(dm, exclude_last=days)
    period = list(dm)[-days:]; metrics = {}
    for m in METRIC_SIGNAL:
        v = [dm[k][m] for k in period if m in dm[k]]
        if v:
            metrics[m] = {"this_period": round(statistics.mean(v), 2), "baseline": base.get(m, {}).get("mean")}
    devs = [abs((metrics[m]["this_period"] - base[m]["mean"]) / max(base[m]["std"], MIN_STD[m])) for m in metrics if m in base]
    stab = round(max(0, 100 - 12 * statistics.mean(devs))) if devs else None
    al = [alert_out(a) for a in s.query(Alert).filter(Alert.elder_id == eid, Alert.created_at >= now() - dt.timedelta(days=days))]
    _, expected, confirmed = med_counts(s, eid, days)
    if not period:
        summary = "No observations have been recorded yet, so there is nothing to summarise."
    else:
        changed = [LABEL[f["metric"]] for f in detect(dm, syn)]
        summary = f"{e.name}'s routine over {len(period)} recorded days was " + (
            "broadly stable." if not changed else f"mostly as usual, but the most recent days show changes in {', '.join(changed)}. Consider checking in.")
    return {"summary": summary, "stability_score": stab, "period_start": period[0] if period else None, "period_end": period[-1] if period else None,
            "metrics": metrics, "alerts": al, "unconfirmed_meds": max(0, expected - confirmed),
            "synthetic_share": round(sum(1 for k in period if syn.get(k)) / len(period), 2) if period else 0}


class Ask(BaseModel):
    question: str


@app.post("/api/elders/{eid}/ask")
def ask(eid: int, b: Ask, u: User = Depends(me), s: Session = Depends(db)):
    """Grounded assistant: answers only from stored observations and cites dates. Never invents observations."""
    e, _ = access(s, u, eid); dm, syn = daily(s, e); q = b.question.lower(); keys = list(dm)
    if not keys:
        return {"answer": "There is no recorded data yet, so I can't answer that.", "evidence": []}

    def ev(ks, ms):
        return [{"date": k, "metric": m, "value": dm[k][m]} for k in ks for m in ms if m in dm[k]]
    tag = " (Note: this includes SYNTHETIC demo data.)" if any(syn.get(k) for k in keys) else ""
    found = detect(dm, syn)
    if any(w in q for w in ("remind", "medic", "confirm")):
        meds, expected, c = med_counts(s, eid, 7)
        if meds:
            return {"answer": f"In the past 7 days, {c} of {expected} scheduled doses were self-confirmed ({max(0, expected - c)} not confirmed). A self-confirmation is not verified intake." + tag,
                    "evidence": ev(keys[-7:], ["med_confirm"])}
        return {"answer": "No medication schedule is configured. Daily confirmation counts recorded are shown below." + tag, "evidence": ev(keys[-7:], ["med_confirm"])}
    if "month" in q or "changed" in q:
        a, bb = keys[-37:-7], keys[-7:]; lines = []
        for m in METRIC_SIGNAL:
            va, vb = [dm[k][m] for k in a if m in dm[k]], [dm[k][m] for k in bb if m in dm[k]]
            if va and vb:
                lines.append(f"{LABEL[m]}: {fmt(m, statistics.mean(va))} → {fmt(m, statistics.mean(vb))}")
        return {"answer": ("Earlier period vs last 7 days — " + "; ".join(lines) + "." if lines else "Not enough history to compare.") + tag,
                "evidence": ev(bb, ["steps", "wake_hour", "calls"])}
    if "check in" in q or "when" in q:
        calls = [k for k in keys if dm[k].get("calls", 0) > 0][-5:]
        wake = baseline_of(dm).get("wake_hour", {}).get("mean")
        msg = (f"Now would be a good time: {found[0]['what_changed'].lower()}. ") if found else "Nothing unusual right now. "
        if wake:
            msg += f"They usually wake around {fmt('wake_hour', wake)}, so a mid-morning call fits their routine."
        return {"answer": msg + tag, "evidence": ev(calls, ["calls"])}
    if "unusual" in q:
        if not found:
            return {"answer": "No significant deviations from their personal baseline were found." + tag, "evidence": []}
        return {"answer": " ".join(f"{f['what_changed']} ({f['current_observation']}; {f['normal_pattern'].lower()})." for f in found) + tag,
                "evidence": ev(found[0]["dates"], [f["metric"] for f in found])}
    wk = keys[-7:]
    st = [dm[k]["steps"] for k in wk if "steps" in dm[k]]
    head = f"From {wk[0]} to {wk[-1]}: " + (f"average {statistics.mean(st):.0f} steps/day; " if st else "")
    body = (f"{len(found)} notable change(s): " + "; ".join(f["what_changed"].lower() for f in found) + ".") if found else "no notable changes from the usual routine."
    return {"answer": head + body + tag, "evidence": ev(wk, ["steps", "wake_hour"])}


class MedIn(BaseModel):
    name: str; dose: str = ""; times: list[str] = []


@app.get("/api/elders/{eid}/medications")
def meds(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid); return [{"id": m.id, "name": m.name, "dose": m.dose, "times": json.loads(m.times)} for m in s.query(Med).filter_by(elder_id=eid)]


@app.post("/api/elders/{eid}/medications")
def add_med(eid: int, b: MedIn, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid); m = Med(elder_id=eid, name=b.name, dose=b.dose, times=json.dumps(b.times)); s.add(m); s.commit()
    s.add(MedLog(med_id=m.id, elder_id=eid, status="reminded")); s.commit(); log(s, eid, u, f"added medication {b.name}")
    return {"id": m.id, "name": m.name, "dose": m.dose, "times": b.times}


@app.post("/api/medications/{mid}/confirm")
def confirm(mid: int, u: User = Depends(me), s: Session = Depends(db)):
    m = s.get(Med, mid)
    if not m:
        raise HTTPException(404, "Not found")
    e, r = access(s, u, m.elder_id)
    if r != "self":
        raise HTTPException(403, "Only the elder can self-confirm their medication")
    l = MedLog(med_id=mid, elder_id=m.elder_id, status="self_confirmed"); s.add(l)
    if "med_confirm" in allowed(e):
        s.add(Obs(elder_id=m.elder_id, ts=now(), type="med_confirm", value=1, source="manual"))
    s.commit(); return {"medication": m.name, "status": "self_confirmed", "ts": l.ts.isoformat()}


@app.get("/api/elders/{eid}/med-log")
def med_log(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid); names = {m.id: m.name for m in s.query(Med).filter_by(elder_id=eid)}
    return [{"medication": names.get(l.med_id, "?"), "status": l.status, "ts": l.ts.isoformat()}
            for l in s.query(MedLog).filter_by(elder_id=eid).order_by(MedLog.id.desc()).limit(100)]


class TaskIn(BaseModel):
    title: str; due: str | None = None


def task_out(t):
    return {"id": t.id, "title": t.title, "due": t.due, "status": t.status, "assignee": t.assignee}


@app.get("/api/elders/{eid}/tasks")
def tasks(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid); return [task_out(t) for t in s.query(Task).filter_by(elder_id=eid)]


@app.post("/api/elders/{eid}/tasks")
def add_task(eid: int, b: TaskIn, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid); t = Task(elder_id=eid, title=b.title, due=b.due); s.add(t); s.commit()
    log(s, eid, u, f"created task '{b.title}'"); return task_out(t)


def _task(s, u, tid, st):
    t = s.get(Task, tid)
    if not t:
        raise HTTPException(404, "Not found")
    access(s, u, t.elder_id)
    if st == "claimed" and t.status != "open":  # prevents two people unknowingly doing the same task
        raise HTTPException(409, f"Already {t.status} by {t.assignee}")
    t.status = st; t.assignee = t.assignee or u.name; s.commit(); log(s, t.elder_id, u, f"{st} task '{t.title}'")
    return task_out(t)


@app.post("/api/tasks/{tid}/claim")
def claim(tid: int, u: User = Depends(me), s: Session = Depends(db)):
    return _task(s, u, tid, "claimed")


@app.post("/api/tasks/{tid}/complete")
def complete(tid: int, u: User = Depends(me), s: Session = Depends(db)):
    return _task(s, u, tid, "done")


@app.post("/api/elders/{eid}/sos")
def sos(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); mem = s.query(Member).filter_by(elder_id=eid).all()
    fam = [s.get(User, m.user_id).name for m in mem if m.role in ("owner", "family")]
    cg = [s.get(User, m.user_id).name for m in mem if m.role == "caregiver"]
    a = Alert(elder_id=eid, data=json.dumps({"metric": "sos", "what_changed": f"SOS pressed by {u.name}", "normal_pattern": "-",
              "current_observation": now().isoformat(timespec="minutes"), "confidence": 1.0, "severity": "high",
              "possible_explanations": ["Emergency", "Accidental press"], "suggested_action": "Call immediately. If no answer, call local emergency services.",
              "synthetic": False, "dates": []}))
    s.add(a); s.commit(); log(s, eid, u, "SOS triggered")
    return {"alert_id": a.id, "escalation": [
        {"level": 1, "target": e.name, "status": "notified on device"},
        {"level": 2, "target": ", ".join(fam) or "no family contact", "status": "alert created"},
        {"level": 3, "target": ", ".join(cg) or "no caregiver assigned", "status": "escalates if level 2 does not acknowledge"},
        {"level": 4, "target": "Local emergency number (e.g. 112 / 911)", "status": "instructions shown"}]}


@app.get("/api/elders/{eid}/audit")
def audit(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    access(s, u, eid)
    return [{"ts": a.ts.isoformat(), "actor": a.actor, "action": a.action} for a in s.query(Audit).filter_by(elder_id=eid).order_by(Audit.id.desc()).limit(200)]


@app.get("/api/elders/{eid}/export")
def export(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    e, _ = access(s, u, eid); log(s, eid, u, "exported data")
    return {"elder": {"name": e.name, "consent": json.loads(e.consent)}, "observations": get_obs(eid, 3650, u, s),
            "alerts": alerts(eid, u, s), "medications": meds(eid, u, s), "tasks": tasks(eid, u, s), "audit": audit(eid, u, s)}


@app.delete("/api/elders/{eid}/data")
def delete_data(eid: int, u: User = Depends(me), s: Session = Depends(db)):
    _, r = access(s, u, eid)
    if r not in ("self", "owner"):
        raise HTTPException(403, "Only the elder or owner can delete data")
    for M in (Obs, Alert, MedLog):
        s.query(M).filter_by(elder_id=eid).delete()
    s.commit(); log(s, eid, u, "deleted observations, alerts and medication log"); return {"ok": True}
