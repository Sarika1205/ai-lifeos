"""Runtime configuration, read once from environment variables."""
import os

DB_URL = (os.getenv("DATABASE_URL") or "sqlite:///./lifeos.db").replace("postgres://", "postgresql://")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = "HS256"
# Access tokens expire; users sign in again afterwards. Default: 12 hours.
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
# Comma-separated list of allowed browser origins. "*" is acceptable because auth uses
# bearer tokens (no cookies); restrict it in production.
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
