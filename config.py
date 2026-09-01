import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.environ["MONGO_URI"]
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "Bengkel")
JWT_SECRET_KEY = os.environ["JWT_SECRET_KEY"]

# SMTP
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER)
SMTP_FROM_NAME = os.environ.get("SMTP_FROM_NAME", "Pratama Motor")

# Reset password
RESET_PASSWORD_URL = os.environ.get("RESET_PASSWORD_URL", "http://localhost:3000/reset-password")
RESET_TOKEN_TTL_MINUTES = int(os.environ.get("RESET_TOKEN_TTL_MINUTES", "30"))
PASSWORD_MIN_LENGTH = int(os.environ.get("PASSWORD_MIN_LENGTH", "8"))

# Rate limit forgot-password
FORGOT_PASSWORD_MAX_PER_EMAIL = int(os.environ.get("FORGOT_PASSWORD_MAX_PER_EMAIL", "3"))
FORGOT_PASSWORD_EMAIL_WINDOW_MINUTES = int(
    os.environ.get("FORGOT_PASSWORD_EMAIL_WINDOW_MINUTES", "15")
)
FORGOT_PASSWORD_MAX_PER_IP = int(os.environ.get("FORGOT_PASSWORD_MAX_PER_IP", "10"))
FORGOT_PASSWORD_IP_WINDOW_MINUTES = int(
    os.environ.get("FORGOT_PASSWORD_IP_WINDOW_MINUTES", "60")
)
