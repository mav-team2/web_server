from pydantic import BaseModel, Field

from app.config import settings


class JoinRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=20)
    sprite_id: int = Field(..., ge=0, lt=settings.max_sprites)


class JoinResponse(BaseModel):
    session_id: str
    ws_url: str
    token: str


class DisplayLoginRequest(BaseModel):
    login_id: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=256)


class DisplayLoginResponse(BaseModel):
    ws_url: str


class LeaveRequest(BaseModel):
    session_id: str


class LeaveResponse(BaseModel):
    status: str


class StatusResponse(BaseModel):
    status: str
    player_count: int
    game_server_healthy: bool
