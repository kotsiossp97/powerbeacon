# Changelog

All notable changes to PowerBeacon are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The Go agent has its own changelog in [`agent/CHANGELOG.md`](agent/CHANGELOG.md).

## [Unreleased]

### Added

- Agent enrollment key. New agents must send the key (in the `X-Enrollment-Key` header) to register.
  PowerBeacon generates the key on first use, or you can pin it with the `AGENT_ENROLLMENT_KEY`
  environment variable on the server.
- `GET /api/config/agent-enrollment` returns the enrollment key to admins and superusers.
- `POST /api/config/agent-enrollment/rotate` lets superusers replace the key. Running agents keep
  working; agents that restart with the old key can no longer register.
- The Agents page and the onboarding wizard show the enrollment key and include it in the install
  commands. Superusers can rotate it from the Agents page.
- `--enrollment-key` option for `install-agent.sh` and `-EnrollmentKey` parameter for
  `install-agent.ps1`. On Linux the key is written to a root-only `/etc/powerbeacon-agent.env`
  instead of the systemd unit file.
- Dependabot updates for GitHub Actions.

### Changed

- **Breaking:** agents must be given the enrollment key. Agents that are already running keep
  working, but an agent that restarts without the key can no longer register. Update to agent
  1.1.0 and set `AGENT_ENROLLMENT_KEY`, or reinstall the agent with the command shown on the
  Agents page.
- Re-registering an agent now requires its current token or the enrollment key. Enrolling with a
  hostname that is already registered keeps the agent's record and device links but issues a new
  token.
- Node.js 26 in the Dockerfiles.

### Security

- Fixed agent token disclosure: `POST /api/agents/register` returned an existing agent's token to
  any caller who sent that agent's hostname. An attacker could then send heartbeats as that agent or
  point it at their own IP to receive wake and reachability requests.
- Agent heartbeat tokens are now compared in constant time.
- The enrollment key is never returned or modified through `/api/config/services`.

## [1.0.8] - 2026-12-01

### Added

