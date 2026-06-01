## Why

The project can be started through the Python package entrypoint, but it lacks a project-level startup script and clear startup documentation. Startup logging is also not initialized consistently, which makes local troubleshooting harder when configuration, database bootstrap, or service binding fails.

## What Changes

- Add a local startup script that provides a single documented command for running the service.
- Configure the service entrypoint to use existing application settings for host, port, and debug behavior instead of hard-coded startup values.
- Add centralized logging initialization for startup, shutdown, and lifecycle diagnostics.
- Emit concise startup context in logs, including bind address, debug/reload mode, and database target.
- Update local startup documentation with environment variable examples and health-check verification.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `service-foundation`: Extend local service startup requirements to cover a documented startup script, configuration-driven startup behavior, and consistent startup logging.

## Impact

- Affected application entrypoint: `src/deeptasks/api/app.py`
- Affected configuration/logging area: `src/deeptasks/core/config.py`, `src/deeptasks/observability/`
- New operational script: `scripts/start.sh`
- Documentation update: `README.md`
- Tests: configuration and startup-entrypoint unit coverage, plus existing health endpoint verification
- No API contract changes and no new runtime dependency is expected.
