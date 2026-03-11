from app.main import app


async def test_status_reports_player_count_and_health(client, fake_redis, http_client_factory):
    await fake_redis.set("stats:player_count", "7")
    app.state.http_client = http_client_factory(status=200)

    response = await client.get("/api/status")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "player_count": 7,
        "game_server_healthy": True,
    }


async def test_qr_returns_png_image(client):
    response = await client.get("/api/qr?size=256")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
