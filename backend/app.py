"""AI LifeOS API entry point (``uvicorn app:app``).

Consent-aware routine monitoring, explainable anomaly detection and family coordination.
Route handlers live in ``lifeos/routers``; the anomaly engine in ``lifeos/anomaly.py``.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from lifeos.config import CORS_ORIGINS
from lifeos.models import Base, engine
from lifeos.routers import auth, care, data, elders, insights

Base.metadata.create_all(engine)

app = FastAPI(title="AI LifeOS API", version="1.0.0",
              description="Privacy-first behavioural monitoring for older adults living independently. Not a medical device.")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

for module in (auth, elders, insights, care, data):
    app.include_router(module.router)
