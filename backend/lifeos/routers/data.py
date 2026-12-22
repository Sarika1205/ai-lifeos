"""Audit trail, data export and data deletion (data-subject rights)."""
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..models import Alert, Audit, MedLog, Obs, User, db
from ..security import access, audit_log, current_user
from .care import meds, tasks
from .elders import get_obs
from .insights import alerts

router = APIRouter(prefix="/api")


@router.get("/elders/{eid}/audit")
def audit(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    return [{"ts": a.ts.isoformat(), "actor": a.actor, "action": a.action}
            for a in s.query(Audit).filter_by(elder_id=eid).order_by(Audit.id.desc()).limit(200)]


@router.get("/elders/{eid}/export")
def export(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    audit_log(s, eid, u, "exported data")
    return {"elder": {"name": e.name, "consent": json.loads(e.consent)}, "observations": get_obs(eid, 3650, u, s),
            "alerts": alerts(eid, u, s), "medications": meds(eid, u, s), "tasks": tasks(eid, u, s), "audit": audit(eid, u, s)}


@router.delete("/elders/{eid}/data")
def delete_data(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    _, r = access(s, u, eid)
    if r not in ("self", "owner"):
        raise HTTPException(403, "Only the elder or owner can delete data")
    for M in (Obs, Alert, MedLog):
        s.query(M).filter_by(elder_id=eid).delete()
    s.commit()
    audit_log(s, eid, u, "deleted observations, alerts and medication log")
    return {"ok": True}
