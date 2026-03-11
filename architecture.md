# Web Server Architecture

## Runtime Role

`web_server/` is the HTTP and coordination layer between player onboarding and the real-time C++ game server.

## Main Components

- `web_server/app/main.py`
  - creates the FastAPI app
  - initializes shared Redis and `aiohttp` clients in lifespan
  - starts the background `ws:log` subscriber
- `web_server/app/routes/join.py`
  - creates session, avatar, and one-time WS token records atomically
  - publishes `gs:player_join`
- `web_server/app/routes/leave.py`
  - removes session state and publishes `gs:player_leave`
- `web_server/app/routes/status.py`
  - reads `stats:player_count` and checks the C++ game server health endpoint
- `web_server/app/routes/qr.py`
  - generates the join QR image from `base_url`
- `web_server/app/services/session.py`
  - centralizes session id, token, existence, and delete helpers

## External Dependencies

- Redis is the shared state store and event bus.
- The C++ game server consumes `gs:player_join` and `gs:player_leave` and publishes `ws:log`.
- Nginx and deployment wiring live outside this project and should be treated as external infrastructure.

## Design Constraints

- Redis key names and value shapes are part of the contract with `game_engine/`.
- Pub/Sub payloads are JSON, even though the game transport is protobuf over WebSocket.
- The service should stay stateless outside Redis and request-scoped context.
- Health and status endpoints may aggregate upstream service state but should not own simulation logic.

## Verification Focus

- For route changes, verify schema, Redis behavior, and published event shape together.
- For lifespan changes, verify startup and shutdown behavior around Redis and background tasks.
- For settings changes, keep environment variable compatibility with `docker-compose.yaml`.
