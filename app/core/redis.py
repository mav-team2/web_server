from typing import AsyncGenerator

from redis.asyncio import Redis
from redis.asyncio.client import Redis as RedisClient

from app.core.config import settings

_redis_client: RedisClient | None = None


async def init_redis() -> None:
    global _redis_client
    _redis_client = Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    await _redis_client.ping()


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def get_redis_client() -> RedisClient:
    if _redis_client is None:
        raise RuntimeError("Redis client is not initialized.")
    return _redis_client


async def get_redis() -> AsyncGenerator[RedisClient, None]:
    """FastAPI dependency for Redis client."""
    yield get_redis_client()
