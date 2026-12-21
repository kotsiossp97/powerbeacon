import uuid

import pytest

from powerbeacon.models.agents import AgentStatus
from powerbeacon.models.users import UserRole
from powerbeacon.services.agent_service import agent_service


class TestCreateCluster:
    def test_create_with_members(self, as_user, make_user, make_device, make_agent):
        me = make_user()
        device = make_device(me)
        agent = make_agent()
        response = as_user(me).post(
            "/api/clusters",
            json={
                "name": "Homelab",
                "tags": ["home"],
                "device_ids": [str(device.id)],
                "agent_ids": [str(agent.id)],
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["owner_id"] == str(me.id)
        assert (body["device_count"], body["agent_count"]) == (1, 1)

        detail = as_user(me).get(f"/api/clusters/{body['id']}").json()
        assert [d["name"] for d in detail["devices"]] == [device.name]
        assert [a["hostname"] for a in detail["agents"]] == [agent.hostname]
        assert detail["devices"][0]["cluster_name"] == "Homelab"

    def test_viewer_cannot_create(self, as_user, make_user):
        response = as_user(make_user(UserRole.VIEWER)).post("/api/clusters", json={"name": "x"})
        assert response.status_code == 403

    def test_cannot_add_someone_elses_device(self, as_user, make_user, make_device):
        device = make_device(make_user(), name="not-mine")
        response = as_user(make_user()).post(
            "/api/clusters", json={"name": "x", "device_ids": [str(device.id)]}
        )
        assert response.status_code == 403
        assert "not-mine" in response.json()["message"]

    def test_unknown_member_ids(self, as_user, make_user):
        client = as_user(make_user())
        missing = [str(uuid.uuid4())]
        assert (
            client.post("/api/clusters", json={"name": "x", "device_ids": missing}).status_code
            == 404
        )
        assert (
            client.post("/api/clusters", json={"name": "x", "agent_ids": missing}).status_code
            == 404
        )


class TestReadClusters:
    def test_list(self, as_user, make_user, make_cluster):
        owner = make_user()
        make_cluster(owner, name="one")
        make_cluster(owner, name="two")
        body = as_user(make_user(UserRole.VIEWER)).get("/api/clusters").json()
        assert body["count"] == 2
        assert {c["name"] for c in body["clusters"]} == {"one", "two"}

    def test_get_missing(self, as_user, make_user):
        assert as_user(make_user()).get(f"/api/clusters/{uuid.uuid4()}").status_code == 404


class TestUpdateCluster:
    def test_rename_keeps_membership(self, as_user, make_user, make_cluster, make_device):
        me = make_user()
        cluster = make_cluster(me)
        make_device(me, cluster=cluster)
        response = as_user(me).put(f"/api/clusters/{cluster.id}", json={"name": "Renamed"})
        assert response.status_code == 200
        assert response.json()["name"] == "Renamed"
        assert response.json()["device_count"] == 1

    def test_removing_agent_prunes_device_links(
        self, as_user, make_user, make_cluster, make_device, make_agent
    ):
        me = make_user()
        cluster = make_cluster(me)
        keep = make_agent(hostname="keep", cluster=cluster)
        drop = make_agent(hostname="drop", cluster=cluster)
        device = make_device(me, cluster=cluster, agents=[keep, drop])

        response = as_user(me).put(
            f"/api/clusters/{cluster.id}", json={"agent_ids": [str(keep.id)]}
        )
        assert response.status_code == 200, response.text
        assert response.json()["agent_count"] == 1

        device_body = as_user(me).get(f"/api/devices/{device.id}").json()
        assert [a["hostname"] for a in device_body["agents"]] == ["keep"]

    def test_replacing_devices_detaches_old_ones(
        self, as_user, make_user, make_cluster, make_device
    ):
        me = make_user()
        cluster = make_cluster(me)
        old = make_device(me, cluster=cluster)
        new = make_device(me)

        as_user(me).put(f"/api/clusters/{cluster.id}", json={"device_ids": [str(new.id)]})

        assert as_user(me).get(f"/api/devices/{old.id}").json()["cluster_id"] is None
        assert as_user(me).get(f"/api/devices/{new.id}").json()["cluster_id"] == str(cluster.id)

    def test_other_user_cannot_update(self, as_user, make_user, make_cluster):
        cluster = make_cluster(make_user())
        response = as_user(make_user()).put(f"/api/clusters/{cluster.id}", json={"name": "x"})
        assert response.status_code == 403


class TestDeleteCluster:
    def test_delete_detaches_members(
        self, as_user, make_user, make_cluster, make_device, make_agent
    ):
        me = make_user()
        cluster = make_cluster(me)
        agent = make_agent(cluster=cluster)
        device = make_device(me, cluster=cluster)
        client = as_user(me)

        assert client.delete(f"/api/clusters/{cluster.id}").status_code == 200
        assert client.get(f"/api/clusters/{cluster.id}").status_code == 404
        assert client.get(f"/api/devices/{device.id}").json()["cluster_id"] is None
        assert client.get(f"/api/agents/{agent.id}").json()["cluster_id"] is None

    def test_other_user_cannot_delete(self, as_user, make_user, make_cluster):
        cluster = make_cluster(make_user())
        assert as_user(make_user()).delete(f"/api/clusters/{cluster.id}").status_code == 403


class TestWakeCluster:
    @pytest.fixture
    def fake_wol(self, monkeypatch):
        fail: set[str] = set()

        def _dispatch(agent, mac_address, broadcast_address="", port=9):
            return agent.hostname not in fail

        monkeypatch.setattr(agent_service, "dispatch_wol", _dispatch)
        return fail

    def test_partial_success(
        self, as_user, make_user, make_cluster, make_device, make_agent, fake_wol
    ):
        me = make_user()
        cluster = make_cluster(me, name="Rack")
        good = make_agent(hostname="good", cluster=cluster)
        bad = make_agent(hostname="bad", cluster=cluster)
        fake_wol.add("bad")
        make_device(me, cluster=cluster, agents=[good])
        make_device(me, cluster=cluster, agents=[bad])

        response = as_user(me).post(f"/api/clusters/{cluster.id}/wake")
        assert response.status_code == 202, response.text
        assert "1 device(s)" in response.json()["message"]
        assert "1 device(s) had no successful" in response.json()["message"]

    def test_empty_cluster(self, as_user, make_user, make_cluster, fake_wol):
        me = make_user()
        cluster = make_cluster(me)
        assert as_user(me).post(f"/api/clusters/{cluster.id}/wake").status_code == 422

    def test_total_failure(
        self, as_user, make_user, make_cluster, make_device, make_agent, fake_wol
    ):
        me = make_user()
        cluster = make_cluster(me)
        make_device(
            me, cluster=cluster, agents=[make_agent(cluster=cluster, status=AgentStatus.OFFLINE)]
        )
        assert as_user(me).post(f"/api/clusters/{cluster.id}/wake").status_code == 503

    def test_viewer_cannot_wake(self, as_user, make_user, make_cluster, fake_wol):
        cluster = make_cluster(make_user())
        response = as_user(make_user(UserRole.VIEWER)).post(f"/api/clusters/{cluster.id}/wake")
        assert response.status_code == 403


class TestDiscoverNetwork:
    def test_merges_and_sorts_results(
        self, as_user, make_user, make_cluster, make_agent, monkeypatch
    ):
        me = make_user()
        cluster = make_cluster(me)
        make_agent(hostname="a1", cluster=cluster)
        make_agent(hostname="a2", cluster=cluster)
        make_agent(hostname="off", cluster=cluster, status=AgentStatus.OFFLINE)

        results = {
            "a1": [
                {"ip": "192.168.1.20", "mac": "AA:AA:AA:AA:AA:01", "online": False},
                {"ip": "192.168.1.10", "mac": "AA:AA:AA:AA:AA:02", "online": True},
                {"ip": "", "mac": ""},  # ignored
            ],
            "a2": [
                # duplicate of a1's entry, different case -> merged
                {"ip": "192.168.1.10", "mac": "aa:aa:aa:aa:aa:02", "online": True},
            ],
        }
        called = []

        def _discover(agent):
            called.append(agent.hostname)
            return {"devices": results[agent.hostname]}

        monkeypatch.setattr(agent_service, "discover_network", _discover)

        response = as_user(me).post(f"/api/clusters/{cluster.id}/discover-network")
        assert response.status_code == 200, response.text
        body = response.json()
        assert sorted(called) == ["a1", "a2"]
        assert body["agent_count"] == 2
        assert body["count"] == 2
        # online devices come first
        assert [d["ip"] for d in body["devices"]] == ["192.168.1.10", "192.168.1.20"]

    def test_no_online_agents(self, as_user, make_user, make_cluster, make_agent):
        me = make_user()
        cluster = make_cluster(me)
        make_agent(cluster=cluster, status=AgentStatus.OFFLINE)
        response = as_user(me).post(f"/api/clusters/{cluster.id}/discover-network")
        assert response.status_code == 422
