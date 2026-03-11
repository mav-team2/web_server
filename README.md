# Web Server

FastAPI service for player join and leave flows, QR generation, status checks, and Redis-backed coordination with the game server.

## Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run

```bash
. .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Test

Test dependencies are separated from runtime dependencies.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pytest
```

What the test suite verifies:

- `/api/join` creates `session:*`, `avatar:*`, and `ws_token:*` Redis records and publishes a join event
- `/api/leave` removes player state and publishes a leave event
- `/api/status` reports player count and upstream game-server health
- `/api/qr` returns a valid PNG response

These tests use `fakeredis` and a fake HTTP client, so they do not require a live Redis or game server.

## CI

GitHub Actions runs the same command in `web_server/.github/workflows/ci.yml`:

```bash
python -m pytest
```
