# Web Server Agent Guide

## Scope

- Work in this project for FastAPI routes, schemas, Redis access, session lifecycle, QR generation, and game status APIs.
- Keep route handlers thin and business logic in `app/services/`.
- Match the existing flat `app/` layout instead of introducing deeper package layers unless the user asks for a refactor.

## Important Paths

- `web_server/app/main.py` - FastAPI app, lifespan, middleware, and router registration.
- `web_server/app/routes/` - HTTP endpoints such as join, leave, status, and QR.
- `web_server/app/services/` - Redis-facing business logic.
- `web_server/app/schemas/` - Pydantic request and response models.
- `web_server/app/config.py` - environment-backed settings.
- `web_server/app/pubsub.py` - background Redis subscriber for game logs.
- `web_server/proto/messages.proto` - local copy of shared protocol schema.

## Service Contract

- This service is not the real-time game loop.
- Clients do not stream gameplay through FastAPI; they connect to the C++ game server directly.
- Redis keys and Pub/Sub payloads must stay compatible with the C++ consumer.
- `sprite_id` values stored in Redis hashes should remain string-compatible with the C++ parser.

## Workflow

- Use the Python dependency set in `web_server/requirements.txt`.
- Respect the existing Redis lifespan pattern in `web_server/app/main.py`.
- When changing API shape, update the corresponding schema in `web_server/app/schemas/models.py`.
- When changing join or leave behavior, verify Redis key writes and Pub/Sub payloads together.

## Git Boundary

- `web_server/` is already an independent Git repository.
- Keep commits and repository hygiene local to this directory.
- Do not mix `web_server/` Git history with workspace-root or frontend changes.
