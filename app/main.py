from contextlib import asynccontextmanager

import fastapi

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.redis import init_redis, close_redis


@asynccontextmanager
async def lifespan(app: fastapi.FastAPI):
    await init_redis()
    yield
    await close_redis()


app = fastapi.FastAPI(
    title=settings.app_name,
    description="API Server for SKKU Connect metaverse game.",
    version=settings.app_version,
    debug=settings.debug,
    docs_url="/docs" if settings.debug else None,
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api/v1")
