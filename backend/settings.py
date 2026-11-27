import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./shiva_shakthi.db")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:5173").rstrip("/")
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "")
SMTP_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_API_URL = os.getenv("AI_API_URL", "https://api.openai.com/v1/chat/completions")
AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "").strip()
OWNER_PASSWORD = os.getenv("OWNER_PASSWORD", "")
EMPLOYEE_USERNAME = os.getenv("EMPLOYEE_USERNAME", "").strip()
EMPLOYEE_PASSWORD = os.getenv("EMPLOYEE_PASSWORD", "")
SESSION_SECRET = os.getenv("SESSION_SECRET", "")

