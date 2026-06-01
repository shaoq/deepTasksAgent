## Context

The service is a local FastAPI application with an existing console entrypoint (`deeptasks`) and an application factory (`deeptasks.api.app:create_app`). The entrypoint currently starts Uvicorn with hard-coded host, port, and reload values, while `ServiceSettings` already defines `host`, `port`, and `debug`. The project also uses module-level loggers in several services, but logging is not configured consistently at startup.

This change should make local startup repeatable and easier to debug without changing API behavior or adding runtime dependencies.

## Goals / Non-Goals

**Goals:**

- Provide a single project-level startup script for local development.
- Make startup behavior read from the existing settings model and environment variables.
- Initialize consistent logs before service startup work begins.
- Log enough startup context to diagnose configuration, binding, and database initialization issues.
- Document the supported local startup path and health-check verification.

**Non-Goals:**

- Introduce production process management, daemonization, or container orchestration.
- Replace Uvicorn or FastAPI.
- Add structured JSON logging or external observability backends.
- Refactor all existing business logs.
- Change public API routes or response contracts.

## Decisions

### Use a shell script as the local operational entrypoint

Add `scripts/start.sh` as the documented local command. The script should locate the repository root, set conservative defaults only when environment variables are absent, print a short startup summary, and execute the Python entrypoint.

Alternative considered: only document `deeptasks` or `uvicorn` directly. That keeps fewer files, but it does not give the project a place to centralize local startup checks and readable preflight output.

### Keep `deeptasks` as the Python service entrypoint

The shell script should delegate to `deeptasks` or `python -m uvicorn` through the existing package entrypoint instead of duplicating app import paths and Uvicorn arguments. The Python `main()` function should be the source of truth for translating settings into Uvicorn runtime options.

Alternative considered: put all Uvicorn flags in the shell script. That would make local startup work, but it would leave the installed console script and the shell script with divergent behavior.

### Configure logging with the standard library

Create a small logging initializer under `deeptasks.observability` and call it from the service entrypoint before Uvicorn starts. The formatter should include timestamp, level, logger name, and message. Debug mode should raise the application log level to `DEBUG`; otherwise it should default to `INFO`.

Alternative considered: introduce structured logging or a third-party logger. That is unnecessary for the current local service scope and would add dependency and configuration surface.

### Log lifecycle milestones in the app layer

The application lifecycle should emit logs for startup begin, database initialization success/failure, and shutdown. Failures during startup should use exception logging so tracebacks remain available.

Alternative considered: only rely on Uvicorn logs. Uvicorn shows server lifecycle and request logs, but it does not explain application-specific initialization details like database bootstrap.

### Reuse existing settings and avoid new config files

The change should use current `DEEPTASKS_*` environment variables and `.env` support. If reload needs explicit control beyond debug mode, add a small setting rather than introducing a separate config mechanism.

Alternative considered: introduce a dedicated script config file. That would be more flexible, but it is unnecessary while the existing settings model already covers the needed startup inputs.

## Risks / Trade-offs

- Duplicate logging handlers can cause repeated log lines if tests or reload paths configure logging more than once → make the initializer idempotent.
- Uvicorn reload can start more than one process and repeat startup logs → keep startup logs concise and expected under reload mode.
- Shell scripts are POSIX-oriented and may not be native on Windows → this project is currently local Python tooling; document the underlying `deeptasks` command as the fallback.
- Logging database paths can reveal local filesystem details → log the configured target, but never log secrets or resolved secret values.

## Migration Plan

1. Add the startup script and make it executable.
2. Add logging initialization and wire it into the existing Python entrypoint.
3. Update application lifecycle logs and configuration usage.
4. Add tests for configuration-driven startup and logging setup.
5. Update README startup instructions.

Rollback is straightforward: users can continue invoking the existing Python entrypoint directly, and the script can be removed without database or API migration.

## Open Questions

None for the proposed local development scope.
