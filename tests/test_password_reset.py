from datetime import datetime, timedelta, timezone

import bcrypt
import pytest
from bson.objectid import ObjectId

from config import FORGOT_PASSWORD_MAX_PER_EMAIL, FORGOT_PASSWORD_MAX_PER_IP
from models.models import UserModel, PasswordResetModel, RateLimitModel
from utils import password_reset as pr

USER_ID = ObjectId()


@pytest.fixture
def fake_db(monkeypatch):
    """Store in-memory untuk User + token reset, supaya tes tidak butuh Mongo."""
    store = {
        "user": {
            "_id": USER_ID,
            "username": "arvin",
            "password": bcrypt.hashpw(b"passwordlama", bcrypt.gensalt()),
            "email": "arvin@mail.com",
        },
        "tokens": [],
        "sent": [],
        "attempts": [],
    }

    def find_by_email(email):
        return dict(store["user"]) if email == store["user"]["email"] else None

    def find_by_id(user_id):
        return dict(store["user"]) if str(user_id) == str(USER_ID) else None

    def update_user(user_id, data):
        store["user"].update(data)

    def insert_token(user_id, token_hash, expires_at):
        store["tokens"].append({
            "user_id": ObjectId(user_id),
            "token_hash": token_hash,
            "expires_at": expires_at,
        })

    def find_by_hash(token_hash):
        return next((t for t in store["tokens"] if t["token_hash"] == token_hash), None)

    def delete_by_hash(token_hash):
        store["tokens"][:] = [t for t in store["tokens"] if t["token_hash"] != token_hash]

    def delete_by_user(user_id):
        store["tokens"][:] = [t for t in store["tokens"] if str(t["user_id"]) != str(user_id)]

    def find_recent(scope, key, since):
        cocok = [
            a for a in store["attempts"]
            if a["scope"] == scope and a["key"] == key and a["at"] >= since
        ]
        return sorted(cocok, key=lambda a: a["at"])

    def record_attempt(scope, key):
        store["attempts"].append({
            "scope": scope,
            "key": key,
            "at": datetime.now(timezone.utc),
        })

    def fake_send_email(to, subject, text_body, html_body=None):
        store["sent"].append({"to": to, "subject": subject, "text": text_body})
        return True

    monkeypatch.setattr(RateLimitModel, "find_recent", staticmethod(find_recent))
    monkeypatch.setattr(RateLimitModel, "record_attempt", staticmethod(record_attempt))
    monkeypatch.setattr(UserModel, "find_by_email", staticmethod(find_by_email))
    monkeypatch.setattr(UserModel, "find_by_id", staticmethod(find_by_id))
    monkeypatch.setattr(UserModel, "update_user", staticmethod(update_user))
    monkeypatch.setattr(PasswordResetModel, "insert_token", staticmethod(insert_token))
    monkeypatch.setattr(PasswordResetModel, "find_by_hash", staticmethod(find_by_hash))
    monkeypatch.setattr(PasswordResetModel, "delete_by_hash", staticmethod(delete_by_hash))
    monkeypatch.setattr(PasswordResetModel, "delete_by_user", staticmethod(delete_by_user))
    # Di-patch di modul route, tempat nama send_email sebenarnya dipakai.
    monkeypatch.setattr("routes.auth_routes.send_email", fake_send_email)

    return store


def link_token(store):
    """Ambil token mentah dari isi email yang 'terkirim'."""
    return store["sent"][-1]["text"].split("token=")[1].split()[0]


def minta_reset(client):
    return client.post("/auth/forgot-password", json={"email": "arvin@mail.com"})


def reset_kuota(store):
    """Kosongkan catatan rate limit.

    Dipakai tes yang menguji perilaku token, bukan rate limit, supaya tesnya
    tidak ikut gagal kalau nilai limit di config diturunkan.
    """
    store["attempts"].clear()


# ==============================
#  POST /auth/forgot-password
# ==============================

def test_forgot_password_requires_email(client, fake_db):
    response = client.post("/auth/forgot-password", json={})

    assert response.status_code == 400
    assert fake_db["sent"] == []


def test_forgot_password_sends_email_for_registered_address(client, fake_db):
    response = minta_reset(client)

    assert response.status_code == 200
    assert len(fake_db["sent"]) == 1
    assert fake_db["sent"][0]["to"] == "arvin@mail.com"
    assert len(fake_db["tokens"]) == 1


