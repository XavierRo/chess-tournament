from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite:///./data/tournament.db"
    admin_token: str = "changeme-super-secret-token"
    lichess_client_id: str = "cirad-chess-app"
    lichess_client_secret: str = ""
    lichess_redirect_uri: str = "http://localhost:3000/auth/callback"
    frontend_url: str = "http://localhost:3000"
    secret_key: str = "change-this-to-a-random-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 168  # 7 days

    class Config:
        env_file = ".env"


settings = Settings()
