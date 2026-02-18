from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    redis: str


class ErrorDetail(BaseModel):
    detail: str


class MessageResponse(BaseModel):
    message: str
