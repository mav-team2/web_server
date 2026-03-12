import json
import random
import secrets
import time

from fastapi import APIRouter, Depends, Request
from redis.asyncio import Redis

from app.config import settings
from app.dependencies import get_redis
from app.schemas.models import JoinRequest, JoinResponse
from app.services.session import new_session_id

router = APIRouter()


@router.post("/join", response_model=JoinResponse)
async def join(
    body: JoinRequest,
    request: Request,
    redis: Redis = Depends(get_redis),
) -> JoinResponse:
    session_id = new_session_id()
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    ip = request.client.host if request.client else "unknown"

    # Single pipeline → MULTI/EXEC: atomically write session + avatar + ws_token
    async with redis.pipeline(transaction=True) as pipe:
        pipe.hset(
            f"session:{session_id}",
            mapping={"created_at": str(now), "last_seen": str(now), "ip": ip},
        )
        pipe.expire(f"session:{session_id}", settings.session_ttl)
        pipe.hset(
            f"avatar:{session_id}",
            mapping={
                "display_name": body.display_name,
                "sprite_id": str(body.sprite_id),   # C++ parses as string → uint32
            },
        )
        pipe.expire(f"avatar:{session_id}", settings.session_ttl)
        pipe.set(f"ws_token:{token}", session_id, ex=settings.ws_token_ttl)
        await pipe.execute()

    spawn_x = random.uniform(50.0, settings.map_width - 50.0)
    spawn_y = random.uniform(50.0, settings.map_height - 50.0)

    await redis.publish(
        "gs:player_join",
        json.dumps({
            "session_id": session_id,
            "display_name": body.display_name,
            "sprite_id": body.sprite_id,
            "spawn_x": spawn_x,
            "spawn_y": spawn_y,
        }),
    )

    return JoinResponse(
        session_id=session_id,
        ws_url=settings.game_ws_url,
        token=token,
    )
