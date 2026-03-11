import json

import pytest_asyncio
from fakeredis.aioredis import FakeRedis
from httpx import ASGITransport, AsyncClient

from app.dependencies import get_redis
from app.main import app


class FakeHttpResponse:
    def __init__(self, status: int):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeHttpClient:
    def __init__(self, status: int = 200, should_raise: Exception | None = None):
        self.status = status
        self.should_raise = should_raise
        self.requests: list[str] = []

    def get(self, url: str):
        self.requests.append(url)
        if self.should_raise is not None:
            raise self.should_raise
        return FakeHttpResponse(self.status)


@pytest_asyncio.fixture
async def fake_redis():
    redis = FakeRedis(decode_responses=True)
    published_messages: list[tuple[str, dict]] = []

    async def publish(channel: str, message: str) -> int:
        published_messages.append((channel, json.loads(message)))
        return 1

    setattr(redis, "publish", publish)
    setattr(redis, "published_messages", published_messages)

    try:
        yield redis
    finally:
        await redis.flushall()
        await redis.aclose()


@pytest_asyncio.fixture
async def client(fake_redis):
    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.state.http_client = FakeHttpClient()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def http_client_factory():
    return FakeHttpClient
