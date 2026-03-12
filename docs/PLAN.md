# FastAPI Web Server — Development Plan

## 1. Scope

Build the `web_server/` service referenced in `docker-compose.yml`. Its responsibilities:

- **Session lifecycle** — create, validate, and expire player sessions
- **Avatar configuration** — store player display preferences
- **WebSocket token issuance** — one-time tokens consumed by the C++ game server during WS upgrade
- **Redis Pub/Sub** — notify the game server of player join/leave events; receive game log events
- **QR code generation** — produce join URLs for the Media Wall display
- **Health/status API** — expose player count and service health

The FastAPI server does **not** sit in the real-time data path. Clients connect WebSocket directly to the C++ game server via Nginx.

---

## 2. Project Structure

```
web_server/
├── Dockerfile
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app factory, lifespan, middleware
│   ├── config.py             # Pydantic Settings (env-based)
│   ├── dependencies.py       # FastAPI dependency injection (redis, pubsub)
│   ├── redis_client.py       # Async Redis connection pool (redis.asyncio)
│   ├── pubsub.py             # Redis Pub/Sub manager (subscribe ws:log, publish gs:*)
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── join.py           # POST /api/join
│   │   ├── leave.py          # POST /api/leave
│   │   ├── status.py         # GET  /api/status
│   │   └── qr.py             # GET  /api/qr
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── models.py         # Pydantic v2 request/response models
│   └── services/
│       ├── __init__.py
│       ├── session.py        # Session creation, validation, token generation
│       └── avatar.py         # Avatar config storage
└── proto/
    └── messages.proto        # Symlink or copy from game_server/proto/
```

**Design decisions:**
- Flat `app/` layout — no nested package hierarchies. Every module is one import away.
- `schemas/` contains only Pydantic models (request/response validation).
- `services/` contains business logic that operates on Redis.
- `routes/` are thin — validate input, call service, return response.

---

## 3. Dependencies

```
# requirements.txt
fastapi>=0.115,<1.0
uvicorn[standard]>=0.32,<1.0
redis[hiredis]>=5.2,<6.0         # redis.asyncio with hiredis C parser
pydantic>=2.9,<3.0
pydantic-settings>=2.6,<3.0
qrcode[pil]>=8.0,<9.0
python-multipart>=0.0.12         # form data parsing (if needed)
protobuf>=5.28,<6.0              # shared proto schema (Python stubs)
```

**Why these:**
| Library | Rationale |
|---|---|
| `redis[hiredis]` | Async Redis client (`redis.asyncio`) with C-accelerated parser. Single library for keys, pub/sub, pipelines. |
| `pydantic-settings` | Env-based config matching the `docker-compose.yml` environment block. |
| `qrcode[pil]` | Lightweight QR generation. Returns PNG bytes directly. |
| `protobuf` | Generate Python stubs from `messages.proto` to share type definitions with the C++ server. |

---

## 4. Configuration

Single `config.py` using `pydantic-settings`:

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    redis_url: str = "redis://localhost:6379"
    game_ws_url: str = "ws://localhost:9001"  # returned to clients for WS connection
    secret_key: str = "dev-secret-change-me"
    base_url: str = "http://localhost"        # for QR code URL generation

    ws_token_ttl: int = 30          # seconds
    session_ttl: int = 14400        # 4 hours (matches TECHNICAL_DESIGN.md)
    max_sprites: int = 10           # sprite_id validation range [0, max_sprites)
    map_width: float = 2000.0
    map_height: float = 1500.0
```

Env vars map 1:1 (e.g., `REDIS_URL`, `SECRET_KEY`). Matches the `docker-compose.yml` environment block already defined.

---

## 5. Redis Integration

### 5.1 Connection

Use `redis.asyncio.Redis` with a connection pool, initialized in FastAPI's lifespan handler:

```python
from contextlib import asynccontextmanager
from redis.asyncio import Redis

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    await app.state.redis.ping()
    # start ws:log subscriber task
    app.state.log_subscriber = asyncio.create_task(subscribe_game_logs(app.state.redis))
    yield
    app.state.log_subscriber.cancel()
    await app.state.redis.aclose()