- Progressive Web App support, so PowerBeacon can be installed to a home screen, plus new app
  icons ([#115]).
- Users can update their own account details, and the password change flow was improved ([#117]).

### Fixed

- Frontend Docker build on ARM, by building in a native Node stage ([#119]).

### Security

- Updated `dnspython` ([#116]).

## [1.0.7] - 2026-11-09

### Added

- Network discovery for clusters: an agent scans its LAN and suggests devices to add, filtering
  out unusable IPs ([#113]).
- Devices can be activated and deactivated.
- SQLite as an alternative to PostgreSQL, with updated documentation ([#112]).

### Changed

- Python 3.14 in the Dockerfiles and `.python-version`.

### Fixed

- `.python-version` is now bound in the Dockerfile so dependencies resolve correctly.
- Deprecated icons on the team docs page ([#98]).
- Small docs issues and Ruff formatting and linting issues in the backend ([#99]).

### Security

- Updated backend dependencies, including `pyjwt`, `mako`, `urllib3`, `certifi`, `joserfc` and
  `dnspython`, and frontend dependencies, including `hono`, `@hono/node-server`, `undici`,
  `body-parser` and `follow-redirects` ([#85]–[#111]).

## [1.0.6] - 2026-09-21

### Fixed

- Application version reporting ([#84]).

### Security

- Updated `anyio` in the backend, and `browserslist`, `nanoid`, `@babel/core` and
  `postcss-selector-parser` in the frontend ([#75]–[#83]).

## [1.0.5] - 2026-09-01

### Added

- Database connection check on startup ([#52]).

### Changed

- Updated FastAPI ([#52]).
- Updated `react-router` from 7 to 8 and `vite` to 8.1 ([#49], [#50]).

### Security

- Updated backend dependencies, including `cryptography`, `starlette`, `urllib3`,
  `python-multipart`, `joserfc` and `idna`, and frontend dependencies, including `hono`, `undici`,
  `qs`, `js-yaml`, `fast-uri` and `postcss` ([#42]–[#73]).

## [1.0.4] - 2026-07-10

### Added

- Device reachability: the backend periodically asks agents whether each device is online, shows
  the status in the UI, and can update a device's IP from the agent's result. The check can be
  configured or turned off in Settings ([#39]).

### Changed

- **Breaking:** agents must be updated to support device reachability. Re-run the install script
  on each agent host.

### Fixed

- Application version now matches the release ([#30]).

## [1.0.3] - 2026-04-27

### Added

- Docker image for the agent (`kotsiossp97/powerbeacon-agent`), with documentation ([#21]).

### Changed

- Updated frontend dependencies and the base Node image ([#22]).
- Updated backend Python dependencies ([#23]) and docs dependencies ([#25]).

### Fixed

- App metadata (version and update information) became unavailable when the GitHub API rate
  limit was hit ([#24]).

### Security

- Updated `pyjwt`, `hono`, `flatted` and other dependencies ([#14]–[#20], [#26]).

## [1.0.2] - 2026-03-26

### Added

- The Settings page shows version information and notifies you when an update is available ([#13]).

### Changed

- Reworked application versioning and metadata ([#13]).

### Removed

- The backend setting for the frontend URL, previously used for the OIDC login redirect.

### Fixed

- OIDC login redirect when running behind a reverse proxy ([#10]).

## [1.0.1] - 2026-03-20

### Added

- Linux ARM64 support ([#6]).
- OIDC can be configured from the UI ([#6]).
- Reverse proxy header handling (`X-Forwarded-Proto`, `X-Forwarded-For`) ([#12]).

### Changed

- Responsive onboarding and user management forms ([#11]).

## [1.0.0] - 2026-03-14

### Added

- First release of PowerBeacon, a self-hosted Wake-on-LAN orchestration platform with a FastAPI
  backend, a React frontend and Go agents that send magic packets on each LAN.
- Device management, and clusters that group devices and agents.
- Waking a single device, or every device in a cluster. A wake request goes out through every
  online agent associated with the device.
- Agent registration and heartbeat tracking, with install scripts for Linux, macOS and Windows.
- Local authentication and OIDC login, with superuser, admin, user and viewer roles.
- Onboarding wizard for first-time setup.
- A single Docker image that serves the frontend and backend, with Docker Compose files ([#3]).
- Project documentation site.
- Issue and pull request templates and contributing guidelines ([#1]).

[Unreleased]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.8...HEAD
[1.0.8]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.7...v1.0.8
[1.0.7]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.6...v1.0.7
[1.0.6]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.5...v1.0.6
[1.0.5]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.4...v1.0.5
[1.0.4]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/kotsiossp97/powerbeacon/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/kotsiossp97/powerbeacon/releases/tag/v1.0.0
[#1]: https://github.com/kotsiossp97/powerbeacon/pull/1
[#3]: https://github.com/kotsiossp97/powerbeacon/pull/3
[#6]: https://github.com/kotsiossp97/powerbeacon/pull/6
[#10]: https://github.com/kotsiossp97/powerbeacon/issues/10
[#11]: https://github.com/kotsiossp97/powerbeacon/pull/11
[#12]: https://github.com/kotsiossp97/powerbeacon/pull/12
[#13]: https://github.com/kotsiossp97/powerbeacon/pull/13
[#14]: https://github.com/kotsiossp97/powerbeacon/pull/14
[#20]: https://github.com/kotsiossp97/powerbeacon/pull/20
[#21]: https://github.com/kotsiossp97/powerbeacon/pull/21
[#22]: https://github.com/kotsiossp97/powerbeacon/pull/22
[#23]: https://github.com/kotsiossp97/powerbeacon/pull/23
[#24]: https://github.com/kotsiossp97/powerbeacon/pull/24
[#25]: https://github.com/kotsiossp97/powerbeacon/pull/25
[#26]: https://github.com/kotsiossp97/powerbeacon/pull/26
[#30]: https://github.com/kotsiossp97/powerbeacon/pull/30
[#39]: https://github.com/kotsiossp97/powerbeacon/pull/39
[#42]: https://github.com/kotsiossp97/powerbeacon/pull/42
[#49]: https://github.com/kotsiossp97/powerbeacon/pull/49
[#50]: https://github.com/kotsiossp97/powerbeacon/pull/50
[#52]: https://github.com/kotsiossp97/powerbeacon/pull/52
[#73]: https://github.com/kotsiossp97/powerbeacon/pull/73
[#75]: https://github.com/kotsiossp97/powerbeacon/pull/75
[#83]: https://github.com/kotsiossp97/powerbeacon/pull/83
[#84]: https://github.com/kotsiossp97/powerbeacon/pull/84
[#85]: https://github.com/kotsiossp97/powerbeacon/pull/85
[#98]: https://github.com/kotsiossp97/powerbeacon/pull/98
[#99]: https://github.com/kotsiossp97/powerbeacon/pull/99
[#111]: https://github.com/kotsiossp97/powerbeacon/pull/111
[#112]: https://github.com/kotsiossp97/powerbeacon/pull/112
[#113]: https://github.com/kotsiossp97/powerbeacon/pull/113
[#115]: https://github.com/kotsiossp97/powerbeacon/pull/115
[#116]: https://github.com/kotsiossp97/powerbeacon/pull/116
[#117]: https://github.com/kotsiossp97/powerbeacon/pull/117
[#119]: https://github.com/kotsiossp97/powerbeacon/pull/119
