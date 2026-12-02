from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    app_name: str = 'Family Money API'
    secret_key: str = 'local-only-change-me-before-production'
    algorithm: str = 'HS256'
    access_token_expire_minutes: int = 10
    session_idle_seconds: int = 360
    webauthn_rp_id: str = ""
    webauthn_origin: str = ""
    database_backend: str = 'firestore'
    firebase_project_id: str = ''
    firebase_service_account_json: str = ''
    firebase_service_account_file: str = 'secrets/secret.json'
    cors_origins: str = 'http://127.0.0.1:5500,http://localhost:5500'
    model_config=SettingsConfigDict(env_file='.env',extra='ignore')
    @property
    def cors_origin_list(self): return [x.strip() for x in self.cors_origins.split(',') if x.strip()]
@lru_cache
def get_settings(): return Settings()
