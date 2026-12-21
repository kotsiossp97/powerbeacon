[![Docker Image CI/CD](https://github.com/kotsiossp97/powerbeacon/actions/workflows/docker-image.yml/badge.svg)](https://github.com/kotsiossp97/powerbeacon/actions/workflows/docker-image.yml)
[![Agent Docker Image CI/CD](https://github.com/kotsiossp97/powerbeacon/actions/workflows/agent-image.yml/badge.svg)](https://github.com/kotsiossp97/powerbeacon/actions/workflows/agent-image.yml)
[![Tests](https://github.com/kotsiossp97/powerbeacon/actions/workflows/tests.yml/badge.svg)](https://github.com/kotsiossp97/powerbeacon/actions/workflows/tests.yml)
[![Documentation](https://github.com/kotsiossp97/powerbeacon/actions/workflows/docs.yml/badge.svg)](https://github.com/kotsiossp97/powerbeacon/actions/workflows/docs.yml)
<br />
![Docker Pulls](https://img.shields.io/docker/pulls/kotsiossp97/powerbeacon?style=flat&logo=docker&label=Docker%20Pulls)
![Agent Docker Pulls](https://img.shields.io/docker/pulls/kotsiossp97/powerbeacon-agent?style=flat&logo=docker&label=Agent%20Docker%20Pulls)
![Docker Image Size](https://img.shields.io/docker/image-size/kotsiossp97/powerbeacon?logo=docker&label=Image%20Size)
![Agent Image Size](https://img.shields.io/docker/image-size/kotsiossp97/powerbeacon-agent?logo=docker&label=Agent%20Image%20Size)

<p align="center">
   <img src="https://raw.githubusercontent.com/kotsiossp97/powerbeacon/refs/heads/main/docs/docs/assets/banner-900x300.png" alt="PowerBeacon banner" width="760" />
</p>

# PowerBeacon

[GitHub Repository](https://github.com/kotsiossp97/powerbeacon) | [Report an Issue](https://github.com/kotsiossp97/powerbeacon/issues) | [Documentation](https://kotsiossp97.github.io/powerbeacon/)

**A Centralized Wake-on-LAN (WoL) Orchestration Platform**

PowerBeacon is a self-hosted Wake-on-LAN orchestration platform built around three layers: a FastAPI backend, a React frontend, and one or more Go agents that run close to the target LAN.

## Current domain model

- Clusters group related devices and agents.
- Devices belong to zero or one cluster.
- Devices can be associated with multiple agents.
- A wake request fans out through every associated online agent for the target device.
- Cluster detail pages allow waking one device or the whole cluster.

## Core capabilities

- Cluster management for organizing devices and agents
- Multi-agent Wake-on-LAN delivery for individual devices
- Cluster-level wake orchestration
- Agent registration, heartbeat tracking, and cluster visibility
- Local auth and OIDC authentication
- Responsive UI for devices, clusters, agents, users, and settings

## Architecture summary

```text
Frontend -> Backend API -> PowerBeacon Agent -> LAN broadcast -> Target device
```

The backend stays the control plane. It never sends magic packets directly; all WOL traffic is dispatched through registered agents.

## Quick start

### Docker Compose

```bash
docker compose up -d
```

### Development Compose

```bash
docker compose -f docker-compose.dev.yml up -d
```

### Local development

Backend:

```bash
cd backend
uv run fastapi run dev main.py
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Agent:

```bash
cd agent
make deps
make run
```

## Development note

The schema has been refactored directly for the current development phase. If you still have a database from the older single-agent device model, reset it before starting this version of the app.

## Agent container image

- Dedicated image: `kotsiossp97/powerbeacon-agent`
- Multi-architecture support: `linux/amd64` and `linux/arm64`
- Built and published by the dedicated GitHub Actions workflow in `.github/workflows/agent-image.yml`
- On tag pushes, the workflow builds the agent image only when there are changes under `agent/`

## Key API routes

- `POST /api/auth/login`
- `GET /api/devices` and `POST /api/devices/{id}/wake`
- `GET /api/clusters`, `GET /api/clusters/{id}`, and `POST /api/clusters/{id}/wake`
- `GET /api/agents`, `POST /api/agents/register`, and `POST /api/agents/heartbeat`

## Wake behavior

When a device is woken, PowerBeacon resolves every agent associated with that device and attempts dispatch through all online agents. This improves reliability when the same machine can be reached from multiple relay hosts or overlapping network segments.

## Documentation

- Interactive API docs: `http://localhost:8000/api/docs`
- Project docs: [PowerBeacon Documentation](https://kotsiossp97.github.io/powerbeacon/)

## License

MIT

---

<div align="center">
  <a href="https://outvote.lol/p/portfolio-konstantinos-online?ref=badge" target="_blank">
    <img src="https://outvote.lol/badge.svg?theme=dark" alt="Outvote" width="190" height="48" />
  </a>
  <a href="https://twelve.tools/portfolio-konstantinos-online-powerbeacon" target="_blank">
    <img src="https://twelve.tools/badge2-dark.svg" alt="Twelve Tools" width="190" height="48" />
  </a>
</div>
