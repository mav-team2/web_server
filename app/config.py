from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    redis_url: str = "redis://localhost:6379"
    game_ws_url: str = "ws://localhost:9001/ws/game"       # returned to clients for WS connection
    game_health_url: str = "http://gameserver:9001/health"
    secret_key: str = "dev-secret-change-me"
    base_url: str = "http://localhost"             # for QR code URL generation

    ws_token_ttl: int = 30          # seconds — consumed by C++ on WS upgrade
    display_ws_token_ttl: int = 30
    display_login_id: str = "display"
    display_login_password: str = "display-local-dev"
    display_ws_redirect_base_url: str = ""
    session_ttl: int = 14400        # 4 hours
    max_sprites: int = 10           # sprite_id valid range: [0, max_sprites)
    map_width: float = 2000.0
    map_height: float = 1500.0
    health_check_timeout: float = 2.0

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
