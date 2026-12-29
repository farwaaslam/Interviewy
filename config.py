"""Reads all settings from environment variables, so no key or password is in the code.
On your laptop they come from the .env file. On Railway they come from the Variables tab."""
import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

DB_CONFIG = {
    'host': os.getenv("DB_HOST", "localhost"),
    'port': int(os.getenv("DB_PORT", "3306")),
    'user': os.getenv("DB_USER", "root"),
    'password': os.getenv("DB_PASSWORD", "")
}
DB_NAME = "interviewy_db"
TIME_ZONE = os.getenv("TIME_ZONE", "+05:00")   # Pakistan time

# Email is optional. The email button is hidden when these two are empty.
GMAIL_SMTP = "smtp.gmail.com"
GMAIL_PORT = 587
GMAIL_SENDER = os.getenv("GMAIL_SENDER", "").strip()
GMAIL_PASSWORD = os.getenv("GMAIL_PASSWORD", "").strip()
EMAIL_ENABLED = bool(GMAIL_SENDER and GMAIL_PASSWORD)

SECRET_KEY = os.getenv("SECRET_KEY", "")
IS_LIVE = bool(os.getenv("RAILWAY_ENVIRONMENT_NAME"))   # Railway sets this by itself

# Creates the admin account on the live website, where create_admin.py cannot be run
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
