import pytest
from bson.objectid import ObjectId
from flask_jwt_extended import create_access_token

from models.models import UserModel

USER_ID = ObjectId()
OTHER_ID = ObjectId()


def base_user():
    return {
        "_id": USER_ID,
        "username": "arvin",
        "password": b"$2b$12$hashdummy",
        "email": "arvin@mail.com",
        "alamat": "Jl. Lama No. 1",
        "notelp": "081200000000",
        "branch": ObjectId(),
    }


@pytest.fixture
def fake_db(monkeypatch):
    """Ganti UserModel dengan store in-memory supaya tes tidak butuh Mongo."""
    store = {"user": base_user(), "usernames": {}, "updates": []}

    def find_by_id(user_id):
        return dict(store["user"]) if str(store["user"]["_id"]) == str(user_id) else None

    def find_by_username(username):
        if username == store["user"]["username"]:
            return dict(store["user"])
        return store["usernames"].get(username)

    def update_user(user_id, data):
        store["updates"].append(data)
        store["user"].update(data)

    monkeypatch.setattr(UserModel, "find_by_id", staticmethod(find_by_id))
    monkeypatch.setattr(UserModel, "find_by_username", staticmethod(find_by_username))
    monkeypatch.setattr(UserModel, "update_user", staticmethod(update_user))
    return store


@pytest.fixture
def auth_header(client):
    from app import app as flask_app

    with flask_app.app_context():
        token = create_access_token(
            identity=str(USER_ID),
            additional_claims={"username": "arvin", "branch_id": str(ObjectId())},
        )
    return {"Authorization": f"Bearer {token}"}


def test_get_profile_without_token_returns_401(client):
    assert client.get("/profile").status_code == 401


def test_put_profile_without_token_returns_401(client):
    assert client.put("/profile", json={"notelp": "0813"}).status_code == 401


def test_get_profile_returns_user_without_password(client, fake_db, auth_header):
    response = client.get("/profile", headers=auth_header)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["username"] == "arvin"
    assert data["email"] == "arvin@mail.com"
    assert "password" not in data


def test_get_profile_missing_user_returns_404(client, fake_db, auth_header, monkeypatch):
    monkeypatch.setattr(UserModel, "find_by_id", staticmethod(lambda user_id: None))

    response = client.get("/profile", headers=auth_header)

    assert response.status_code == 404


def test_partial_update_only_touches_given_fields(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"notelp": "081399998888"})

    assert response.status_code == 200
    assert fake_db["updates"] == [{"notelp": "081399998888"}]
    data = response.get_json()["data"]
    assert data["notelp"] == "081399998888"
    assert data["alamat"] == "Jl. Lama No. 1"


def test_update_strips_whitespace(client, fake_db, auth_header):
    client.put("/profile", headers=auth_header, json={"alamat": "  Jl. Baru No. 2  "})

    assert fake_db["updates"] == [{"alamat": "Jl. Baru No. 2"}]


def test_update_rejects_password_field(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"password": "rahasia"})

    assert response.status_code == 400
    assert "password" in response.get_json()["message"]
    assert fake_db["updates"] == []


def test_update_rejects_branch_field(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"branch": str(ObjectId())})

    assert response.status_code == 400
    assert fake_db["updates"] == []


def test_update_rejects_empty_body(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={})

    assert response.status_code == 400
    assert response.get_json()["message"] == "Tidak ada field yang diubah"


def test_update_rejects_blank_value(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"alamat": "   "})

    assert response.status_code == 400
    assert fake_db["updates"] == []


def test_update_rejects_invalid_email(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"email": "bukan-email"})

    assert response.status_code == 400
    assert fake_db["updates"] == []


def test_update_rejects_username_taken_by_other_user(client, fake_db, auth_header):
    fake_db["usernames"]["budi"] = {"_id": OTHER_ID, "username": "budi"}

    response = client.put("/profile", headers=auth_header, json={"username": "budi"})

    assert response.status_code == 400
    assert response.get_json()["message"] == "Username sudah ada"
    assert fake_db["updates"] == []


def test_update_allows_same_username_for_self(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"username": "arvin"})

    assert response.status_code == 200
    assert response.get_json().get("token_stale") is None


def test_username_change_flags_token_stale(client, fake_db, auth_header):
    response = client.put("/profile", headers=auth_header, json={"username": "arvin_baru"})

    assert response.status_code == 200
    body = response.get_json()
    assert body["token_stale"] is True
    assert body["data"]["username"] == "arvin_baru"
