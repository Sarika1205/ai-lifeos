"""Elder profiles, care-circle membership, consent, observations and synthetic demo data."""
import datetime as dt
import json
import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..anomaly import allowed
from ..models import Elder, Member, Obs, User, db, now
from ..security import access, audit_log, current_user
from ..signals import METRIC_SIGNAL, SIGNALS

router = APIRouter(prefix="/api")


class ElderIn(BaseModel):
    name: str
    birth_year: int | None = None


class MemIn(BaseModel):
    email: str
    role: str = "family"


class ObsIn(BaseModel):
    type: str
    value: float
    ts: dt.datetime | None = None
    source: str = "manual"


@router.get("/elders")
def elders(u: User = Depends(current_user), s: Session = Depends(db)):
    out = [{"id": e.id, "name": e.name, "birth_year": e.birth_year, "my_role": "self"} for e in s.query(Elder).filter_by(user_id=u.id)]
    for m in s.query(Member).filter_by(user_id=u.id):
        e = s.get(Elder, m.elder_id)
        out.append({"id": e.id, "name": e.name, "birth_year": e.birth_year, "my_role": m.role})
    return out


@router.post("/elders")
def create_elder(b: ElderIn, u: User = Depends(current_user), s: Session = Depends(db)):
    e = Elder(name=b.name, birth_year=b.birth_year)
    s.add(e)
    s.commit()
    s.add(Member(elder_id=e.id, user_id=u.id, role="owner"))
    s.commit()
    audit_log(s, e.id, u, "created profile")
    return {"id": e.id, "name": e.name, "birth_year": e.birth_year, "my_role": "owner"}


@router.post("/elders/{eid}/members")
def add_member(eid: int, b: MemIn, u: User = Depends(current_user), s: Session = Depends(db)):
    _, r = access(s, u, eid)
    if r not in ("self", "owner"):
        raise HTTPException(403, "Only the elder or profile owner can invite")
    if b.role not in ("family", "caregiver"):
        raise HTTPException(400, "bad role")
    t = s.query(User).filter_by(email=b.email.lower()).first()
    if not t:
        raise HTTPException(404, "That person must register first")
    s.add(Member(elder_id=eid, user_id=t.id, role=b.role))
    s.commit()
    audit_log(s, eid, u, f"invited {t.name} as {b.role}")
    return {"ok": True}


@router.get("/elders/{eid}/members")
def members(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    out = []
    for m in s.query(Member).filter_by(elder_id=eid):
        t = s.get(User, m.user_id)
        out.append({"user_id": t.id, "name": t.name, "email": t.email, "role": m.role})
    return out


@router.get("/elders/{eid}/consent")
def get_consent(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    return json.loads(e.consent)


@router.put("/elders/{eid}/consent")
def put_consent(eid: int, b: dict, u: User = Depends(current_user), s: Session = Depends(db)):
    e, r = access(s, u, eid)
    # The elder controls consent. An owner may manage it only for a profile with no elder account yet.
    if r != "self" and not (r == "owner" and e.user_id is None):
        raise HTTPException(403, "Only the elder can change their consent")
    e.consent = json.dumps({"signals": {k: bool(b.get("signals", {}).get(k, False)) for k in SIGNALS},
                            "share_with_family": bool(b.get("share_with_family", True))})
    s.commit()
    audit_log(s, eid, u, "updated consent")
    return json.loads(e.consent)


@router.post("/elders/{eid}/observations")
def add_obs(eid: int, b: ObsIn, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    if b.type not in METRIC_SIGNAL:
        raise HTTPException(400, "unknown type")
    if b.type not in allowed(e):
        raise HTTPException(403, "The elder has not consented to this signal")
    if b.source not in ("manual", "device"):
        raise HTTPException(400, "source must be manual or device")
    ts = b.ts.replace(tzinfo=None) if b.ts else now()
    o = Obs(elder_id=eid, ts=ts, type=b.type, value=b.value, source=b.source)
    s.add(o)
    s.commit()
    return {"id": o.id}


@router.get("/elders/{eid}/observations")
def get_obs(eid: int, days: int = 14, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    ok = allowed(e)
    q = s.query(Obs).filter(Obs.elder_id == eid, Obs.ts >= now() - dt.timedelta(days=days)).order_by(Obs.ts)
    return [{"id": o.id, "ts": o.ts.isoformat(), "type": o.type, "value": o.value, "source": o.source} for o in q if o.type in ok]


@router.post("/elders/{eid}/synthetic")
def synthetic(eid: int, days: int = 30, u: User = Depends(current_user), s: Session = Depends(db)):
    """Clearly-labelled SYNTHETIC demo data: a stable routine, with the last 2 days deviating."""
    access(s, u, eid)
    rnd = random.Random(eid)
    n = 0
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    for d in range(days, 0, -1):
        day = today - dt.timedelta(days=d - 1)
        off = d <= 2
        vals = {"wake_hour": rnd.gauss(9.6 if off else 7.0, 0.3), "sleep_hour": rnd.gauss(22.0, 0.4),
                "steps": max(0, rnd.gauss(1400 if off else 5200, 500)), "meals": 2 if off else 3,
                "med_confirm": 1 if off else 2, "calls": 0 if off else rnd.choice([1, 1, 2]), "mood": rnd.choice([3, 4] if off else [4, 4, 5])}
        for k, v in vals.items():
            s.add(Obs(elder_id=eid, ts=day + dt.timedelta(hours=12), type=k, value=round(v, 2), source="synthetic"))
            n += 1
    s.commit()
    audit_log(s, eid, u, f"generated {days} days of SYNTHETIC demo data")
    return {"created": n}
