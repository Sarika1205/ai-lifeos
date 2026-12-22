"""Behavioural baseline and anomaly detection.

Observations are aggregated per day, a personal baseline (mean / std / n) is built from
history excluding the most recent days, and the two most recent days are scored with a
direction-aware z-score against that baseline. When at least 21 days of history exist an
Isolation Forest score for the latest day is attached as a secondary, multivariate signal.
"""
import datetime as dt
import json
import statistics

from .models import Obs, now
from .signals import LABEL, METRIC_SIGNAL

EXPL = {"steps": ["A planned rest day or bad weather", "An outing or visitors not captured", "Device not worn", "Feeling unwell"],
        "wake_hour": ["A late night before", "A change in schedule", "Feeling tired or unwell"],
        "sleep_hour": ["A social event", "Watching something late", "Difficulty sleeping"],
        "calls": ["Family busy", "Phone issue", "Spending time with people in person"],
        "med_confirm": ["Took it but forgot to confirm", "Ran out of medication", "Missed the reminder"],
        "meals": ["Ate but did not report", "Ate out", "Low appetite"], "mood": ["A difficult day", "Loneliness", "Physical discomfort"]}
# Standard-deviation floors so a very regular routine does not turn tiny changes into alerts.
MIN_STD = {"wake_hour": 0.5, "sleep_hour": 0.5, "steps": 600, "meals": 0.5, "med_confirm": 0.5, "calls": 0.5, "mood": 0.5}
LOW_ONLY = {"calls", "meals", "med_confirm", "steps", "mood"}  # increases in these are not a concern


def allowed(e):
    """Metrics the elder has currently consented to share."""
    return {m for m, sig in METRIC_SIGNAL.items() if json.loads(e.consent)["signals"].get(sig)}


def daily(s, e, days=90):
    """Aggregate consented observations per day. Returns ({date: {metric: value}}, {date: is_synthetic})."""
    rows = s.query(Obs).filter(Obs.elder_id == e.id, Obs.ts >= now() - dt.timedelta(days=days)).all()
    ok = allowed(e)
    agg, syn = {}, {}
    for o in rows:
        if o.type not in ok:
            continue
        d = o.ts.date().isoformat()
        agg.setdefault(d, {})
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


def fmt(m, x):
    if "hour" in m:
        return f"{int(x)}:{int(round((x % 1) * 60)) % 60:02d}"
    return f"{x:.0f}" if abs(x) >= 10 else f"{x:.1f}"


def isolation_score(dm, base):
    """Isolation Forest anomaly score of the latest day, or None if unavailable / too little history."""
    try:
        import numpy as np
        from sklearn.ensemble import IsolationForest
    except Exception:
        return None
    ms, keys = list(base), list(dm)
    if len(keys) < 21 or not ms:
        return None
    try:
        X = np.array([[dm[k].get(m, base[m]["mean"]) for m in ms] for k in keys])
        f = IsolationForest(random_state=0, contamination="auto").fit(X[:-2])
        return round(float(-f.score_samples(X[-1:])[0]), 3)
    except Exception:
        return None


def detect(dm, syn, z_thr=2.5):
    """Return explainable findings for the two most recent days that deviate from the personal baseline."""
    if len(dm) < 7:
        return []
    base = baseline_of(dm)
    recent = list(dm)[-2:]
    found = []
    iso = isolation_score(dm, base)
    for m, b in base.items():
        cur = [dm[k][m] for k in recent if m in dm[k]]
        if not cur:
            continue
        c = statistics.mean(cur)
        sd = max(b["std"], MIN_STD[m])
        z = (c - b["mean"]) / sd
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
