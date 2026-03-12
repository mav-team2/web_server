import json

from fastapi import APIRouter, Depends
from redis.asyncio import Redis

from app.dependencies import get_redis
from app.schemas.models import LeaveRequest, LeaveResponse

router = APIRouter()


@router.post("/leave", response_model=LeaveResponse)
async def leave(
    body: LeaveRequest,
    redis: Redis = Depends(get_redis),
) -> LeaveResponse:
    # Idempotent — pipeline delete even if keys don't exist
    async with redis.pipeline(transaction=True) as pipe:
        pipe.delete(f"session:{body.session_id}")
        pipe.delete(f"avatar:{body.session_id}")
        await pipe.execute()

    await redis.publish(
        "gs:player_leave",
        json.dumps({"session_id": body.session_id}),
    )

    return LeaveResponse(status="ok")