```

### 5.2 Key Operations (FastAPI writes, C++ reads)

These must match the exact key schema the C++ `RedisStore` expects:

| Operation | Redis Command | Key | Value | TTL |
|---|---|---|---|---|
| Create session | `HSET` + `EXPIRE` | `session:{session_id}` | `{token, created_at, last_seen, ip}` | 4h |
| Create avatar | `HSET` + `EXPIRE` | `avatar:{session_id}` | `{display_name, sprite_id}` | 4h |
| Issue WS token | `SET ... EX` | `ws_token:{token}` | `session_id` (plain string) | 30s |
| Read player count | `GET` | `stats:player_count` | integer string | — |
| Read world snapshot | `GET` | `world:snapshot` | JSON string | — |

**Critical compatibility notes** (derived from `redis_store.cpp`):
- `ws_token:{token}` → **plain string** value (not JSON, not hash). The C++ server calls `redis_->get(key)` and expects the raw `session_id` string.
- `avatar:{session_id}` → **Hash** with string field values. The C++ server calls `redis_->hgetall(key)` and reads `display_name` (string) and `sprite_id` (string — parsed to uint32). FastAPI must store `sprite_id` as a string, not an integer.

### 5.3 Pub/Sub (FastAPI publishes, C++ subscribes)

The C++ server's Redis subscriber parses messages as JSON (`nlohmann::json::parse`). FastAPI must publish **JSON strings** to these channels:

| Channel | Direction | JSON Schema | When |
|---|---|---|---|
| `gs:player_join` | FastAPI → C++ | `{"session_id": str, "display_name": str, "sprite_id": int, "spawn_x": float, "spawn_y": float}` | After POST /api/join |
| `gs:player_leave` | FastAPI → C++ | `{"session_id": str}` | After POST /api/leave |
| `ws:log` | C++ → FastAPI | `{"event": str, "session_id": str, "player_count": int, "timestamp": int}` | On player disconnect (C++ publishes) |

**Spawn coordinates:** `spawn_x` and `spawn_y` are optional in the C++ parser (default to `0.0f`). FastAPI should generate random spawn points within map bounds.

### 5.4 ws:log Subscriber

A background `asyncio.Task` subscribes to `ws:log` and processes events from the C++ game server. For now, log to stdout. This provides a hook for future analytics, admin dashboard, or event persistence.

```python
async def subscribe_game_logs(redis: Redis):
    pubsub = redis.pubsub()
    await pubsub.subscribe("ws:log")
    async for message in pubsub.listen():
        if message["type"] == "message":
            data = json.loads(message["data"])
            logger.info(f"Game event: {data}")
```

---

## 6. Shared Protocol (Protobuf)

### 6.1 Purpose

The `messages.proto` file is the canonical schema shared between the C++ game server and TypeScript clients. FastAPI does not participate in the WebSocket binary protocol, but it benefits from protobuf in two ways:

1. **Type contract** — The generated Python stubs define `PlayerState`, `WorldSnapshot`, etc. FastAPI can deserialize `world:snapshot` from Redis if it was stored as protobuf (future optimization).
2. **Client schema sharing** — The same `.proto` file generates TypeScript types for clients and Python types for FastAPI, ensuring consistency.

### 6.2 Code Generation

Add a `proto/` directory in `web_server/` with a build step:

```bash
# Run from project root (or in Dockerfile)
protoc --python_out=web_server/app/generated \
       --pyi_out=web_server/app/generated \
       -I game_server/proto \
       game_server/proto/messages.proto
