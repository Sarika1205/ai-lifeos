import os
import sys

# Isolated SQLite database for the test session; must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ.setdefault("JWT_SECRET", "test-secret")
if os.path.exists("test.db"):
    os.remove("test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
