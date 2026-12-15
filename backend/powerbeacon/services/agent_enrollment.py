"""Agent enrollment key management.

New agents must present the enrollment key to register with the backend. The key is
generated on first use and stored in the service config table, unless it is pinned with
the AGENT_ENROLLMENT_KEY environment variable.
"""

import secrets

from sqlmodel import Session

from powerbeacon.core import settings
from powerbeacon.crud.config_crud import create_or_update_service_settings, get_service_settings
from powerbeacon.models.service_config import ServiceConfigCreate

ENROLLMENT_SERVICE_NAME = "agent_enrollment"


class EnrollmentKeyManagedByEnvError(Exception):
    """Raised when trying to rotate a key that is pinned by the environment."""


def is_managed_by_env() -> bool:
    return bool(settings.agent_enrollment_key)


def _generate_key() -> str:
    return secrets.token_urlsafe(32)


def _store_key(session: Session, key: str) -> None:
    create_or_update_service_settings(
        session,
        ServiceConfigCreate(service_name=ENROLLMENT_SERVICE_NAME, config_data={"key": key}),
    )


def get_enrollment_key(session: Session) -> str:
    """Return the current enrollment key, generating and storing one if none exists."""
    if settings.agent_enrollment_key:
        return settings.agent_enrollment_key

    row = get_service_settings(session, ENROLLMENT_SERVICE_NAME)
    key = (row.config_data or {}).get("key") if row else None
    if key:
        return key

    key = _generate_key()
    _store_key(session, key)
    return key


def rotate_enrollment_key(session: Session) -> str:
    """Replace the stored enrollment key with a new one."""
    if is_managed_by_env():
        raise EnrollmentKeyManagedByEnvError
    key = _generate_key()
    _store_key(session, key)
    return key


def verify_enrollment_key(session: Session, candidate: str | None) -> bool:
    if not candidate:
        return False
    return secrets.compare_digest(candidate.encode(), get_enrollment_key(session).encode())
