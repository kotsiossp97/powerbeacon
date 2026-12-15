"""
Configuration API routes for OIDC and other settings.
"""

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from powerbeacon.core.deps import CurrentUser, SessionDep, get_current_active_superuser
from powerbeacon.crud.config_crud import (
    create_or_update_oidc_settings,
    create_or_update_service_settings,
    get_oidc_settings,
    get_service_settings,
)
from powerbeacon.models.config import OIDCSettingsCreate
from powerbeacon.models.service_config import ServiceConfigCreate, ServiceSettings
from powerbeacon.services.agent_enrollment import (
    ENROLLMENT_SERVICE_NAME,
    EnrollmentKeyManagedByEnvError,
    get_enrollment_key,
    is_managed_by_env,
    rotate_enrollment_key,
)
from powerbeacon.services.app_metadata import get_app_metadata
from powerbeacon.services.device_reachability_service import device_reachability_service
from powerbeacon.services.oidc import configure_oauth_client

router = APIRouter(prefix="/config", tags=["Configuration"])

# Service configs holding secrets: never served by, or writable through, /config/services.
PROTECTED_SERVICE_NAMES = {ENROLLMENT_SERVICE_NAME}


class AgentEnrollmentPublic(BaseModel):
    key: str
    managed_by_env: bool


class OIDCConfig(BaseModel):
    """OIDC configuration model."""

    enabled: bool
    server_metadata_url: str | None = None
    client_id: str | None = None
    client_secret: str | None = None


class OIDCConfigPublic(BaseModel):
    """Public OIDC configuration (without secret)."""

    enabled: bool
    server_metadata_url: str | None = None
    client_id: str | None = None


class ContributorPublic(BaseModel):
    login: str | None = None
    avatar_url: str | None = None
    html_url: str | None = None
    contributions: int = 0


class AppMetadataPublic(BaseModel):
    current_version: str
    latest_version: str | None = None
    update_available: bool
    release_url: str
    repo_url: str
    checked_at: datetime
    contributors: list[ContributorPublic]


@router.get("/oidc")
async def get_oidc_config(session: SessionDep) -> OIDCConfigPublic:
    """
    Get OIDC configuration (public - without secret).
    This endpoint is public to allow the frontend to determine auth mode.
    """
    settings = get_oidc_settings(session)

    if not settings:
        return OIDCConfigPublic(enabled=False)

    return OIDCConfigPublic(
        enabled=settings.enabled,
        server_metadata_url=settings.server_metadata_url if settings.enabled else None,
        client_id=settings.client_id if settings.enabled else None,
    )


@router.put("/oidc", dependencies=[Depends(get_current_active_superuser)])
async def update_oidc_config(config: OIDCConfig, session: SessionDep) -> dict:
    """Update OIDC configuration (superuser only)."""
    existing = get_oidc_settings(session)

    if config.enabled and (
        not config.server_metadata_url
        or not config.client_id
        or (not config.client_secret and not existing)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Server metadata URL, client ID, and client secret are required when enabling OIDC",
        )

    settings_in = OIDCSettingsCreate(
        enabled=config.enabled,
        server_metadata_url=config.server_metadata_url,
        client_id=config.client_id,
        client_secret=config.client_secret,
    )

    updated_settings = create_or_update_oidc_settings(session, settings_in)

    # Reconfigure OAuth client with updated settings
    configure_oauth_client()
    return {
        "message": "OIDC configuration updated successfully",
        "enabled": updated_settings.enabled,
    }


@router.get("/about")
async def get_about_config(current_user: CurrentUser) -> AppMetadataPublic:
    """Get application metadata for authenticated users."""
    _ = current_user
    return AppMetadataPublic.model_validate(asdict(get_app_metadata()))


@router.get("/services")
async def get_all_services_config(
    session: SessionDep, current_user: CurrentUser
) -> list[ServiceSettings]:
    """Get all service configurations for authenticated users."""
    _ = current_user
    all_services = get_service_settings(session)

    return [
        ServiceSettings.model_validate(service.model_dump())
        for service in all_services
        if service.service_name not in PROTECTED_SERVICE_NAMES
    ]


@router.get("/services/{service_name}")
async def get_service_config(
    service_name: str, session: SessionDep, current_user: CurrentUser
) -> ServiceSettings:
    """Get specific service configuration for authenticated users."""
    _ = current_user
    service = (
        get_service_settings(session, service_name)
        if service_name not in PROTECTED_SERVICE_NAMES
        else None
    )

    if not service:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service '{service_name}' configuration not found",
        )

    return ServiceSettings.model_validate(service.model_dump())


@router.put("/services", dependencies=[Depends(get_current_active_superuser)])
async def update_service_config(
    config: ServiceConfigCreate, session: SessionDep
) -> ServiceSettings:
    """Update specific service configuration (superuser only)."""
    if config.service_name in PROTECTED_SERVICE_NAMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Service '{config.service_name}' cannot be updated here",
        )
    updated_service = create_or_update_service_settings(session, config)

    match updated_service.service_name:
        case "device_reachability":
            await device_reachability_service.reload_runtime_config(session)

    return ServiceSettings.model_validate(updated_service.model_dump())


def _require_agent_manager(current_user: CurrentUser) -> None:
    if current_user.role not in ("admin", "superuser"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can view the agent enrollment key",
        )


@router.get("/agent-enrollment")
async def get_agent_enrollment(
    session: SessionDep, current_user: CurrentUser
) -> AgentEnrollmentPublic:
    """Get the key agents must present to register (admin or superuser)."""
    _require_agent_manager(current_user)
    return AgentEnrollmentPublic(
        key=get_enrollment_key(session), managed_by_env=is_managed_by_env()
    )


@router.post("/agent-enrollment/rotate", dependencies=[Depends(get_current_active_superuser)])
async def rotate_agent_enrollment(session: SessionDep) -> AgentEnrollmentPublic:
    """Replace the agent enrollment key (superuser only).

    Running agents keep working; agents that restart with the old key can no longer register.
    """
    try:
        key = rotate_enrollment_key(session)
    except EnrollmentKeyManagedByEnvError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The enrollment key is set by AGENT_ENROLLMENT_KEY and cannot be rotated here",
        )
    return AgentEnrollmentPublic(key=key, managed_by_env=False)
