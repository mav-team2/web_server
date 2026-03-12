import asyncio
import json
import logging

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

CHANNEL = "ws:log"


async def subscribe_game_logs(redis: Redis) -> None:
    """
    Background asyncio.Task that subscribes to the C++ game server's ws:log
    channel and logs every event to stdout.

    The task is started in the FastAPI lifespan and cancelled on shutdown.
    It uses a *separate* Redis connection obtained via pubsub() so the main
    connection pool remains available for request handling.
    """
    pubsub = redis.pubsub()
    await pubsub.subscribe(CHANNEL)
    logger.info("Subscribed to Redis channel: %s", CHANNEL)
    try:
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            try:
                data = json.loads(message["data"])
                logger.info("Game event [%s]: %s", CHANNEL, data)
            except (json.JSONDecodeError, TypeError):
                logger.warning("Non-JSON message on %s: %r", CHANNEL, message["data"])
    except asyncio.CancelledError:
        logger.info("ws:log subscriber cancelled — shutting down")
    finally:
        await pubsub.unsubscribe(CHANNEL)
        await pubsub.aclose()