"""Baselines, anomaly analysis, alerts, weekly reports and the grounded question-answering assistant."""
import datetime as dt
import json
import statistics

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..anomaly import MIN_STD, baseline_of, daily, detect, fmt
from ..models import Alert, User, db, now
from ..security import access, audit_log, current_user
from ..signals import LABEL, METRIC_SIGNAL
from .care import med_counts

router = APIRouter(prefix="/api")


class Ask(BaseModel):
    question: str


def alert_out(a):
    d = json.loads(a.data)
    d.update({"id": a.id, "created_at": a.created_at.isoformat(), "status": a.status, "acknowledged_by": a.acknowledged_by})
    return d


@router.get("/elders/{eid}/baseline")
def baseline(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    dm, _ = daily(s, e)
    return {"metrics": baseline_of(dm), "days_of_data": len(dm)}


@router.post("/elders/{eid}/analyze")
def analyze(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    dm, syn = daily(s, e)
    out = []
    existing = s.query(Alert).filter_by(elder_id=eid).all()
    for f in detect(dm, syn):
        dup = [a for a in existing if json.loads(a.data)["metric"] == f["metric"] and json.loads(a.data).get("dates") == f["dates"]]
        if dup:  # noise reduction: never re-alert on the same evidence
            out.append(alert_out(dup[0]))
            continue
        a = Alert(elder_id=eid, data=json.dumps(f))
        s.add(a)
        s.commit()
        out.append(alert_out(a))
    audit_log(s, eid, u, "ran behavioural analysis")
    return out


@router.get("/elders/{eid}/alerts")
def alerts(eid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    access(s, u, eid)
    return [alert_out(a) for a in s.query(Alert).filter_by(elder_id=eid).order_by(Alert.id.desc())]


@router.post("/alerts/{aid}/ack")
def ack(aid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    a = s.get(Alert, aid)
    if not a:
        raise HTTPException(404, "Not found")
    access(s, u, a.elder_id)
    a.status = "acknowledged"
    a.acknowledged_by = u.name
    s.commit()
    audit_log(s, a.elder_id, u, f"acknowledged alert #{aid}")
    return alert_out(a)


@router.get("/elders/{eid}/report")
def report(eid: int, days: int = 7, u: User = Depends(current_user), s: Session = Depends(db)):
    e, _ = access(s, u, eid)
    dm, syn = daily(s, e)
    base = baseline_of(dm, exclude_last=days)
    period = list(dm)[-days:]
    metrics = {}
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


@router.post("/elders/{eid}/ask")
def ask(eid: int, b: Ask, u: User = Depends(current_user), s: Session = Depends(db)):
    """Grounded assistant: routes the question by keyword to a fixed query over stored observations
    and cites the dates/values used. It never invents observations and does not call an LLM."""
    e, _ = access(s, u, eid)
    dm, syn = daily(s, e)
    q = b.question.lower()
    keys = list(dm)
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
        a, bb = keys[-37:-7], keys[-7:]
        lines = []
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
