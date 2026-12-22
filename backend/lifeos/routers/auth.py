"""Registration, login, current user and health check."""
import hmac

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..models import Elder, User, db
from ..security import current_user, hash_password, issue_token

router = APIRouter(prefix="/api")


class Reg(BaseModel):
    email: str
    password: str
    name: str = ""
    role: str = "family"


@router.post("/auth/register")
def register(r: Reg, s: Session = Depends(db)):
    if r.role not in ("elder", "family", "caregiver"):
        raise HTTPException(400, "bad role")
    if len(r.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if s.query(User).filter_by(email=r.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    u = User(email=r.email.lower(), name=r.name or r.email, role=r.role, pw=hash_password(r.password))
    s.add(u)
    s.commit()
    if r.role == "elder":
        s.add(Elder(name=u.name, user_id=u.id))
        s.commit()
    return issue_token(u)


@router.post("/auth/login")
def login(r: Reg, s: Session = Depends(db)):
    u = s.query(User).filter_by(email=r.email.lower()).first()
    if not u or not hmac.compare_digest(hash_password(r.password, u.pw.split("$")[0]), u.pw):
        raise HTTPException(401, "Invalid credentials")
    return issue_token(u)


@router.get("/me")
def get_me(u: User = Depends(current_user)):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role}


@router.get("/health")
def health():
    return {"ok": True}
