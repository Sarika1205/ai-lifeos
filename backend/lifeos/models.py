"""Database engine, session dependency and ORM models."""
import datetime as dt
import json

from sqlalchemy import Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DB_URL
from .signals import SIGNALS

engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def now():
    return dt.datetime.utcnow()


def default_consent():
    return json.dumps({"signals": {s: s != "location" for s in SIGNALS}, "share_with_family": True})


def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True)
    name = Column(String)
    role = Column(String)
    pw = Column(String)


class Elder(Base):
    __tablename__ = "elders"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    birth_year = Column(Integer)
    user_id = Column(Integer, nullable=True)
    consent = Column(Text, default=default_consent)


class Member(Base):
    __tablename__ = "members"
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer, index=True)
    user_id = Column(Integer)
    role = Column(String)


class Obs(Base):
    __tablename__ = "observations"
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer, index=True)
    ts = Column(DateTime)
    type = Column(String)
    value = Column(Float)
    source = Column(String)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer, index=True)
    created_at = Column(DateTime, default=now)
    data = Column(Text)
    status = Column(String, default="open")
    acknowledged_by = Column(String, nullable=True)


class Med(Base):
    __tablename__ = "medications"
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer)
    name = Column(String)
    dose = Column(String)
    times = Column(Text)


class MedLog(Base):
    __tablename__ = "med_log"
    id = Column(Integer, primary_key=True)
    med_id = Column(Integer)
    elder_id = Column(Integer)
    status = Column(String)
    ts = Column(DateTime, default=now)


class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer)
    title = Column(String)
    due = Column(String, nullable=True)
    status = Column(String, default="open")
    assignee = Column(String, nullable=True)


class Audit(Base):
    __tablename__ = "audit"
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer, index=True)
    ts = Column(DateTime, default=now)
    actor = Column(String)
    action = Column(String)
