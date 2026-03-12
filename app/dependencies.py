from fastapi import Request
from redis.asyncio import Redis


async def get_redis(request: Request) -> Redis:
    """FastAPI dependency — injects the shared async Redis client."""
    return request.app.state.redis
