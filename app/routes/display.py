import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from redis.asyncio import Redis

from app.config import settings
from app.dependencies import get_redis
from app.schemas.models import DisplayLoginRequest, DisplayLoginResponse
from app.services.session import create_display_ws_token

router = APIRouter()


@router.post("/display/login", response_model=DisplayLoginResponse)
async def display_login(
    body: DisplayLoginRequest,
    request: Request,
    redis: Redis = Depends(get_redis),
) -> DisplayLoginResponse:
    valid_id = secrets.compare_digest(body.login_id, settings.display_login_id)
    valid_password = secrets.compare_digest(
        body.password,
        settings.display_login_password,
    )
    if not (valid_id and valid_password):
        raise HTTPException(status_code=401, detail="invalid display credentials")

    display_token = await create_display_ws_token(redis, settings.display_ws_token_ttl)
    query = urlencode({"display_token": display_token})
    if settings.display_ws_redirect_base_url:
        ws_base = settings.display_ws_redirect_base_url.rstrip("/")
    else:
        ws_scheme = "wss" if request.url.scheme == "https" else "ws"
        ws_base = f"{ws_scheme}://{request.headers.get('host', 'localhost')}"
    ws_url = f"{ws_base}/ws/display?{query}"
    return DisplayLoginResponse(ws_url=ws_url)