def test_forgot_password_email_contains_reset_link(client, fake_db):
    from config import RESET_PASSWORD_URL

    minta_reset(client)

    assert RESET_PASSWORD_URL in fake_db["sent"][0]["text"]
    assert "token=" in fake_db["sent"][0]["text"]


def test_forgot_password_stores_hash_not_raw_token(client, fake_db):
    minta_reset(client)
    raw = link_token(fake_db)

    stored = fake_db["tokens"][0]["token_hash"]
    assert stored != raw
    assert stored == pr.hash_token(raw)


def test_unknown_email_gets_identical_response_and_sends_nothing(client, fake_db):
    known = minta_reset(client)
    unknown = client.post("/auth/forgot-password", json={"email": "tidakada@mail.com"})

    assert unknown.status_code == known.status_code == 200
    assert unknown.get_json() == known.get_json()
    assert len(fake_db["sent"]) == 1


def test_new_request_invalidates_previous_token(client, fake_db):
    minta_reset(client)
    token_lama = link_token(fake_db)
    reset_kuota(fake_db)
    minta_reset(client)

    assert len(fake_db["tokens"]) == 1
    response = client.post(
        "/auth/reset-password", json={"token": token_lama, "password": "passwordbaru"}
    )
    assert response.status_code == 400


# ==============================
#  POST /auth/reset-password
# ==============================

def test_reset_password_changes_password(client, fake_db):
    minta_reset(client)
    token = link_token(fake_db)

    response = client.post(
        "/auth/reset-password", json={"token": token, "password": "passwordbaru"}
    )

    assert response.status_code == 200
    assert bcrypt.checkpw(b"passwordbaru", fake_db["user"]["password"])
    assert not bcrypt.checkpw(b"passwordlama", fake_db["user"]["password"])


def test_reset_token_is_single_use(client, fake_db):
    minta_reset(client)
    token = link_token(fake_db)

    first = client.post("/auth/reset-password", json={"token": token, "password": "passwordbaru"})
    second = client.post("/auth/reset-password", json={"token": token, "password": "passwordlain"})

    assert first.status_code == 200
    assert second.status_code == 400
    assert bcrypt.checkpw(b"passwordbaru", fake_db["user"]["password"])


def test_expired_token_is_rejected(client, fake_db):
    minta_reset(client)
    token = link_token(fake_db)
    fake_db["tokens"][0]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)

    response = client.post(
        "/auth/reset-password", json={"token": token, "password": "passwordbaru"}
    )

    assert response.status_code == 400
    assert bcrypt.checkpw(b"passwordlama", fake_db["user"]["password"])


def test_naive_expiry_from_mongo_is_treated_as_utc(client, fake_db):
    """PyMongo mengembalikan datetime naive; token yang masih berlaku harus tetap diterima."""
    minta_reset(client)
    token = link_token(fake_db)
    fake_db["tokens"][0]["expires_at"] = (
        datetime.now(timezone.utc) + timedelta(minutes=10)
    ).replace(tzinfo=None)

    response = client.post(
        "/auth/reset-password", json={"token": token, "password": "passwordbaru"}
    )

    assert response.status_code == 200


def test_unknown_token_is_rejected(client, fake_db):
    response = client.post(
        "/auth/reset-password", json={"token": "token-ngawur", "password": "passwordbaru"}
    )

    assert response.status_code == 400
    assert bcrypt.checkpw(b"passwordlama", fake_db["user"]["password"])


def test_reset_requires_token_and_password(client, fake_db):
    assert client.post("/auth/reset-password", json={"password": "passwordbaru"}).status_code == 400
    assert client.post("/auth/reset-password", json={"token": "x"}).status_code == 400


def test_short_password_is_rejected_without_burning_token(client, fake_db):
    minta_reset(client)
    token = link_token(fake_db)

    short = client.post("/auth/reset-password", json={"token": token, "password": "abc"})
    assert short.status_code == 400

    # Token tidak ikut hangus, user bisa langsung coba lagi dengan password valid.
    retry = client.post("/auth/reset-password", json={"token": token, "password": "passwordbaru"})
    assert retry.status_code == 200


