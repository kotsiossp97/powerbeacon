import datetime as dt
import uuid

import pytest
from sqlmodel import select

from powerbeacon.models.agents import Agent, AgentStatus
from powerbeacon.models.users import UserRole

REGISTRATION = {
    "hostname": "pi-agent",
    "ip": "10.0.0.9",
    "port": 18080,
    "os": "linux",
    "version": "1.0.8",
}


class TestRegistration:
    def test_register_new_agent(self, client, session):
        response = client.post("/api/agents/register", json=REGISTRATION)
        assert response.status_code == 201, response.text
        body = response.json()
        assert len(body["token"]) >= 32

        agent = session.get(Agent, uuid.UUID(body["agent_id"]))
        assert agent is not None
        assert agent.status == AgentStatus.ONLINE
        assert agent.token == body["token"]

    def test_reregistering_same_hostname_updates_existing(self, client, session):
        first = client.post("/api/agents/register", json=REGISTRATION).json()
        second = client.post(
            "/api/agents/register",
            json={**REGISTRATION, "ip": "10.0.0.10", "version": "1.0.9"},
        ).json()

        assert second["agent_id"] == first["agent_id"]
        agent = session.get(Agent, uuid.UUID(first["agent_id"]))
        session.refresh(agent)
        assert (agent.ip, agent.version) == ("10.0.0.10", "1.0.9")

    @pytest.mark.parametrize("os_name", ["linux", "windows", "darwin"])
    def test_every_supported_os_registers(self, client, os_name):
        response = client.post(
            "/api/agents/register", json={**REGISTRATION, "hostname": os_name, "os": os_name}
        )
        assert response.status_code == 201, response.text

    @pytest.mark.parametrize("os_name", ["amiga", "Linux", "", "freebsd"])
    def test_unsupported_os_is_rejected_with_422(self, client, session, os_name):
        response = client.post("/api/agents/register", json={**REGISTRATION, "os": os_name})
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "os"]
        assert session.exec(select(Agent)).first() is None

    def test_reregistering_with_bad_os_leaves_agent_untouched(self, client, session):
        first = client.post("/api/agents/register", json=REGISTRATION).json()
        response = client.post(
            "/api/agents/register", json={**REGISTRATION, "os": "amiga", "ip": "10.9.9.9"}
        )
        assert response.status_code == 422
        agent = session.get(Agent, uuid.UUID(first["agent_id"]))
        session.refresh(agent)
        assert (agent.os, agent.ip) == ("linux", "10.0.0.9")


class TestHeartbeat:
    @pytest.fixture
    def registered(self, client):
        return client.post("/api/agents/register", json=REGISTRATION).json()

    def test_valid_heartbeat_marks_online(self, client, session, registered):
        agent = session.get(Agent, uuid.UUID(registered["agent_id"]))
        agent.status = AgentStatus.OFFLINE
        agent.last_seen = dt.datetime.now(dt.UTC) - dt.timedelta(hours=1)
        session.add(agent)
        session.commit()

        response = client.post(
            "/api/agents/heartbeat",
            json={"agent_id": registered["agent_id"]},
            headers={"Authorization": f"Bearer {registered['token']}"},
        )
        assert response.status_code == 204

        session.refresh(agent)
        assert agent.status == AgentStatus.ONLINE
        assert agent.last_seen > dt.datetime.now(dt.UTC) - dt.timedelta(minutes=1)

    def test_missing_authorization(self, client, registered):
        response = client.post("/api/agents/heartbeat", json={"agent_id": registered["agent_id"]})
        assert response.status_code == 401

    def test_wrong_token(self, client, registered):
        response = client.post(
            "/api/agents/heartbeat",
            json={"agent_id": registered["agent_id"]},
            headers={"Authorization": "Bearer wrong"},
        )
        assert response.status_code == 401

    def test_invalid_agent_id(self, client, registered):
        response = client.post(
            "/api/agents/heartbeat",
            json={"agent_id": "not-a-uuid"},
            headers={"Authorization": f"Bearer {registered['token']}"},
        )
        assert response.status_code == 400

    def test_unknown_agent(self, client, registered):
        response = client.post(
            "/api/agents/heartbeat",
            json={"agent_id": str(uuid.uuid4())},
            headers={"Authorization": f"Bearer {registered['token']}"},
        )
        assert response.status_code == 404


class TestListAndGet:
    def test_list_marks_stale_agents_offline(self, as_user, make_user, make_agent):
        make_agent(hostname="fresh")
        make_agent(hostname="stale", last_seen=dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5))

        body = as_user(make_user()).get("/api/agents").json()
        assert body["count"] == 2
        statuses = {a["hostname"]: a["status"] for a in body["agents"]}
        assert statuses == {"fresh": "online", "stale": "offline"}

    def test_list_does_not_leak_tokens(self, as_user, make_user, make_agent):
        make_agent()
        body = as_user(make_user()).get("/api/agents").json()
        assert "token" not in body["agents"][0]

    def test_cluster_and_device_info(
        self, as_user, make_user, make_agent, make_cluster, make_device
    ):
        owner = make_user(full_name="Owner Person")
        cluster = make_cluster(owner, name="Rack")
        agent = make_agent(cluster=cluster)
        make_device(owner, cluster=cluster, agents=[agent])

        body = as_user(owner).get(f"/api/agents/{agent.id}").json()
        assert body["cluster_name"] == "Rack"
        assert body["owner_id"] == str(owner.id)
        assert body["owner_name"] == "Owner Person"
        assert body["device_count"] == 1

    def test_viewers_are_denied(self, as_user, make_user, make_agent):
        agent = make_agent()
        viewer = as_user(make_user(UserRole.VIEWER))
        assert viewer.get("/api/agents").status_code == 403
        assert viewer.get(f"/api/agents/{agent.id}").status_code == 403

    def test_get_missing(self, as_user, make_user):
        assert as_user(make_user()).get(f"/api/agents/{uuid.uuid4()}").status_code == 404


class TestDelete:
    def test_admin_deletes_unassigned_agent(self, as_user, make_user, make_agent, make_device):
        agent = make_agent()
        device = make_device(make_user(), agents=[agent])
        admin = as_user(make_user(UserRole.ADMIN))

        assert admin.delete(f"/api/agents/{agent.id}").status_code == 200
        assert admin.get(f"/api/agents/{agent.id}").status_code == 404
        # device survives, link removed
        assert admin.get(f"/api/devices/{device.id}").json()["agents"] == []

    def test_cluster_owner_can_delete(self, as_user, make_user, make_agent, make_cluster):
        owner = make_user()
        agent = make_agent(cluster=make_cluster(owner))
        assert as_user(owner).delete(f"/api/agents/{agent.id}").status_code == 200

    def test_regular_user_cannot_delete_unowned_agent(self, as_user, make_user, make_agent):
        agent = make_agent()
        assert as_user(make_user()).delete(f"/api/agents/{agent.id}").status_code == 403

    def test_delete_missing(self, as_user, superuser):
        assert as_user(superuser).delete(f"/api/agents/{uuid.uuid4()}").status_code == 404
