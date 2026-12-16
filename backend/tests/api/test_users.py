import uuid

import pytest

from powerbeacon.models.users import UserRole
from tests.conftest import DEFAULT_PASSWORD


class TestListUsers:
    @pytest.mark.parametrize("role", [UserRole.SUPERUSER, UserRole.ADMIN])
    def test_privileged_roles_see_full_details(self, as_user, make_user, role):
        me = make_user(role)
        make_user(UserRole.VIEWER, email="v@example.com", is_active=False)

        response = as_user(me).get("/api/users")
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 2
        viewer = next(u for u in body["data"] if u["role"] == "viewer")
        assert viewer["email"] == "v@example.com"
        assert viewer["is_active"] is False

    def test_user_role_gets_redacted_view(self, as_user, make_user):
        me = make_user(UserRole.USER)
        make_user(UserRole.ADMIN, email="boss@example.com", is_active=False)

        body = as_user(me).get("/api/users").json()
        assert body["count"] == 2
        for user in body["data"]:
            assert user["email"] is None
            assert user["role"] == "user"
            assert user["is_active"] is True

    def test_viewer_cannot_list_users(self, as_user, make_user):
        assert as_user(make_user(UserRole.VIEWER)).get("/api/users").status_code == 403

    def test_pagination(self, as_user, make_user):
        me = make_user(UserRole.SUPERUSER)
        for _ in range(4):
            make_user()
        body = as_user(me).get("/api/users?skip=1&limit=2").json()
        assert body["count"] == 5
        assert len(body["data"]) == 2


class TestCreateUser:
    def test_superuser_creates_user(self, as_user, superuser, client):
        response = as_user(superuser).post(
            "/api/users",
            json={"username": "bob", "password": DEFAULT_PASSWORD, "role": "admin"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["role"] == "admin"

        login = client.post(
            "/api/auth/login", data={"username": "bob", "password": DEFAULT_PASSWORD}
        )
        assert login.status_code == 200

    def test_duplicate_username_rejected(self, as_user, superuser):
        response = as_user(superuser).post(
            "/api/users", json={"username": "root", "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 400

    @pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.USER, UserRole.VIEWER])
    def test_non_superusers_cannot_create(self, as_user, make_user, role):
        response = as_user(make_user(role)).post(
            "/api/users", json={"username": "x", "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 403


class TestReadUser:
    def test_read_self(self, as_user, make_user):
        me = make_user(UserRole.VIEWER)
        response = as_user(me).get(f"/api/users/{me.id}")
        assert response.status_code == 200
        assert response.json()["username"] == me.username

    def test_non_superuser_cannot_read_others(self, as_user, make_user):
        me = make_user(UserRole.ADMIN)
        other = make_user()
        assert as_user(me).get(f"/api/users/{other.id}").status_code == 403

    def test_superuser_reads_others_and_gets_404_for_missing(self, as_user, superuser, make_user):
        other = make_user()
        client = as_user(superuser)
        assert client.get(f"/api/users/{other.id}").status_code == 200
        assert client.get(f"/api/users/{uuid.uuid4()}").status_code == 404


class TestUpdateOwnAccount:
    def test_update_me(self, as_user, make_user):
        me = make_user(UserRole.VIEWER)
        response = as_user(me).patch("/api/users/me", json={"full_name": "New Name"})
        assert response.status_code == 200
        assert response.json()["full_name"] == "New Name"

    def test_change_password(self, as_user, make_user, client):
        me = make_user(username="carol")
        response = as_user(me).patch(
            "/api/users/me/password",
            json={"current_password": DEFAULT_PASSWORD, "new_password": "brand-new-pass"},
        )
        assert response.status_code == 200
        assert (
            client.post(
                "/api/auth/login", data={"username": "carol", "password": DEFAULT_PASSWORD}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login", data={"username": "carol", "password": "brand-new-pass"}
            ).status_code
            == 200
        )

    def test_change_password_requires_current_password(self, as_user, make_user):
        me = make_user()
        response = as_user(me).patch(
            "/api/users/me/password",
            json={"current_password": "wrong-password", "new_password": "brand-new-pass"},
        )
        assert response.status_code == 400


class TestUpdateOtherUser:
    def test_superuser_updates_any_field(self, as_user, superuser, make_user):
        target = make_user()
        response = as_user(superuser).patch(
            f"/api/users/{target.id}",
            json={"full_name": "Renamed", "role": "admin", "is_active": False},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["full_name"], body["role"], body["is_active"]) == ("Renamed", "admin", False)

    def test_admin_can_change_role_and_status_only(self, as_user, make_user):
        admin = make_user(UserRole.ADMIN)
        target = make_user()
        client = as_user(admin)

        ok = client.patch(f"/api/users/{target.id}", json={"role": "viewer", "is_active": False})
        assert ok.status_code == 200
        assert ok.json()["role"] == "viewer"

        denied = client.patch(f"/api/users/{target.id}", json={"full_name": "Hacked"})
        assert denied.status_code == 403

    @pytest.mark.parametrize("role", [UserRole.USER, UserRole.VIEWER])
    def test_regular_users_cannot_update_others(self, as_user, make_user, role):
        target = make_user()
        response = as_user(make_user(role)).patch(
            f"/api/users/{target.id}", json={"role": "superuser"}
        )
        assert response.status_code == 403

    def test_username_conflict(self, as_user, superuser, make_user):
        target = make_user(username="dave")
        response = as_user(superuser).patch(f"/api/users/{target.id}", json={"username": "root"})
        assert response.status_code == 409

    def test_missing_user(self, as_user, superuser):
        response = as_user(superuser).patch(f"/api/users/{uuid.uuid4()}", json={"role": "user"})
        assert response.status_code == 404


class TestDeleteUser:
    def test_superuser_deletes_user(self, as_user, superuser, make_user):
        target = make_user()
        client = as_user(superuser)
        assert client.delete(f"/api/users/{target.id}").status_code == 200
        assert client.get(f"/api/users/{target.id}").status_code == 404

    def test_superuser_cannot_delete_self(self, as_user, superuser):
        assert as_user(superuser).delete(f"/api/users/{superuser.id}").status_code == 403

    def test_admin_cannot_delete(self, as_user, make_user):
        target = make_user()
        assert (
            as_user(make_user(UserRole.ADMIN)).delete(f"/api/users/{target.id}").status_code == 403
        )

    def test_delete_missing(self, as_user, superuser):
        assert as_user(superuser).delete(f"/api/users/{uuid.uuid4()}").status_code == 404

    def test_delete_user_who_owns_devices_and_clusters(
        self, as_user, superuser, make_user, make_device, make_cluster
    ):
        target = make_user()
        make_device(target)
        make_cluster(target)
        response = as_user(superuser).delete(f"/api/users/{target.id}")
        assert response.status_code < 500, f"deleting an owner crashed: {response.status_code}"
