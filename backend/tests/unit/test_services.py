import datetime as dt
import uuid
from types import SimpleNamespace

import httpx
import pytest
import respx
from sqlmodel import Session

from powerbeacon.models.agents import AgentStatus
from powerbeacon.models.devices import Device
from powerbeacon.services import app_metadata
from powerbeacon.services.agent_service import AgentService
from powerbeacon.services.device_reachability_service import DeviceReachabilityService
from powerbeacon.services.wake_service import WakeService


def fake_agent(hostname="agent", ip="10.0.0.5", port=18080, token="tok", status=AgentStatus.ONLINE):
    return SimpleNamespace(hostname=hostname, ip=ip, port=port, token=token, status=status)


# --------------------------------------------------------------------------- #
# WakeService
# --------------------------------------------------------------------------- #


class TestBroadcastAddress:
    @pytest.mark.parametrize(
        ("ip", "expected"),
        [
            ("192.168.1.42", "192.168.1.255"),
            ("10.0.0.1", "10.0.0.255"),
            (None, "255.255.255.255"),
            ("", "255.255.255.255"),
            ("fe80::1", "255.255.255.255"),
        ],
    )
    def test_broadcast(self, ip, expected):
        assert WakeService.get_broadcast_address(SimpleNamespace(ip_address=ip)) == expected


# --------------------------------------------------------------------------- #
# AgentService (HTTP calls to agents, mocked with respx)
# --------------------------------------------------------------------------- #


class TestAgentService:
    service = AgentService(timeout_sec=1)
    agent = fake_agent()

    @respx.mock
    def test_dispatch_wol_success(self):
        route = respx.post("http://10.0.0.5:18080/wol").mock(return_value=httpx.Response(200))
        assert self.service.dispatch_wol(self.agent, "AA:BB:CC:DD:EE:FF", "10.0.0.255") is True

        request = route.calls.last.request
        assert request.headers["Authorization"] == "Bearer tok"
        assert request.read() == b'{"mac":"AA:BB:CC:DD:EE:FF","broadcast":"10.0.0.255","port":9}'

    @respx.mock
    def test_dispatch_wol_http_error(self):
        respx.post("http://10.0.0.5:18080/wol").mock(return_value=httpx.Response(500))
        assert self.service.dispatch_wol(self.agent, "AA:BB:CC:DD:EE:FF") is False

    @respx.mock
    def test_dispatch_wol_unreachable(self):
        respx.post("http://10.0.0.5:18080/wol").mock(side_effect=httpx.ConnectError("down"))
        assert self.service.dispatch_wol(self.agent, "AA:BB:CC:DD:EE:FF") is False

    @respx.mock
    def test_probe_device_sends_ip_when_known(self):
        route = respx.post("http://10.0.0.5:18080/reachability").mock(
            return_value=httpx.Response(200, json={"online": True, "resolved_ip": "10.0.0.9"})
        )
        result = self.service.probe_device(self.agent, "AA", "10.0.0.9")
        assert result == {"online": True, "resolved_ip": "10.0.0.9"}
        assert b'"ip":"10.0.0.9"' in route.calls.last.request.read()

    @respx.mock
    def test_probe_device_failure_reports_offline(self):
        respx.post("http://10.0.0.5:18080/reachability").mock(side_effect=httpx.ReadTimeout("slow"))
        assert self.service.probe_device(self.agent, "AA")["online"] is False

    @respx.mock
    def test_probe_device_invalid_json_reports_offline(self):
        respx.post("http://10.0.0.5:18080/reachability").mock(
            return_value=httpx.Response(200, content=b"not json")
        )
        assert self.service.probe_device(self.agent, "AA")["online"] is False

    @respx.mock
    def test_discover_network(self):
        respx.post("http://10.0.0.5:18080/discover").mock(
            return_value=httpx.Response(200, json={"devices": [{"ip": "10.0.0.7"}]})
        )
        assert self.service.discover_network(self.agent)["devices"] == [{"ip": "10.0.0.7"}]

    @respx.mock
    def test_discover_network_failure_returns_empty(self):
        respx.post("http://10.0.0.5:18080/discover").mock(return_value=httpx.Response(401))
        assert self.service.discover_network(self.agent)["devices"] == []

    @respx.mock
    def test_check_agent_health(self):
        respx.get("http://10.0.0.5:18080/health").mock(
            return_value=httpx.Response(200, json={"status": "ok"})
        )
        assert self.service.check_agent_health(self.agent) == {"status": "ok"}
        respx.get("http://10.0.0.5:18080/health").mock(side_effect=httpx.ConnectError("x"))
        assert self.service.check_agent_health(self.agent)["status"] == "error"


# --------------------------------------------------------------------------- #
# DeviceReachabilityService.poll_once (uses the real test database)
# --------------------------------------------------------------------------- #