```

This generates `messages_pb2.py` and `messages_pb2.pyi` (type stubs) in `web_server/app/generated/`. The `.pyi` file gives IDE autocompletion and type checking.

### 6.3 Current Usage

For Phase 2, protobuf usage in FastAPI is limited to:
- Reading `world:snapshot` from Redis (if the C++ server writes it as protobuf in the future)
- Validating that Pydantic models stay aligned with the proto schema (manual, during development)

The Redis Pub/Sub messages remain JSON to match the existing C++ implementation.

---

## 7. API Endpoints

### 7.1 `POST /api/join`

Player joins the game. Creates all required Redis state and notifies the C++ game server.

**Request:**
```json
{
  "display_name": "Alice",    // required, 1-20 chars
  "sprite_id": 3              // required, 0 <= sprite_id < max_sprites
}
```

**Response (200):**
```json
{
  "session_id": "a1b2c3d4",
  "ws_url": "ws://host/ws/game",
  "token": "one-time-ws-token"
}
```

**Logic:**
1. Validate input (name length, sprite_id range)
2. Generate `session_id` (UUID4 hex, 32 chars)
3. Generate `ws_token` (secrets.token_urlsafe, 32 bytes)
4. Pipeline (atomic):
   - `HSET session:{session_id}` → `{created_at, last_seen, ip}`
   - `EXPIRE session:{session_id} 14400`
   - `HSET avatar:{session_id}` → `{display_name, sprite_id}` (sprite_id stored as string)
   - `EXPIRE avatar:{session_id} 14400`
   - `SET ws_token:{token} {session_id} EX 30`
5. Compute random spawn: `spawn_x = random(50, map_width-50)`, `spawn_y = random(50, map_height-50)`
6. `PUBLISH gs:player_join` → JSON `{session_id, display_name, sprite_id, spawn_x, spawn_y}`
7. Return response with `ws_url` (from config) and `token`

**Error cases:**
- 422: Invalid input (Pydantic validation)

### 7.2 `POST /api/leave`

Player voluntarily leaves. Cleans up Redis state and notifies game server.

**Request:**
```json
{
  "session_id": "a1b2c3d4"
}
```

**Response (200):**
```json
{
  "status": "ok"
}
```

**Logic:**
1. Verify `session:{session_id}` exists in Redis (`EXISTS`)
2. Pipeline:
   - `DEL session:{session_id}`
   - `DEL avatar:{session_id}`
3. `PUBLISH gs:player_leave` → JSON `{session_id}`
4. Return success (idempotent — return 200 even if session didn't exist)

### 7.3 `GET /api/status`

Server health and player count for monitoring and the Media Wall UI.

**Response (200):**
```json
{
  "status": "ok",
  "player_count": 42,
  "game_server_healthy": true
}
```

**Logic:**
1. `GET stats:player_count` from Redis (set by C++ server every 5s)
2. Check game server health: `GET` to `http://gameserver:9001/health` (internal Docker network) with a 2s timeout
3. Return aggregated status

### 7.4 `GET /api/qr`

Returns a QR code image encoding the join URL.

**Query params:**
- `size` (optional, default 256): Image size in pixels

**Response:** `image/png` (raw PNG bytes)

**Logic:**
1. Build URL: `{base_url}/` (the phone client page, served by Nginx)
2. Generate QR code with `qrcode` library
3. Return as `StreamingResponse` with `Content-Type: image/png`

---

## 8. Application Skeleton

### 8.1 Lifespan & Middleware

```python
# app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: connect Redis, start log subscriber
    ...
    yield
    # Shutdown: cancel subscriber, close Redis
    ...

app = FastAPI(title="Metaverse Web Server", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # Nginx handles origin in production
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### 8.2 Dependency Injection

```python
# app/dependencies.py
from fastapi import Request
from redis.asyncio import Redis

async def get_redis(request: Request) -> Redis:
    return request.app.state.redis
```

Routes receive Redis via `Depends(get_redis)` — no global state, testable with overrides.

### 8.3 Pydantic Models

```python
# app/schemas/models.py
from pydantic import BaseModel, Field

class JoinRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=20)
    sprite_id: int = Field(..., ge=0)

class JoinResponse(BaseModel):
    session_id: str
    ws_url: str
    token: str

class LeaveRequest(BaseModel):
    session_id: str

class StatusResponse(BaseModel):
    status: str
    player_count: int
    game_server_healthy: bool
