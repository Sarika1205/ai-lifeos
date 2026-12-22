"""Password hashing, JWT issuing/validation, and per-elder access control."""
import datetime as dt
import hashlib
import json
import os

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET
from .models import Audit, Elder, Member, User, db


def hash_password(password, salt=None):
    """PBKDF2-SHA256 with a random per-user salt, stored as ``salt$hash``."""
    salt = salt or os.urandom(8).hex()
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def issue_token(u: User) -> dict:
    issued = dt.datetime.now(dt.timezone.utc)
    expires = issued + dt.timedelta(minutes=JWT_EXPIRE_MINUTES)
    token = jwt.encode({"sub": str(u.id), "iat": issued, "exp": expires}, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return {"token": token, "expires_at": expires.isoformat(),
            "user": {"id": u.id, "email": u.email, "name": u.name, "role": u.role}}


def current_user(authorization: str = Header(None), s: Session = Depends(db)) -> User:
    """Resolve the bearer token to a user. Expired, unsigned or malformed tokens get 401."""
    try:
        claims = jwt.decode((authorization or "").replace("Bearer ", ""), JWT_SECRET,
                            algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub"]})
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired, please sign in again")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Not authenticated")
    u = s.get(User, int(claims["sub"]))
    if not u:
        raise HTTPException(401, "Unknown user")
    return u


def access(s: Session, u: User, elder_id: int):
    """Return (elder, caller_role) or raise 403/404. Every elder-scoped endpoint goes through here."""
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


def audit_log(s: Session, eid: int, u: User, action: str):
    s.add(Audit(elder_id=eid, actor=u.name, action=action))
    s.commit()
