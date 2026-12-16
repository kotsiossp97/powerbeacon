import uuid

import pytest

from powerbeacon.models.agents import AgentStatus
from powerbeacon.models.users import UserRole
from powerbeacon.services.agent_service import agent_service


def device_payload(**overrides):
    payload = {
        "name": "NAS",
        "mac_address": "00:11:22:33:44:55",
        "ip_address": "192.168.1.10",
        "os_type": "linux",
        "tags": ["storage"],
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def fake_wol(monkeypatch):
    """Record WOL dispatches instead of calling real agents. Hostnames in `fail` fail."""
    calls = []
    fail: set[str] = set()

    def _dispatch(agent, mac_address, broadcast_address="192.168.1.255", port=9):
        calls.append((agent.hostname, mac_address, broadcast_address))
        return agent.hostname not in fail

    monkeypatch.setattr(agent_service, "dispatch_wol", _dispatch)
    return calls, fail


class TestCreateDevice:
    def test_create_minimal(self, as_user, make_user):
        me = make_user()
        response = as_user(me).post("/api/devices", json=device_payload())
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["owner_id"] == str(me.id)
        assert body["owner_name"] == me.full_name
        assert body["tags"] == ["storage"]
        assert body["agents"] == []
        assert body["is_online"] is False

    def test_viewer_cannot_create(self, as_user, make_user):
        response = as_user(make_user(UserRole.VIEWER)).post("/api/devices", json=device_payload())
        assert response.status_code == 403

    def test_invalid_os_type(self, as_user, make_user):
        response = as_user(make_user()).post("/api/devices", json=device_payload(os_type="beos"))
        assert response.status_code == 422

    def test_with_agents_in_same_cluster(self, as_user, make_user, make_cluster, make_agent):
        me = make_user()
        cluster = make_cluster(me)
        b = make_agent(hostname="bravo", cluster=cluster)
        a = make_agent(hostname="Alpha", cluster=cluster)
        response = as_user(me).post(
            "/api/devices",
            json=device_payload(cluster_id=str(cluster.id), agent_ids=[str(b.id), str(a.id)]),
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["cluster_name"] == "Lab"
        # agents are returned sorted case-insensitively by hostname
        assert [agent["hostname"] for agent in body["agents"]] == ["Alpha", "bravo"]

    def test_agents_must_match_device_cluster(self, as_user, make_user, make_cluster, make_agent):
        me = make_user()
        cluster = make_cluster(me)
        stray = make_agent(hostname="stray")  # no cluster
        response = as_user(me).post(
            "/api/devices",
            json=device_payload(cluster_id=str(cluster.id), agent_ids=[str(stray.id)]),
        )
        assert response.status_code == 422
        assert "stray" in response.json()["message"]

    def test_unknown_agent(self, as_user, make_user):
        response = as_user(make_user()).post(
            "/api/devices", json=device_payload(agent_ids=[str(uuid.uuid4())])
        )
        assert response.status_code == 404

    def test_unknown_cluster(self, as_user, make_user):
        response = as_user(make_user()).post(
            "/api/devices", json=device_payload(cluster_id=str(uuid.uuid4()))
        )
        assert response.status_code == 404

    def test_cannot_use_someone_elses_cluster(self, as_user, make_user, make_cluster):
        owner = make_user()
        cluster = make_cluster(owner)
        response = as_user(make_user()).post(
            "/api/devices", json=device_payload(cluster_id=str(cluster.id))
        )
        assert response.status_code == 403


class TestDuplicateMacAddress:
    def test_create_with_existing_mac_returns_409(self, as_user, make_user):
        client = as_user(make_user())
        assert client.post("/api/devices", json=device_payload(name="NAS")).status_code == 201
        response = client.post("/api/devices", json=device_payload(name="Other"))
        assert response.status_code == 409
        assert response.json()["message"] == (
            "MAC address 00:11:22:33:44:55 is already used by device 'NAS'."
        )
        assert client.get("/api/devices").json()["count"] == 1

    def test_mac_comparison_ignores_case(self, as_user, make_user):
        client = as_user(make_user())
        client.post("/api/devices", json=device_payload(mac_address="aa:bb:cc:dd:ee:ff"))
        response = client.post(
            "/api/devices", json=device_payload(name="Other", mac_address="AA:BB:CC:DD:EE:FF")
        )
        assert response.status_code == 409

    def test_update_to_existing_mac_returns_409(self, as_user, make_user, make_device):
        me = make_user()
        first = make_device(me, name="first")
        second = make_device(me, name="second")
        response = as_user(me).put(
            f"/api/devices/{second.id}", json={"mac_address": first.mac_address}
        )
        assert response.status_code == 409
        assert "'first'" in response.json()["message"]

    def test_update_keeping_own_mac_is_allowed(self, as_user, make_user, make_device):
        me = make_user()
        device = make_device(me)
        response = as_user(me).put(
            f"/api/devices/{device.id}",
            json={"mac_address": device.mac_address.lower(), "name": "Renamed"},
        )
        assert response.status_code == 200, response.text

    def test_database_race_still_returns_409(self, as_user, make_user, monkeypatch):
        # Simulate another request inserting the same MAC between check and commit.
        from powerbeacon.routes import devices as devices_routes

        client = as_user(make_user())
        client.post("/api/devices", json=device_payload())
        monkeypatch.setattr(devices_routes, "_ensure_mac_available", lambda *a, **k: None)
        response = client.post("/api/devices", json=device_payload(name="Racer"))
        assert response.status_code == 409


class TestReadDevices:
    def test_list_and_get(self, as_user, make_user, make_device):
        owner = make_user()
        d1 = make_device(owner, name="first")
        make_device(owner, name="second")
        viewer = as_user(make_user(UserRole.VIEWER))

        listing = viewer.get("/api/devices").json()
        assert listing["count"] == 2
        # newest first
        assert [d["name"] for d in listing["devices"]] == ["second", "first"]

        detail = viewer.get(f"/api/devices/{d1.id}")
        assert detail.status_code == 200
        assert detail.json()["name"] == "first"

    def test_get_missing(self, as_user, make_user):
        assert as_user(make_user()).get(f"/api/devices/{uuid.uuid4()}").status_code == 404

    def test_requires_auth(self, client):
        assert client.get("/api/devices").status_code == 401


class TestUpdateDevice:
    def test_owner_updates(self, as_user, make_user, make_device):
        me = make_user()
        device = make_device(me)
        response = as_user(me).put(
            f"/api/devices/{device.id}", json={"name": "Renamed", "tags": ["a", "b"]}
        )
        assert response.status_code == 200, response.text
        assert response.json()["name"] == "Renamed"
        assert response.json()["tags"] == ["a", "b"]

    def test_admin_updates_others_device(self, as_user, make_user, make_device):
        device = make_device(make_user())
        response = as_user(make_user(UserRole.ADMIN)).put(
            f"/api/devices/{device.id}", json={"description": "managed by admin"}
        )
        assert response.status_code == 200

    def test_other_user_cannot_update(self, as_user, make_user, make_device):
        device = make_device(make_user())
        response = as_user(make_user()).put(f"/api/devices/{device.id}", json={"name": "x"})
        assert response.status_code == 403

    def test_moving_cluster_requires_aligned_agents(
        self, as_user, make_user, make_device, make_cluster, make_agent
    ):
        me = make_user()
        old = make_cluster(me, name="old")
        new = make_cluster(me, name="new")
        agent = make_agent(cluster=old)
        device = make_device(me, cluster=old, agents=[agent])

        response = as_user(me).put(f"/api/devices/{device.id}", json={"cluster_id": str(new.id)})
        assert response.status_code == 422

        response = as_user(me).put(
            f"/api/devices/{device.id}", json={"cluster_id": str(new.id), "agent_ids": []}
        )
        assert response.status_code == 200
        assert response.json()["cluster_name"] == "new"
        assert response.json()["agents"] == []

    def test_update_missing(self, as_user, make_user):
        response = as_user(make_user()).put(f"/api/devices/{uuid.uuid4()}", json={"name": "x"})
        assert response.status_code == 404


class TestDeleteDevice:
    def test_owner_deletes_device_with_agents(self, as_user, make_user, make_device, make_agent):
        me = make_user()
        agent = make_agent()
        device = make_device(me, agents=[agent])
        client = as_user(me)
        assert client.delete(f"/api/devices/{device.id}").status_code == 200
        assert client.get(f"/api/devices/{device.id}").status_code == 404
        # the agent itself is untouched
        assert as_user(make_user(UserRole.ADMIN)).get(f"/api/agents/{agent.id}").status_code == 200

    def test_other_user_cannot_delete(self, as_user, make_user, make_device):
        device = make_device(make_user())
        assert as_user(make_user()).delete(f"/api/devices/{device.id}").status_code == 403


class TestWakeDevice:
    def test_wake_through_online_agents(
        self, as_user, make_user, make_device, make_agent, fake_wol
    ):
        calls, fail = fake_wol
        me = make_user()
        ok = make_agent(hostname="ok")
        broken = make_agent(hostname="broken")
        asleep = make_agent(hostname="asleep", status=AgentStatus.OFFLINE)
        fail.add("broken")
        device = make_device(me, agents=[ok, broken, asleep], ip_address="10.1.2.3")

        response = as_user(me).post(f"/api/devices/{device.id}/wake")
        assert response.status_code == 202, response.text
        message = response.json()["message"]
        assert "1 agent(s)" in message
        assert "Failed: broken" in message
        assert "Offline: asleep" in message
        # broadcast is derived from the device IP; offline agents are skipped
        assert sorted(calls) == [
            ("broken", device.mac_address, "10.1.2.255"),
            ("ok", device.mac_address, "10.1.2.255"),
        ]

    def test_all_agents_fail_returns_503(
        self, as_user, make_user, make_device, make_agent, fake_wol
    ):
        _, fail = fake_wol
        me = make_user()
        agent = make_agent(hostname="broken")
        fail.add("broken")
        device = make_device(me, agents=[agent])
        assert as_user(me).post(f"/api/devices/{device.id}/wake").status_code == 503

    def test_only_offline_agents_returns_503(
        self, as_user, make_user, make_device, make_agent, fake_wol
    ):
        me = make_user()
        agent = make_agent(hostname="asleep", status=AgentStatus.OFFLINE)
        device = make_device(me, agents=[agent])
        response = as_user(me).post(f"/api/devices/{device.id}/wake")
        assert response.status_code == 503
        assert "asleep" in response.json()["message"]

    def test_device_without_agents(self, as_user, make_user, make_device, fake_wol):
        me = make_user()
        device = make_device(me)
        assert as_user(me).post(f"/api/devices/{device.id}/wake").status_code == 422

    def test_viewer_cannot_wake(self, as_user, make_user, make_device, make_agent, fake_wol):
        device = make_device(make_user(), agents=[make_agent()])
        response = as_user(make_user(UserRole.VIEWER)).post(f"/api/devices/{device.id}/wake")
        assert response.status_code == 403
        assert fake_wol[0] == []

    def test_other_user_cannot_wake(self, as_user, make_user, make_device, make_agent, fake_wol):
        device = make_device(make_user(), agents=[make_agent()])
        assert as_user(make_user()).post(f"/api/devices/{device.id}/wake").status_code == 403
