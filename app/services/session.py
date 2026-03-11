import secrets
import uuid

from redis.asyncio import Redis


def new_session_id() -> str:
    return uuid.uuid4().hex


async def create_ws_token(redis: Redis, session_id: str, ttl: int) -> str:
    """Issue a one-time WS upgrade token (plain string value, not JSON)."""
    token = secrets.token_urlsafe(32)
    await redis.set(f"ws_token:{token}", session_id, ex=ttl)
    return token


async def create_display_ws_token(redis: Redis, ttl: int) -> str:
    """Issue a one-time display WS token for /ws/display path."""
    token = secrets.token_urlsafe(32)
    await redis.set(f"display_ws_token:{token}", "1", ex=ttl)
    return token


async def delete_session(redis: Redis, session_id: str) -> None:
    """Delete both session and avatar keys atomically."""
    async with redis.pipeline(transaction=True) as pipe:
        _ = pipe.delete(f"session:{session_id}")
        _ = pipe.delete(f"avatar:{session_id}")
        _ = await pipe.execute()


async def session_exists(redis: Redis, session_id: str) -> bool:
    return bool(await redis.exists(f"session:{session_id}"))
