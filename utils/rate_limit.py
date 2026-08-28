from datetime import datetime, timedelta, timezone

from flask import request

from models.models import RateLimitModel


def client_ip():
    """IP asli pemanggil.

    Di Cloud Run request selalu lewat proxy, jadi request.remote_addr berisi IP
    proxy — sama untuk semua orang. IP asli ada di elemen pertama
    X-Forwarded-For.
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def check(scope, key, max_attempts, window_minutes):
    """Cek kuota tanpa mencatat apa pun.

    Return (allowed, retry_after_seconds). retry_after_seconds dihitung dari
    kapan percobaan terlama keluar dari jendela waktu, jadi angkanya benar-benar
    lama tunggu yang tersisa, bukan tebakan.
    """
    now = datetime.now(timezone.utc)
    since = now - timedelta(minutes=window_minutes)
    attempts = RateLimitModel.find_recent(scope, key, since)

    if len(attempts) < max_attempts:
        return True, 0

    oldest = attempts[0]["at"]
    if oldest.tzinfo is None:
        # PyMongo mengembalikan datetime naive dalam UTC.
        oldest = oldest.replace(tzinfo=timezone.utc)

    retry_after = (oldest + timedelta(minutes=window_minutes) - now).total_seconds()
    return False, max(int(retry_after), 1)


def record(scope, key):
    RateLimitModel.record_attempt(scope, key)
