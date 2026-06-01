# deepTasksAgent

Local AI task orchestration service.

## Installation

```bash
pip install -e .
```

## Starting the Service

### Using the startup script (recommended)

```bash
./scripts/start.sh
```

### Using the CLI

```bash
# Start the FastAPI service
deeptasks serve

# Or with custom host/port
deeptasks serve --host 0.0.0.0 --port 9000

# Legacy: bare deeptasks still starts the service
deeptasks
```

## Task Flow CLI

The `deeptasks` command provides workflow-oriented task operations:

```bash
# Create a plan from a goal
deeptasks plan "Build a REST API with user authentication"

# Plan and execute (requires --execute flag)
deeptasks do "Refactor the database layer" --execute

# Dry run (show plan without executing)
deeptasks do "Migrate to PostgreSQL" --dry-run

# Continue an existing run
deeptasks continue <run-id>
deeptasks continue --latest

# View status (plans, runs, pending actions)
deeptasks status
deeptasks status <plan-or-run-id>
deeptasks status --plans
deeptasks status --runs
deeptasks status --actions

# Approve or deny pending work
deeptasks approve <id>
deeptasks deny <id> --reason "Needs revision"

# Retry a failed run
deeptasks retry <run-id>

# Cancel a run
deeptasks cancel <run-id>

# Check runtime configuration
deeptasks config check
deeptasks config providers
```

All commands support `--json` for machine-readable output:

```bash
deeptasks status --json
deeptasks plan "Build a CLI tool" --json
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DEEPTASKS_HOST` | `127.0.0.1` | Service bind host |
| `DEEPTASKS_PORT` | `8000` | Service bind port |
| `DEEPTASKS_DEBUG` | `false` | Enable debug logging and auto-reload |
| `DEEPTASKS_DB_URL` | `sqlite+aiosqlite:///./deeptasks.db` | Database connection URL |

Variables can also be set in a `.env` file at the project root.

Example — run on a different port with debug enabled:

```bash
DEEPTASKS_PORT=9000 DEEPTASKS_DEBUG=true ./scripts/start.sh
```

## Health Check

Verify the running service:

```bash
curl http://127.0.0.1:8000/health
```

Expected response:

```json
{"status": "ok", "version": "0.1.0", "service": "deeptasks-agent"}
```
