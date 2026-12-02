from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .database import get_store
from .routers import auth, cash, finance, goals, groups, reports, settings
config = get_settings()
@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.database_backend == "firestore" and (config.secret_key == "local-only-change-me-before-production" or len(config.secret_key) < 32):
        raise RuntimeError("Set a random SECRET_KEY before starting")
    get_store()
    yield
app = FastAPI(
    title=config.app_name,
    description="API quản lý tài chính cá nhân và gia đình",
    version="1.0.6",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    # Frontend là web tĩnh và xác thực bằng Bearer token, không dùng cookie.
    # Chỉ cho phép origin đã cấu hình.
    allow_origins=config.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
for api_router in (auth.router, groups.router, finance.router, reports.router, goals.router, settings.router, cash.router):
    app.include_router(api_router)
@app.get("/")
def root():
    return {"name": config.app_name, "version": "1.0.6", "docs": "/docs"}
@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/ready")
def ready():
    from fastapi import HTTPException
    try:
        get_store().get('_family_money_meta','write_guard')
    except Exception:
        raise HTTPException(503, 'Firestore chưa sẵn sàng')
    return {'status':'ok','database':config.database_backend}
