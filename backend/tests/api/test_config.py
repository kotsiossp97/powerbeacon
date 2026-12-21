import pytest

from powerbeacon.models.users import UserRole
from powerbeacon.services import app_metadata
from powerbeacon.services.device_reachability_service import device_reachability_service

VALID_OIDC = {
    "enabled": True,
    "server_metadata_url": "https://idp.example.com/.well-known/openid-configuration",
    "client_id": "powerbeacon",
    "client_secret": "s3cret",
}


class TestOIDCConfig:
    def test_default_is_disabled_and_public(self, client):
        response = client.get("/api/config/oidc")
        assert response.status_code == 200
        assert response.json() == {"enabled": False, "server_metadata_url": None, "client_id": None}

    def test_superuser_enables_oidc_and_secret_is_never_returned(self, client, as_user, superuser):
        response = as_user(superuser).put("/api/config/oidc", json=VALID_OIDC)
        assert response.status_code == 200, response.text
        assert response.json()["enabled"] is True

        public = client.get("/api/config/oidc").json()
        assert public["client_id"] == "powerbeacon"
        assert "client_secret" not in public

    def test_secret_can_be_omitted_when_updating(self, as_user, superuser):
        api = as_user(superuser)
        api.put("/api/config/oidc", json=VALID_OIDC)
        response = api.put(
            "/api/config/oidc", json={**VALID_OIDC, "client_id": "renamed", "client_secret": None}
        )
        assert response.status_code == 200

    def test_enabling_requires_all_fields(self, as_user, superuser):
        response = as_user(superuser).put(
            "/api/config/oidc", json={"enabled": True, "client_id": "x"}
        )
        assert response.status_code == 400

    def test_disabled_hides_details(self, client, as_user, superuser):
        api = as_user(superuser)
        api.put("/api/config/oidc", json=VALID_OIDC)
        api.put("/api/config/oidc", json={**VALID_OIDC, "enabled": False})
        assert client.get("/api/config/oidc").json() == {
            "enabled": False,
            "server_metadata_url": None,
            "client_id": None,
        }

    @pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.USER, UserRole.VIEWER])
    def test_only_superuser_can_update(self, as_user, make_user, role):
        response = as_user(make_user(role)).put("/api/config/oidc", json=VALID_OIDC)
        assert response.status_code == 403


class TestServiceConfig:
    def test_seeded_reachability_config(self, as_user, make_user):
        api = as_user(make_user(UserRole.VIEWER))
        listing = api.get("/api/config/services")
        assert listing.status_code == 200
        assert [s["service_name"] for s in listing.json()] == ["device_reachability"]

        single = api.get("/api/config/services/device_reachability").json()
        assert single["config_data"] == {
            "enabled": True,
            "interval_seconds": 60,
            "update_resolved_ip": True,
        }

    def test_unknown_service(self, as_user, make_user):
        assert as_user(make_user()).get("/api/config/services/nope").status_code == 404

    def test_requires_auth(self, client):
        assert client.get("/api/config/services").status_code == 401

    def test_superuser_updates_and_service_reloads(self, as_user, superuser, monkeypatch):
        reloaded = []

        async def _reload(session=None):
            reloaded.append(True)

        monkeypatch.setattr(device_reachability_service, "reload_runtime_config", _reload)

        new_config = {"enabled": False, "interval_seconds": 120, "update_resolved_ip": False}
        response = as_user(superuser).put(
            "/api/config/services",
            json={"service_name": "device_reachability", "config_data": new_config},
        )
        assert response.status_code == 200, response.text
        assert response.json()["config_data"] == new_config
        assert reloaded == [True]

    def test_admin_cannot_update(self, as_user, make_user):
        response = as_user(make_user(UserRole.ADMIN)).put(
            "/api/config/services",
            json={"service_name": "device_reachability", "config_data": {"enabled": False}},
        )
        assert response.status_code == 403


class TestAbout:
    def test_reports_current_version_and_update(self, as_user, make_user, monkeypatch):
        def _fake_fetch(url):
            if url.endswith("/releases/latest"):
                return {"tag_name": "v99.0.0", "html_url": "https://example.com/release"}
            return [{"login": "dev", "avatar_url": None, "html_url": None, "contributions": 3}]

        monkeypatch.setattr(app_metadata, "_fetch_json", _fake_fetch)

        body = as_user(make_user(UserRole.VIEWER)).get("/api/config/about").json()
        assert body["current_version"] == app_metadata.settings.app_version
        assert body["latest_version"] == "v99.0.0"
        assert body["update_available"] is True
        assert body["contributors"][0]["login"] == "dev"

    def test_works_offline(self, as_user, make_user):
        # _fetch_json raises URLError by default in tests (see conftest)
        response = as_user(make_user()).get("/api/config/about")
        assert response.status_code == 200
        assert response.json()["update_available"] is False

    def test_requires_auth(self, client):
        assert client.get("/api/config/about").status_code == 401
