def test_login_missing_fields_returns_400(client):
    response = client.post("/auth/login", json={})
    assert response.status_code == 400


def test_me_without_token_returns_401(client):
    response = client.get("/auth/me")
    assert response.status_code == 401
