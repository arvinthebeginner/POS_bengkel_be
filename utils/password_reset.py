import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from config import RESET_PASSWORD_URL, RESET_TOKEN_TTL_MINUTES
from models.models import PasswordResetModel


def hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def build_reset_link(raw_token):
    separator = "&" if "?" in RESET_PASSWORD_URL else "?"
    return f"{RESET_PASSWORD_URL}{separator}{urlencode({'token': raw_token})}"


def issue_token(user_id):
    """Buat token reset baru dan hanguskan token lama milik user ini.

    Return token mentah — hanya nilai inilah yang boleh masuk ke email, dan
    tidak pernah disimpan di database.
    """
    PasswordResetModel.delete_by_user(user_id)

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
    PasswordResetModel.insert_token(user_id, hash_token(raw_token), expires_at)
    return raw_token


def consume_token(raw_token):
    """Validasi token sekali pakai.

    Return user_id (str) kalau token sah, atau None kalau tidak ada / sudah
    kedaluwarsa. Token yang sudah dipakai maupun yang kedaluwarsa langsung
    dihapus, jadi tidak bisa dicoba lagi.
    """
    token_hash = hash_token(raw_token)
    record = PasswordResetModel.find_by_hash(token_hash)
    if not record:
        return None

    expires_at = record["expires_at"]
    if expires_at.tzinfo is None:
        # PyMongo mengembalikan datetime naive dalam UTC.
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    PasswordResetModel.delete_by_hash(token_hash)

    if expires_at < datetime.now(timezone.utc):
        return None

    return str(record["user_id"])


def build_reset_email(username, reset_link):
    subject = "Reset Password Pratama Motor"
    text_body = (
        f"Halo {username},\n\n"
        "Kami menerima permintaan reset password untuk akun Anda.\n"
        f"Buka link berikut untuk membuat password baru:\n\n{reset_link}\n\n"
        f"Link ini berlaku {RESET_TOKEN_TTL_MINUTES} menit dan hanya bisa dipakai sekali.\n"
        "Kalau Anda tidak merasa meminta reset password, abaikan email ini — "
        "password Anda tidak berubah.\n"
    )
    html_body = f"""\
<html>
  <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #222;">
    <p>Halo <strong>{username}</strong>,</p>
    <p>Kami menerima permintaan reset password untuk akun Anda.</p>
    <p>
      <a href="{reset_link}"
         style="display: inline-block; padding: 12px 20px; background: #1565c0;
                color: #fff; text-decoration: none; border-radius: 6px;">
        Buat Password Baru
      </a>
    </p>
    <p style="font-size: 13px; color: #555;">
      Atau salin link ini ke browser:<br>
      <a href="{reset_link}">{reset_link}</a>
    </p>
    <p style="font-size: 13px; color: #555;">
      Link berlaku <strong>{RESET_TOKEN_TTL_MINUTES} menit</strong> dan hanya bisa dipakai sekali.
    </p>
    <p style="font-size: 13px; color: #555;">
      Kalau Anda tidak merasa meminta reset password, abaikan email ini —
      password Anda tidak berubah.
    </p>
  </body>
</html>
"""
    return subject, text_body, html_body
