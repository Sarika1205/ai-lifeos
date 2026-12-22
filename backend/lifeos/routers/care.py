"""Medications (reminders and self-confirmation), shared care tasks and SOS escalation."""
import datetime as dt
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..anomaly import allowed
from ..models import Alert, Med, MedLog, Member, Obs, Task, User, db, now
from ..security import access, audit_log, current_user

router = APIRouter(prefix="/api")


class MedIn(BaseModel):
    name: str
    dose: str = ""
    times: list[str] = []


class TaskIn(BaseModel):
    title: str
    due: str | None = None


def med_counts(s, eid, days):
    """(medications, expected doses, self-confirmed doses) over the last ``days`` days."""
    meds = s.query(Med).filter_by(elder_id=eid).all()
    expected = sum(len(json.loads(m.times)) for m in meds) * days
    confirmed = s.query(MedLog).filter(MedLog.elder_id == eid, MedLog.status == "self_confirmed",
                                       MedLog.ts >= now() - dt.timedelta(days=days)).count()
    return meds, expected, confirmed


@router.get("/elders/{eid}/medications")
def meds(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    return [{"id": m.id, "name": m.name, "dose": m.dose, "times": json.loads(m.times)} for m in s.query(Med).filter_by(elder_id=eid)]


@router.post("/elders/{eid}/medications")
def add_med(eid: int, b: MedIn, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    m = Med(elder_id=eid, name=b.name, dose=b.dose, times=json.dumps(b.times))
    s.add(m)
    s.commit()
    s.add(MedLog(med_id=m.id, elder_id=eid, status="reminded"))
    s.commit()
    audit_log(s, eid, u, f"added medication {b.name}")
    return {"id": m.id, "name": m.name, "dose": m.dose, "times": b.times}


@router.post("/medications/{mid}/confirm")
def confirm(mid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    m = s.get(Med, mid)
    if not m:
        raise HTTPException(404, "Not found")
    e, r = access(s, u, m.elder_id)
    if r != "self":
        raise HTTPException(403, "Only the elder can self-confirm their medication")
    entry = MedLog(med_id=mid, elder_id=m.elder_id, status="self_confirmed")
    s.add(entry)
    if "med_confirm" in allowed(e):
        s.add(Obs(elder_id=m.elder_id, ts=now(), type="med_confirm", value=1, source="manual"))
    s.commit()
    return {"medication": m.name, "status": "self_confirmed", "ts": entry.ts.isoformat()}


@router.get("/elders/{eid}/med-log")
def med_log(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    names = {m.id: m.name for m in s.query(Med).filter_by(elder_id=eid)}
    return [{"medication": names.get(entry.med_id, "?"), "status": entry.status, "ts": entry.ts.isoformat()}
            for entry in s.query(MedLog).filter_by(elder_id=eid).order_by(MedLog.id.desc()).limit(100)]


def task_out(t):
    return {"id": t.id, "title": t.title, "due": t.due, "status": t.status, "assignee": t.assignee}


@router.get("/elders/{eid}/tasks")
def tasks(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    return [task_out(t) for t in s.query(Task).filter_by(elder_id=eid)]


@router.post("/elders/{eid}/tasks")
def add_task(eid: int, b: TaskIn, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    t = Task(elder_id=eid, title=b.title, due=b.due)
    s.add(t)
    s.commit()
    audit_log(s, eid, u, f"created task '{b.title}'")
    return task_out(t)


def _set_task_status(s, u, tid, status):
    t = s.get(Task, tid)
    if not t:
        raise HTTPException(404, "Not found")
    access(s, u, t.elder_id)
    if status == "claimed" and t.status != "open":  # prevents two people unknowingly doing the same task
        raise HTTPException(409, f"Already {t.status} by {t.assignee}")
    t.status = status
    t.assignee = t.assignee or u.name
    s.commit()
    audit_log(s, t.elder_id, u, f"{status} task '{t.title}'")
    return task_out(t)


@router.post("/tasks/{tid}/claim")
def claim(tid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    return _set_task_status(s, u, tid, "claimed")


@router.post("/tasks/{tid}/complete")
def complete(tid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    return _set_task_status(s, u, tid, "done")


@router.post("/elders/{eid}/sos")
def sos(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    mem = s.query(Member).filter_by(elder_id=eid).all()
    fam = [s.get(User, m.user_id).name for m in mem if m.role in ("owner", "family")]
    cg = [s.get(User, m.user_id).name for m in mem if m.role == "caregiver"]
    a = Alert(elder_id=eid, data=json.dumps({
        "metric": "sos", "what_changed": f"SOS pressed by {u.name}", "normal_pattern": "-",
        "current_observation": now().isoformat(timespec="minutes"), "confidence": 1.0, "severity": "high",
        "possible_explanations": ["Emergency", "Accidental press"],
        "suggested_action": "Call immediately. If no answer, call local emergency services.",
        "synthetic": False, "dates": []}))
    s.add(a)
    s.commit()
    audit_log(s, eid, u, "SOS triggered")
    return {"alert_id": a.id, "escalation": [
        {"level": 1, "target": e.name, "status": "notified on device"},
        {"level": 2, "target": ", ".join(fam) or "no family contact", "status": "alert created"},
        {"level": 3, "target": ", ".join(cg) or "no caregiver assigned", "status": "escalates if level 2 does not acknowledge"},
        {"level": 4, "target": "Local emergency number (e.g. 112 / 911)", "status": "instructions shown"}]}