def test_login_works_with_new_password(client, fake_db, monkeypatch):
    monkeypatch.setattr(
        UserModel,
        "find_by_username",
        staticmethod(lambda u: dict(fake_db["user"]) if u == "arvin" else None),
    )
    fake_db["user"]["branch"] = ObjectId()

    minta_reset(client)
    token = link_token(fake_db)
    client.post("/auth/reset-password", json={"token": token, "password": "passwordbaru"})

    response = client.post("/auth/login", json={"username": "arvin", "password": "passwordbaru"})

    assert response.status_code == 200
    assert response.get_json()["data"]["access_token"]


# ==============================
#  Rate limit /auth/forgot-password
# ==============================

def kirim(client, email, ip="10.0.0.1"):
    return client.post(
        "/auth/forgot-password",
        json={"email": email},
        headers={"X-Forwarded-For": ip},
    )


def test_email_quota_blocks_after_limit(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        assert kirim(client, "arvin@mail.com").status_code == 200

    ditolak = kirim(client, "arvin@mail.com")

    assert ditolak.status_code == 429
    assert len(fake_db["sent"]) == FORGOT_PASSWORD_MAX_PER_EMAIL


def test_rejected_request_is_not_recorded(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "arvin@mail.com")
    kirim(client, "arvin@mail.com")

    # Kalau permintaan yang ditolak ikut tercatat, jendela waktunya tidak pernah
    # bergeser dan user terkunci lebih lama dari semestinya.
    percobaan_email = [a for a in fake_db["attempts"] if a["scope"] == "forgot_password_email"]
    assert len(percobaan_email) == FORGOT_PASSWORD_MAX_PER_EMAIL


def test_rate_limit_response_has_retry_after(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "arvin@mail.com")

    ditolak = kirim(client, "arvin@mail.com")

    assert 0 < int(ditolak.headers["Retry-After"]) <= 15 * 60


def test_email_quota_ignores_letter_case(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "arvin@mail.com")

    # Ganti huruf besar-kecil tidak boleh jadi celah untuk mengulang kuota.
    assert kirim(client, "ARVIN@Mail.com").status_code == 429


def test_unregistered_email_also_counted_with_identical_response(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "tidakada@mail.com")

    ditolak_asing = kirim(client, "tidakada@mail.com")

    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "arvin@mail.com")
    ditolak_terdaftar = kirim(client, "arvin@mail.com")

    # 429 untuk email terdaftar dan tidak terdaftar harus identik.
    assert ditolak_asing.status_code == ditolak_terdaftar.status_code == 429
    assert ditolak_asing.get_json() == ditolak_terdaftar.get_json()


def test_email_quota_is_per_address(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "oranglain@mail.com")

    # Kuota satu alamat habis tidak boleh mengunci alamat lain.
    assert kirim(client, "arvin@mail.com").status_code == 200


def test_ip_quota_blocks_sweep_across_many_addresses(client, fake_db):
    for i in range(FORGOT_PASSWORD_MAX_PER_IP):
        assert kirim(client, f"orang{i}@mail.com").status_code == 200

    ditolak = kirim(client, "orang-berikutnya@mail.com")

    assert ditolak.status_code == 429


def test_ip_quota_is_per_source(client, fake_db):
    for i in range(FORGOT_PASSWORD_MAX_PER_IP):
        kirim(client, f"orang{i}@mail.com", ip="10.0.0.1")

    # IP lain tidak boleh ikut terkunci.
    assert kirim(client, "arvin@mail.com", ip="10.0.0.2").status_code == 200


def test_client_ip_taken_from_first_forwarded_entry(client, fake_db):
    for i in range(FORGOT_PASSWORD_MAX_PER_IP):
        kirim(client, f"orang{i}@mail.com", ip="203.0.113.9, 70.41.3.18, 150.172.238.178")

    # Proxy chain yang sama harus dikenali sebagai satu sumber.
    ditolak = kirim(client, "lagi@mail.com", ip="203.0.113.9, 10.10.10.10")
    assert ditolak.status_code == 429


def test_old_attempts_fall_out_of_window(client, fake_db):
    for _ in range(FORGOT_PASSWORD_MAX_PER_EMAIL):
        kirim(client, "arvin@mail.com")
    assert kirim(client, "arvin@mail.com").status_code == 429

    # Geser semua percobaan ke luar jendela waktu.
    for percobaan in fake_db["attempts"]:
        percobaan["at"] -= timedelta(hours=2)

    assert kirim(client, "arvin@mail.com").status_code == 200
