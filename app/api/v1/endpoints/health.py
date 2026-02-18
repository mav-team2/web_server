from fastapi import APIRouter, Depends, HTTPException, status
from redis.asyncio.client import Redis as RedisClient

from app.core.redis import get_redis
from app.schemas.common import HealthResponse

router = APIRouter()


@router.get("/", response_model=HealthResponse)
async def health_check(redis: RedisClient = Depends(get_redis)):
    try:
        await redis.ping()
        redis_status = "ok"
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis connection failed.",
        )
    return HealthResponse(status="ok", redis=redis_status)
