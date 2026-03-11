import asyncio
import logging
from contextlib import asynccontextmanager

import aiohttp
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.config import settings
from app.pubsub import subscribe_game_logs
from app.routes import display, join, leave, qr, status

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ────────────────────────────────────────────────────────────
    # Single async Redis pool shared by all request handlers.
    # hiredis C-extension is auto-used when installed (no extra config needed).
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    ping_result = app.state.redis.ping()
    if asyncio.iscoroutine(ping_result):
        await ping_result
    logger.info("Redis connected: %s", settings.redis_url)

    # Shared ClientSession — reusing one session avoids per-request TCP handshakes
    # for the game server health check.
    timeout = aiohttp.ClientTimeout(total=settings.health_check_timeout)
    app.state.http_client = aiohttp.ClientSession(timeout=timeout)

    # Background task: listen for C++ game server events on ws:log channel.
    app.state.log_subscriber = asyncio.create_task(
        subscribe_game_logs(app.state.redis),
        name="ws-log-subscriber",
    )
    logger.info("ws:log subscriber task started")

    yield

    # ── Shutdown ───────────────────────────────────────────────────────────
    _ = app.state.log_subscriber.cancel()
    _ = await asyncio.gather(app.state.log_subscriber, return_exceptions=True)

    await app.state.http_client.close()
    await app.state.redis.aclose()
    logger.info("Shutdown complete")


app = FastAPI(title="SKKU Connect Web Server", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Nginx enforces origin policy in production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(join.router, prefix="/api")
app.include_router(display.router, prefix="/api")
app.include_router(leave.router, prefix="/api")
app.include_router(status.router, prefix="/api")
app.include_router(qr.router, prefix="/api")


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