class TestReachabilityPolling:
    @pytest.fixture
    def probes(self, monkeypatch):
        """Map of agent hostname -> probe result; records calls."""
        from powerbeacon.services import device_reachability_service as module

        results: dict[str, dict] = {}
        calls: list[str] = []

        def _probe(agent, mac_address, ip_address=None):
            calls.append(agent.hostname)
            return results.get(agent.hostname, {"online": False})

        monkeypatch.setattr(module.agent_service, "probe_device", _probe)
        return results, calls

    def _reload(self, session: Session, device_id: uuid.UUID) -> Device:
        session.expire_all()
        return session.get(Device, device_id)

    def test_device_online_through_first_responding_agent(
        self, session, make_user, make_device, make_agent, probes
    ):
        results, calls = probes
        results["a"] = {"online": True}
        results["b"] = {"online": True}
        device = make_device(
            make_user(), agents=[make_agent(hostname="b"), make_agent(hostname="a")]
        )

        DeviceReachabilityService().poll_once()

        device = self._reload(session, device.id)
        assert device.is_online is True
        assert device.last_online_at is not None
        assert device.last_reachability_check_at is not None
        assert calls == ["a"]  # sorted by hostname, stops after first success

    def test_offline_agents_are_skipped(self, session, make_user, make_device, make_agent, probes):
        _, calls = probes
        device = make_device(
            make_user(), agents=[make_agent(status=AgentStatus.OFFLINE)], is_online=True
        )
        DeviceReachabilityService().poll_once()
        assert calls == []
        assert self._reload(session, device.id).is_online is False

    def test_resolved_ip_is_saved_when_enabled(
        self, session, make_user, make_device, make_agent, probes
    ):
        results, _ = probes
        results["a"] = {"online": True, "resolved_ip": "192.168.1.99"}
        device = make_device(make_user(), agents=[make_agent(hostname="a")])

        DeviceReachabilityService().poll_once()
        assert self._reload(session, device.id).ip_address == "192.168.1.99"

    def test_resolved_ip_is_ignored_when_disabled(
        self, session, make_user, make_device, make_agent, probes
    ):
        results, _ = probes
        results["a"] = {"online": True, "resolved_ip": "192.168.1.99"}
        device = make_device(make_user(), agents=[make_agent(hostname="a")])

        service = DeviceReachabilityService()
        service.update_resolved_ip = False
        service.poll_once()
        assert self._reload(session, device.id).ip_address == "192.168.1.20"

    def test_clear_online_status(self, session, make_user, make_device):
        device = make_device(make_user(), is_online=True)
        DeviceReachabilityService().clear_online_status()
        assert self._reload(session, device.id).is_online is False

    def test_fetch_config_reads_seeded_row(self):
        service = DeviceReachabilityService(interval_seconds=5)
        service.enabled = False
        service.fetch_config()
        assert (service.enabled, service.interval_seconds, service.update_resolved_ip) == (
            True,
            60,
            True,
        )


# --------------------------------------------------------------------------- #
# app_metadata (GitHub release check)
# --------------------------------------------------------------------------- #


class TestVersionComparison:
    @pytest.mark.parametrize(
        ("current", "latest", "newer"),
        [
            ("1.0.8", "v1.0.9", True),
            ("1.0.8", "v1.0.8", False),
            ("1.0.8", "1.0.10", True),  # numeric, not lexicographic
            ("1.0.10", "1.0.9", False),
            ("1.0", "1.0.1", True),
            ("1.0.8", None, False),
            ("1.0.8", "", False),
            ("unknown", "v1.0.0", True),
            ("1.1.0-beta", "1.1.0", False),
        ],
    )
    def test_is_newer_version(self, current, latest, newer):
        assert app_metadata._is_newer_version(current, latest) is newer


class TestAppMetadataCache:
    def test_result_is_cached(self, monkeypatch):
        calls = []

        def _fetch(url):
            calls.append(url)
            return {"tag_name": "v1.0.0"} if "releases" in url else []

        monkeypatch.setattr(app_metadata, "_fetch_json", _fetch)
        first = app_metadata.get_app_metadata()
        second = app_metadata.get_app_metadata()
        assert first is second
        assert len(calls) == 2  # one release + one contributors call

    def test_serves_stale_cache_when_github_fails(self, monkeypatch):
        monkeypatch.setattr(
            app_metadata,
            "_fetch_json",
            lambda url: {"tag_name": "v5.0.0"} if "releases" in url else [],
        )
        fresh = app_metadata.get_app_metadata()

        # expire the cache and break the network
        app_metadata._cache.expires_at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)

        def _down(url):
            raise app_metadata.URLError("offline")

        monkeypatch.setattr(app_metadata, "_fetch_json", _down)
        assert app_metadata.get_app_metadata().latest_version == fresh.latest_version == "v5.0.0"

    def test_missing_release_is_not_an_error(self, monkeypatch):
        def _fetch(url):
            if "releases" in url:
                raise app_metadata.HTTPError(url, 404, "Not Found", {}, None)
            return []

        monkeypatch.setattr(app_metadata, "_fetch_json", _fetch)
        metadata = app_metadata.get_app_metadata()
        assert metadata.latest_version is None
        assert metadata.update_available is False
