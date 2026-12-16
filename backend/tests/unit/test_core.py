import datetime as dt
import tomllib
from pathlib import Path

import jwt

from powerbeacon.core import config, security, settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


class TestAppVersion:
    def test_version_matches_pyproject(self):
        with open(BACKEND_DIR / "pyproject.toml", "rb") as f:
            expected = tomllib.load(f)["project"]["version"]
        assert settings.app_version == expected

    def test_missing_pyproject_falls_back_instead_of_crashing(self, monkeypatch, tmp_path):
        # Regression test for the 1.0.8 release, where the Docker image did not ship
        # pyproject.toml and the app crashed on import.
        fake_module = tmp_path / "powerbeacon" / "core" / "config.py"
        fake_module.parent.mkdir(parents=True)
        fake_module.touch()
        monkeypatch.setattr(config, "__file__", str(fake_module))
        assert config._read_app_version() == "unknown"

    def test_malformed_pyproject_falls_back(self, monkeypatch, tmp_path):
        (tmp_path / "pyproject.toml").write_text("[project]\nname = 'x'\n")  # no version
        fake_module = tmp_path / "powerbeacon" / "core" / "config.py"
        fake_module.parent.mkdir(parents=True)
        fake_module.touch()
        monkeypatch.setattr(config, "__file__", str(fake_module))
        assert config._read_app_version() == "unknown"


class TestSecurity:
    def test_password_hash_roundtrip(self):
        hashed = security.get_password_hash("hunter2-hunter2")
        assert hashed != "hunter2-hunter2"
        assert security.verify_password("hunter2-hunter2", hashed)[0] is True
        assert security.verify_password("wrong", hashed)[0] is False

    def test_access_token_contents(self):
        token = security.create_access_token("user-123", expires_delta=dt.timedelta(minutes=5))
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[security.ALGORITHM])
        assert payload["sub"] == "user-123"
        remaining = payload["exp"] - dt.datetime.now(dt.UTC).timestamp()
        assert 0 < remaining <= 300