```

---

## 9. Implementation Order

Each step is independently testable. Complete one before starting the next.

### Step 1: Project Scaffolding
- Create `web_server/` directory structure (as in Section 2)
- Write `requirements.txt`
- Write `Dockerfile` (Python 3.12-slim, pip install, uvicorn entrypoint)
- Write `app/main.py` with empty FastAPI app and health check (`GET /api/health` → `{"status": "ok"}`)
- Verify: `docker compose up --build fastapi` starts without error

### Step 2: Configuration & Redis Connection
- Implement `app/config.py` with `pydantic-settings`
- Implement `app/redis_client.py` (async Redis pool)
- Implement `app/dependencies.py` (FastAPI `Depends`)
- Wire into lifespan (connect on startup, close on shutdown)
- Verify: app starts, pings Redis successfully

### Step 3: Pydantic Schemas
- Implement `app/schemas/models.py` with all request/response models
- Add `sprite_id` upper-bound validation using `Settings.max_sprites`

### Step 4: Session & Avatar Services
- Implement `app/services/session.py`:
  - `create_session(redis, ip) -> session_id` — HSET + EXPIRE
  - `create_ws_token(redis, session_id) -> token` — SET EX 30
  - `delete_session(redis, session_id)` — DEL session + avatar keys
  - `session_exists(redis, session_id) -> bool` — EXISTS
- Implement `app/services/avatar.py`:
  - `create_avatar(redis, session_id, display_name, sprite_id)` — HSET + EXPIRE

### Step 5: Join Endpoint
- Implement `app/routes/join.py` — `POST /api/join`
- Pipeline all Redis writes (session + avatar + ws_token)
- Publish `gs:player_join` with random spawn coordinates
- Return `JoinResponse`
- Verify: call endpoint, check Redis keys exist, check C++ game server receives pub/sub event

### Step 6: Leave Endpoint
- Implement `app/routes/leave.py` — `POST /api/leave`
- Delete session + avatar keys
- Publish `gs:player_leave`
- Verify: call endpoint, confirm keys deleted, game server removes entity

### Step 7: Status Endpoint
- Implement `app/routes/status.py` — `GET /api/status`
- Read `stats:player_count` from Redis
- HTTP health check to game server (`http://gameserver:9001/health`)
- Verify: returns correct player count after join/leave cycle

### Step 8: QR Code Endpoint
- Implement `app/routes/qr.py` — `GET /api/qr`
- Generate QR code encoding the base join URL
- Return as PNG `StreamingResponse`
- Verify: scan QR with phone, confirms URL is correct

### Step 9: Pub/Sub Subscriber (ws:log)
- Implement `app/pubsub.py` — background task subscribing to `ws:log`
- Log game events to stdout (structured logging)
- Launch as `asyncio.Task` in lifespan startup
- Verify: connect/disconnect a player via the full flow, see log output

### Step 10: Protobuf Integration
- Copy/symlink `game_server/proto/messages.proto` to `web_server/proto/`
- Add `protoc` step to Dockerfile (or pre-generate and commit)
- Generate `app/generated/messages_pb2.py` + `.pyi`
- Verify: import `game.WorldSnapshot` in Python, deserialize a test payload

---

## 10. Redis Operation Summary

Complete map of every Redis operation FastAPI performs, with the exact commands matching the C++ server's expectations:

```
WRITE (FastAPI creates, C++ reads):
  HSET   session:{session_id}  created_at <ts> last_seen <ts> ip <ip>
  EXPIRE session:{session_id}  14400
  HSET   avatar:{session_id}   display_name <name> sprite_id <id_as_string>
  EXPIRE avatar:{session_id}   14400
  SET    ws_token:{token}      <session_id>  EX 30

DELETE (FastAPI cleans up):
  DEL    session:{session_id}
  DEL    avatar:{session_id}

READ (FastAPI reads, C++ writes):
  GET    stats:player_count
  GET    world:snapshot

PUBLISH (FastAPI → C++):
  PUBLISH gs:player_join   '{"session_id":"...","display_name":"...","sprite_id":3,"spawn_x":100,"spawn_y":200}'
  PUBLISH gs:player_leave  '{"session_id":"..."}'

SUBSCRIBE (C++ → FastAPI):
  SUBSCRIBE ws:log
```
