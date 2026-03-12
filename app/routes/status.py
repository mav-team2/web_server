import logging

from fastapi import APIRouter, Depends, Request
from redis.asyncio import Redis

from app.config import settings
from app.dependencies import get_redis
from app.schemas.models import StatusResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/status", response_model=StatusResponse)
async def status(
    request: Request,
    redis: Redis = Depends(get_redis),
) -> StatusResponse:
    # stats:player_count is written by the C++ server every 5 s via setex
    count_raw = await redis.get("stats:player_count")
    player_count = int(count_raw) if count_raw else 0

    # Health-check the game server using the shared ClientSession (no connection overhead).
    # aiohttp uses async with for response lifecycle management.
    game_server_healthy = False
    try:
        async with request.app.state.http_client.get(settings.game_health_url) as resp:
            game_server_healthy = resp.status == 200
    except Exception as exc:
        logger.debug("Game server health check failed: %s", exc)

    return StatusResponse(
        status="ok",
        player_count=player_count,
        game_server_healthy=game_server_healthy,
    )