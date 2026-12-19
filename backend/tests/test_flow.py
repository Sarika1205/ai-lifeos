import os, sys
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
if os.path.exists("test.db"):
    os.remove("test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient
from app import app

c = TestClient(app)
H = lambda t: {"Authorization": f"Bearer {t}"}


def reg(email, role):
    return c.post("/api/auth/register", json={"email": email, "password": "pw123456", "name": email.split("@")[0], "role": role}).json()["token"]


def test_family_flow():
    fam, stranger, cg = reg("fam@x.io", "family"), reg("str@x.io", "family"), reg("cg@x.io", "caregiver")
    eid = c.post("/api/elders", json={"name": "Dad", "birth_year": 1945}, headers=H(fam)).json()["id"]
    assert c.get(f"/api/elders/{eid}/alerts", headers=H(stranger)).status_code == 403
    assert c.post(f"/api/elders/{eid}/members", json={"email": "cg@x.io", "role": "caregiver"}, headers=H(fam)).status_code == 200
    assert c.post(f"/api/elders/{eid}/members", json={"email": "str@x.io"}, headers=H(cg)).status_code == 403
    assert c.post(f"/api/elders/{eid}/synthetic?days=30", headers=H(fam)).json()["created"] == 210
    b = c.get(f"/api/elders/{eid}/baseline", headers=H(fam)).json()
    assert abs(b["metrics"]["wake_hour"]["mean"] - 7) < 0.5
    al = c.post(f"/api/elders/{eid}/analyze", headers=H(fam)).json()
    ms = {a["metric"] for a in al}
    assert {"steps", "wake_hour"} <= ms and "sleep_hour" not in ms
    a = al[0]
    assert a["synthetic"] and a["possible_explanations"] and a["normal_pattern"] and 0 < a["confidence"] <= 0.95
    c.post(f"/api/elders/{eid}/analyze", headers=H(fam))
    assert len(c.get(f"/api/elders/{eid}/alerts", headers=H(fam)).json()) == len(al)  # no duplicate alerts
    assert c.post(f"/api/alerts/{a['id']}/ack", headers=H(cg)).json()["status"] == "acknowledged"
    r = c.get(f"/api/elders/{eid}/report", headers=H(fam)).json()
    assert r["synthetic_share"] == 1.0 and "Consider" in r["summary"]
    ans = c.post(f"/api/elders/{eid}/ask", json={"question": "Were there unusual activity patterns?"}, headers=H(fam)).json()
    assert ans["evidence"] and "SYNTHETIC" in ans["answer"]
    t = c.post(f"/api/elders/{eid}/tasks", json={"title": "Call Dad"}, headers=H(fam)).json()
    assert c.post(f"/api/tasks/{t['id']}/claim", headers=H(cg)).status_code == 200
    assert c.post(f"/api/tasks/{t['id']}/claim", headers=H(fam)).status_code == 409
    m = c.post(f"/api/elders/{eid}/medications", json={"name": "Metformin", "times": ["08:00"]}, headers=H(fam)).json()
    assert c.post(f"/api/medications/{m['id']}/confirm", headers=H(fam)).status_code == 403
    assert c.get(f"/api/elders/{eid}/audit", headers=H(fam)).json()
    assert len(c.post(f"/api/elders/{eid}/sos", headers=H(fam)).json()["escalation"]) == 4
    assert c.delete(f"/api/elders/{eid}/data", headers=H(cg)).status_code == 403
    assert c.delete(f"/api/elders/{eid}/data", headers=H(fam)).json()["ok"]


def test_elder_controls_consent():
    t = reg("elder@x.io", "elder")
    eid = c.get("/api/elders", headers=H(t)).json()[0]["id"]
    con = c.get(f"/api/elders/{eid}/consent", headers=H(t)).json()
    con["signals"]["activity"] = False
    assert c.put(f"/api/elders/{eid}/consent", json=con, headers=H(t)).status_code == 200
    assert c.post(f"/api/elders/{eid}/observations", json={"type": "steps", "value": 100}, headers=H(t)).status_code == 403
    assert c.post(f"/api/elders/{eid}/observations", json={"type": "mood", "value": 4}, headers=H(t)).status_code == 200
    assert c.post(f"/api/elders/{eid}/observations", json={"type": "mood", "value": 4, "source": "synthetic"}, headers=H(t)).status_code == 400
    assert c.post("/api/auth/login", json={"email": "elder@x.io", "password": "bad"}).status_code == 401
