## 1. Startup Script

- [ ] 1.1 Add `scripts/start.sh` that locates the repository root and starts the service through the Python entrypoint.
- [ ] 1.2 Make the script print the effective service address, debug mode, and selected database target before launch.
- [ ] 1.3 Ensure the script supports existing environment overrides such as `DEEPTASKS_HOST`, `DEEPTASKS_PORT`, and `DEEPTASKS_DEBUG`.

## 2. Configuration-Driven Entrypoint

- [ ] 2.1 Update `deeptasks.api.app.main` to read startup settings from `get_settings()`.
- [ ] 2.2 Replace hard-coded Uvicorn host, port, and reload behavior with settings-derived values.
- [ ] 2.3 Ensure application startup uses configured persistence settings where applicable.

## 3. Logging

- [ ] 3.1 Add an idempotent logging initializer under `deeptasks.observability`.
- [ ] 3.2 Configure log format to include timestamp, severity, logger name, and message.
- [ ] 3.3 Call logging initialization before Uvicorn startup.
- [ ] 3.4 Add lifecycle logs for startup begin, persistence initialization success/failure, shutdown begin, and persistence closure.

## 4. Documentation

- [ ] 4.1 Update `README.md` with local installation and startup instructions.
- [ ] 4.2 Document supported environment variables for host, port, debug mode, and database target.
- [ ] 4.3 Add a health-check command for verifying the running service.

## 5. Verification

- [ ] 5.1 Add or update unit tests covering configuration-driven Uvicorn startup arguments.
- [ ] 5.2 Add or update tests covering logging initialization idempotency and debug-level behavior.
- [ ] 5.3 Run the relevant test suite for config, app startup, and health endpoint behavior.
- [ ] 5.4 Run `openspec status --change add-startup-script-and-logging` and confirm the change remains apply-ready.
