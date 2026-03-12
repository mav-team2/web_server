from redis.asyncio import Redis


async def create_avatar(
    redis: Redis,
    session_id: str,
    display_name: str,
    sprite_id: int,
    ttl: int,
) -> None:
    """
    Store avatar as a Redis hash.
    sprite_id is stored as a string — the C++ server calls hgetall() and
    parses sprite_id to uint32 from string.
    """
    await redis.hset(
        f"avatar:{session_id}",
        mapping={
            "display_name": display_name,
            "sprite_id": str(sprite_id),
        },
    )
    await redis.expire(f"avatar:{session_id}", ttl)