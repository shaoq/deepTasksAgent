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

### Using the Python entrypoint directly

```bash
deeptasks
```

Or with the module form (used by `scripts/start.sh`):

```bash
python -m deeptasks.api.app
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
