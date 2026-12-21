from powerbeacon.models.users import UserRole
from tests.conftest import DEFAULT_PASSWORD, auth_headers


class TestHealthAndStatic:
    def test_health(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    def test_openapi_schema_is_served(self, client):
        response = client.get("/api/openapi.json")
        assert response.status_code == 200
        assert response.json()["info"]["title"] == "PowerBeacon API"

    def test_unknown_agent_binary_returns_404(self, client):
        response = client.get("/agents/plan9-mips")
        assert response.status_code == 404
        assert "plan9-mips" in response.json()["message"]


class TestSetup:
    def test_status_before_setup(self, client):
        response = client.get("/api/setup/status")
        assert response.status_code == 200
        assert response.json() == {"is_setup_complete": False, "user_count": 0}

    def test_init_creates_superuser_even_if_other_role_requested(self, client):
        response = client.post(
            "/api/setup/init",
            json={"username": "admin", "password": DEFAULT_PASSWORD, "role": "viewer"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["username"] == "admin"
        assert body["role"] == "superuser"
        assert "password" not in body and "hashed_password" not in body

        status = client.get("/api/setup/status").json()
        assert status == {"is_setup_complete": True, "user_count": 1}

    def test_init_only_works_once(self, client, make_user):
        make_user(UserRole.SUPERUSER)
        response = client.post(
            "/api/setup/init", json={"username": "second", "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 400
        assert "already initialized" in response.json()["message"]

    def test_init_rejects_incomplete_oidc(self, client):
        response = client.post(
            "/api/setup/init",
            json={
                "username": "admin",
                "password": DEFAULT_PASSWORD,
                "oidc": {"enabled": True, "client_id": "abc"},
            },
        )
        assert response.status_code == 400
        assert client.get("/api/setup/status").json()["user_count"] == 0

    def test_init_rejects_short_password(self, client):
        response = client.post("/api/setup/init", json={"username": "admin", "password": "123"})
        assert response.status_code == 422


class TestLogin:
    def test_login_success_and_me(self, client, make_user):
        user = make_user(UserRole.ADMIN, username="alice")
        response = client.post(
            "/api/auth/login", data={"username": "alice", "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        assert response.json()["token_type"] == "bearer"

        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["id"] == str(user.id)
        assert me.json()["role"] == "admin"

    def test_login_wrong_password(self, client, make_user):
        make_user(username="alice")
        response = client.post("/api/auth/login", data={"username": "alice", "password": "nope!"})
        assert response.status_code == 401

    def test_login_unknown_user(self, client):
        response = client.post(
            "/api/auth/login", data={"username": "ghost", "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 401

    def test_login_inactive_user(self, client, make_user):
        make_user(username="sleepy", is_active=False)
        response = client.post(
            "/api/auth/login", data={"username": "sleepy", "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 401
        assert response.json()["message"] == "Inactive user"


class TestTokenValidation:
    def test_me_requires_token(self, client):
        assert client.get("/api/auth/me").status_code == 401

    def test_me_rejects_garbage_token(self, client):
        response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code == 403

    def test_me_rejects_token_signed_with_other_secret(self, client, make_user):
        import jwt

        user = make_user()
        forged = jwt.encode({"sub": str(user.id)}, "some-other-secret", algorithm="HS256")
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
        assert response.status_code == 403

    def test_me_rejects_expired_token(self, client, make_user):
        import datetime as dt

        from powerbeacon.core.security import create_access_token

        user = make_user()
        token = create_access_token(user.id, expires_delta=dt.timedelta(seconds=-5))
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403

    def test_deleted_user_token_is_rejected(self, client, make_user, session):
        user = make_user()
        headers = auth_headers(user)
        session.delete(user)
        session.commit()
        assert client.get("/api/auth/me", headers=headers).status_code == 404

    def test_inactive_user_token_is_rejected(self, client, make_user, session):
        user = make_user()
        headers = auth_headers(user)
        user.is_active = False
        session.add(user)
        session.commit()
        assert client.get("/api/auth/me", headers=headers).status_code == 400

    def test_oauth_login_without_oidc_redirects_to_password_login(self, client):
        response = client.get("/api/auth/login/oauth", follow_redirects=False)
        assert response.status_code in (302, 307)
        assert response.headers["location"].endswith("/api/auth/login")
