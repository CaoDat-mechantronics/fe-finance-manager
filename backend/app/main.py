from contextlib import asynccontextmanager
from collections import defaultdict, deque
from threading import Lock
import time
from fastapi.responses import JSONResponse
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .database import get_store
from .routers import auth, cash, finance, goals, groups, reports, settings, security_update
config = get_settings()
@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.database_backend == "firestore" and (config.secret_key == "local-only-change-me-before-production" or len(config.secret_key) < 32):
        raise RuntimeError("Set a random SECRET_KEY before starting")
    if config.database_backend == "firestore" and (config.webauthn_rp_id or config.webauthn_origin):
        # Fail deployment early for misconfigured origin or missing verification library.
        security_update.rp()
        security_update.library()
    get_store()
    yield
app = FastAPI(
    title=config.app_name,
    description="API quản lý tài chính cá nhân và gia đình",
    version="1.0.8",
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
for api_router in (auth.router, groups.router, finance.router, reports.router, goals.router, settings.router, cash.router, security_update.router):
    app.include_router(api_router)
@app.get("/")
def root():
    return {"name": config.app_name, "version": "1.0.8", "docs": "/docs"}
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

@app.middleware("http")
async def no_cache_api(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response

# Lightweight per-process abuse guard. Configure edge/WAF limits for public production.
_auth_attempts = defaultdict(deque)
_auth_lock = Lock()
@app.middleware("http")
async def auth_rate_limit(request, call_next):
    path=request.url.path
    if config.database_backend!='memory' and request.method=='POST' and (path in ('/api/auth/login','/api/auth/register','/api/security/refresh') or path.startswith('/api/security/passkeys/')):
        t=time.monotonic(); ip=request.client.host if request.client else 'unknown'
        with _auth_lock:
            if len(_auth_attempts)>4096:
                for k in list(_auth_attempts):
                    if not _auth_attempts[k] or t-_auth_attempts[k][-1]>60: del _auth_attempts[k]
            key=(ip, 'refresh' if path.endswith('/refresh') else 'auth')
            if key not in _auth_attempts and len(_auth_attempts)>=8192:
                return JSONResponse(status_code=429,content={'detail':'Quá nhiều yêu cầu'},headers={'Cache-Control':'no-store','Retry-After':'60'})
            q=_auth_attempts[key]
            while q and t-q[0]>60: q.popleft()
            limit=120 if key[1]=='refresh' else 40
            if len(q)>=limit: return JSONResponse(status_code=429,content={'detail':'Quá nhiều yêu cầu. Vui lòng thử lại sau 1 phút'},headers={'Cache-Control':'no-store','Retry-After':'60'})
            q.append(t)
    return await call_next(request)
