import tomllib
from pathlib import Path

from pydantic_settings import BaseSettings


def _read_app_version() -> str:
    pyproject_path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    with pyproject_path.open("rb") as pyproject_file:
        pyproject = tomllib.load(pyproject_file)

    return pyproject["project"]["version"]


class Settings(BaseSettings):
    # Version
    app_version: str = _read_app_version()

    # Database
    db_url: str = "postgresql+psycopg2://powerbeacon:changeMe@db:5432/powerbeacon"

    # Authentication
    jwt_secret: str = "your-secret-key-change-in-production"
    jwt_expiration_hours: int = 24

    # Agents must present this key to register. When unset, a key is generated
    # and stored in the database, and can be viewed or rotated from the UI.
    agent_enrollment_key: str | None = None

    # CORS
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:80",
        "http://localhost:8000",
    ]

    # Security
    password_min_length: int = 8

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
