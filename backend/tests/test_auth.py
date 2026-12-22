import datetime as dt

import jwt
from fastapi.testclient import TestClient

from app import app
from lifeos.config import JWT_ALGORITHM, JWT_SECRET

c = TestClient(app)


def _register(email):
    r = c.post("/api/auth/register", json={"email": email, "password": "pw123456", "name": "T", "role": "family"})
    assert r.status_code == 200
    return r.json()


def test_token_carries_expiry():
    body = _register("exp@x.io")
    claims = jwt.decode(body["token"], JWT_SECRET, algorithms=[JWT_ALGORITHM])
    assert claims["exp"] > claims["iat"]
    assert body["expires_at"]
    assert c.get("/api/me", headers={"Authorization": f"Bearer {body['token']}"}).status_code == 200


def test_expired_token_rejected():
    uid = _register("old@x.io")["user"]["id"]
    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)
    old = jwt.encode({"sub": str(uid), "iat": past - dt.timedelta(hours=1), "exp": past}, JWT_SECRET, algorithm=JWT_ALGORITHM)
    r = c.get("/api/me", headers={"Authorization": f"Bearer {old}"})
    assert r.status_code == 401 and "expired" in r.json()["detail"]


def test_token_without_expiry_or_bad_signature_rejected():
    uid = _register("noexp@x.io")["user"]["id"]
    no_exp = jwt.encode({"sub": str(uid)}, JWT_SECRET, algorithm=JWT_ALGORITHM)
    forged = jwt.encode({"sub": str(uid), "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)},
                        "wrong-secret-of-sufficient-length", algorithm=JWT_ALGORITHM)
    for t in (no_exp, forged, "garbage"):
        assert c.get("/api/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401
    assert c.get("/api/me").status_code == 401
