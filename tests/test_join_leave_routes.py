from urllib.parse import parse_qs, urlparse

from app.config import settings
from app.main import app


async def test_join_creates_session_avatar_and_ws_token(client, fake_redis):
    response = await client.post(
        "/api/join",
        json={"display_name": "Alice", "sprite_id": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    session_id = payload["session_id"]
    token = payload["token"]

    session_data = await fake_redis.hgetall(f"session:{session_id}")
    avatar_data = await fake_redis.hgetall(f"avatar:{session_id}")
    token_value = await fake_redis.get(f"ws_token:{token}")

    assert payload["ws_url"] == "ws://localhost:9001/ws/game"
    assert session_data["ip"] == "127.0.0.1"
    assert avatar_data == {"display_name": "Alice", "sprite_id": "3"}
    assert token_value == session_id

    assert fake_redis.published_messages[0][0] == "gs:player_join"
    published = fake_redis.published_messages[0][1]
    assert published["session_id"] == session_id
    assert published["display_name"] == "Alice"
    assert published["sprite_id"] == 3


async def test_leave_deletes_state_and_publishes_event(client, fake_redis):
    session_id = "session-123"
    await fake_redis.hset(f"session:{session_id}", mapping={"created_at": "1"})
    await fake_redis.hset(
        f"avatar:{session_id}",
        mapping={"display_name": "Alice", "sprite_id": "3"},
    )

    response = await client.post("/api/leave", json={"session_id": session_id})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert await fake_redis.exists(f"session:{session_id}") == 0
    assert await fake_redis.exists(f"avatar:{session_id}") == 0
    assert fake_redis.published_messages[0] == (
        "gs:player_leave",
        {"session_id": session_id},
    )


async def test_display_login_returns_display_ws_url_and_token(client, fake_redis):
    app.state.http_client = None
    response = await client.post(
        "/api/display/login",
        json={
            "login_id": settings.display_login_id,
            "password": settings.display_login_password,
        },
    )

    assert response.status_code == 200
    ws_url = response.json()["ws_url"]
    parsed = urlparse(ws_url)
    token = parse_qs(parsed.query)["display_token"][0]

    assert parsed.scheme in {"ws", "wss"}
    expected_base = settings.display_ws_redirect_base_url or "ws://testserver"
    assert f"{parsed.scheme}://{parsed.netloc}" == expected_base
    assert parsed.path == "/ws/display"
    assert await fake_redis.get(f"display_ws_token:{token}") == "1"


async def test_display_login_rejects_invalid_credentials(client, fake_redis):
    response = await client.post(
        "/api/display/login",
        json={"login_id": settings.display_login_id, "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid display credentials"}
    keys = await fake_redis.keys("display_ws_token:*")
    assert keys == []
