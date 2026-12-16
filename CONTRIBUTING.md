# Contributing to PowerBeacon

First off, thank you for considering contributing to PowerBeacon! It's people like you that make PowerBeacon such a great tool.

## Architecture Overview
PowerBeacon uses a centralized backend as the control plane and a Go agent as the execution plane. 
- **Frontend:** React application (`frontend/`)
- **Backend:** Python FastAPI application (`backend/`)
- **Agent:** Go application for Wake-on-LAN dispatch (`agent/`)
- **Docs:** Zensical (`docs/`)

Please review `ARCHITECTURE.md` and `IMPLEMENTATION.md` for detailed context before making architectural changes.

## Local Development Setup

### Prerequisites
- Python 3.12+
- Node.js (v18+)
- Go (1.26+)
- Docker & Docker Compose

### Getting Started

#### 1. Full Stack via Docker (Recommended for quick testing)
```bash
docker compose -f docker-compose.dev.yml up -d
```

#### 2. Frontend Development
```bash
cd frontend
npm install
npm run dev
```

#### 3. Backend Development
```bash
cd backend
uv sync
uv run fastapi dev main.py
```

#### 4. Agent Development
```bash
cd agent
make deps
make local # or make build
make run
```

## Testing

CI (`.github/workflows/tests.yml`) runs everything below on every pull request and push to `main`. The release workflows call the same suite and **will not publish any image unless it passes**.

### Backend

```bash
cd backend
uv sync
uv run pytest            # add --cov for a coverage report
```

Tests run against a real PostgreSQL 16 so Alembic migrations are exercised too. By default a throwaway database container is started automatically (Docker required). To use an existing database instead, set `TEST_DB_URL` (its tables are emptied between tests, so never point it at real data).

- `tests/api/`: HTTP tests for every router, including role and ownership rules.
- `tests/unit/`: services and helpers. Calls to agents are mocked with `respx`, and GitHub calls are always mocked.
- Known bugs are marked `@pytest.mark.xfail(strict=True, reason=...)`. Once one is fixed, its test starts failing until you remove the marker.

### Frontend

```bash
cd frontend
npm test                 # Vitest; npm run test:watch while developing
npm run lint && npm run check && npm run build
```

Tests sit next to the code they cover (`*.test.ts(x)`) and use Testing Library. Known bugs use `it.fails(...)`.

### Agent

```bash
cd agent
go vet ./... && go test ./...
```

### Docker image

Always test the production image before tagging a release. The dev setup does not catch packaging mistakes, such as a file missing from the image.

```bash
scripts/smoke-test.sh
```

This builds the root `Dockerfile`, starts it next to a throwaway PostgreSQL 16, and checks `/health`, database migrations, the frontend, the agent install script, that the reported version matches `backend/pyproject.toml`, and that no tracebacks appear in the logs. To test an already published image: `IMAGE=kotsiossp97/powerbeacon:1.0.8 scripts/smoke-test.sh`.

## Pull Request Process

1. **Fork the repository** and create your branch from `main`.
2. **Make your changes**, ensuring you keep changes minimal and localized. Avoid broad refactors unless explicitly discussed in an issue.
3. **Run checks and tests** for the components you modified:
   - Frontend: `npm run lint` and `npm test`
   - Backend: `uv run ruff check --fix`, `uv run ruff format` and `uv run pytest`
   - Agent: `make test`
   - Before a release: `scripts/smoke-test.sh`
4. **Ensure your code matches the existing style** in each subproject.
5. **Issue a Pull Request** using the provided template and link any relevant issues.

## Code Conventions
- **Frontend:** Use `react-router` package imports. Alias `@/*` maps to `frontend/src/*`. Use centralized API helpers.
- **Backend:** Keep routes under `/api` and follow the router-per-domain structure in `backend/powerbeacon/routes/`.
- **Agent:** Keep token-protected `/wol` behavior and heartbeat/registration lifecycle intact.