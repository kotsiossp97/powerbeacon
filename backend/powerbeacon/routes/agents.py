"""Agent management API routes."""

import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Header, HTTPException, status
from sqlalchemy.orm import selectinload
from sqlmodel import func, select

from powerbeacon.core.deps import CurrentUser, SessionDep
from powerbeacon.crud import agent_crud
from powerbeacon.models.agents import (
    Agent,
    AgentHeartbeat,
    AgentPublic,
    AgentRegistration,
    AgentRegistrationResponse,
    AgentsPublic,
    AgentStatus,
)
from powerbeacon.models.clusters import Cluster
from powerbeacon.models.generic import Message
from powerbeacon.services.agent_enrollment import verify_enrollment_key
from powerbeacon.services.inventory_service import can_manage_owned_resource, serialize_agent

router = APIRouter(prefix="/agents", tags=["Agents"])


def _get_agent_with_relationships(session: SessionDep, agent_id: uuid.UUID) -> Agent | None:
    statement = (
        select(Agent)
        .where(Agent.id == agent_id)
        .options(
            selectinload(Agent.cluster).selectinload(Cluster.owner),
            selectinload(Agent.devices),
        )
    )
    return session.exec(statement).first()


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization[7:] or None


@router.post(
    "/register",
    response_model=AgentRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_agent(
    agent_in: AgentRegistration,
    session: SessionDep,
    authorization: str | None = Header(None),
    x_enrollment_key: str | None = Header(None),
):
    """
    Register an agent, or refresh the registration of a known one.

    An agent that already holds a valid token sends it as a Bearer token and keeps it.
    Otherwise the request must carry the enrollment key in the X-Enrollment-Key header.
    Enrolling with a hostname that is already registered takes over that agent record
    (keeping its device links) and issues a new token, so tokens are never handed out
    to unauthenticated callers.
    """
    token = _bearer_token(authorization)
    agent = agent_crud.get_agent_by_token(session=session, token=token) if token else None

    if agent is None:
        if not verify_enrollment_key(session, x_enrollment_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid agent enrollment key is required to register",
            )

        agent = agent_crud.get_agent_by_hostname(session=session, hostname=agent_in.hostname)
        if agent is None:
            agent, new_token = agent_crud.create_agent(session=session, agent_create=agent_in)
            return AgentRegistrationResponse(agent_id=str(agent.id), token=new_token)

        agent.token = agent_crud.generate_agent_token()

    agent.hostname = agent_in.hostname
    agent.ip = agent_in.ip
    agent.port = agent_in.port
    agent.os = agent_in.os
    agent.version = agent_in.version
    agent.status = AgentStatus.ONLINE
    agent.last_seen = datetime.now(UTC)
    session.add(agent)
    session.commit()
    session.refresh(agent)

    return AgentRegistrationResponse(agent_id=str(agent.id), token=agent.token)


@router.post("/heartbeat", status_code=status.HTTP_204_NO_CONTENT)
async def agent_heartbeat(
    heartbeat: AgentHeartbeat,
    session: SessionDep,
    authorization: str = Header(None),
):
    """
    Receive heartbeat from an agent.

    Agents should send heartbeats every 30 seconds to indicate they are still online.
    """
    token = _bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authorization header",
        )

    try:
        agent_id = uuid.UUID(heartbeat.agent_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid agent ID format",
        )

    agent = agent_crud.get_agent_by_id(session=session, agent_id=agent_id)

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    if not secrets.compare_digest(agent.token.encode(), token.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid agent token",
        )

    # Update heartbeat
    agent_crud.update_agent_heartbeat(session=session, agent=agent)


@router.get("", response_model=AgentsPublic)
async def list_agents(
    current_user: CurrentUser,
    session: SessionDep,
    skip: int = 0,
    limit: int = 100,
):
    """
    List all registered agents.

    Requires any authenticated user except viewers.
    """
    if current_user.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )

    # Check for offline agents
    agent_crud.check_offline_agents(session=session)

    count_stmt = select(func.count()).select_from(Agent)
    count = session.exec(count_stmt).one()

    statement = (
        select(Agent)
        .options(
            selectinload(Agent.cluster).selectinload(Cluster.owner),
            selectinload(Agent.devices),
        )
        .offset(skip)
        .limit(limit)
    )
    agents = list(session.exec(statement).all())

    return AgentsPublic(agents=[serialize_agent(agent) for agent in agents], count=count)


@router.get("/{agent_id}", response_model=AgentPublic)
async def get_agent(
    agent_id: uuid.UUID,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Get details of a specific agent.

    Requires any authenticated user except viewers.
    """
    if current_user.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )

    agent = _get_agent_with_relationships(session, agent_id)

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    return serialize_agent(agent)


@router.delete("/{agent_id}")
async def delete_agent(
    agent_id: uuid.UUID,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Delete an agent.

    Requires admin, superuser, or ownership of the agent's assigned cluster.
    This only removes the agent from the database, it does not uninstall it from the host.
    """
    agent = _get_agent_with_relationships(session, agent_id)

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    owner_id = agent.cluster.owner_id if agent.cluster else None
    if not can_manage_owned_resource(current_user, owner_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this agent",
        )

    success = agent_crud.delete_agent(session=session, agent_id=agent_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    return Message(message="Agent deleted successfully")
