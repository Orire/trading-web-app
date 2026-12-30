"""
FastAPI Main Application
Trading web interface backend
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import socketio
from contextlib import asynccontextmanager
import logging

from app.settings import get_settings, validate_runtime_settings

validate_runtime_settings()
app_settings = get_settings()

from app.api import signals, positions, markets, performance, advice, strategy, settings as settings_api, bot
from app.api import auth as auth_api
from app.auth import authenticate_token, extract_bearer_token
from app.services.credentials_store import CredentialsStore
from app.services.strategy_bot import strategy_bot_service
from app.services.user_store import user_store
from app.websocket.trading import setup_websocket
logging.basicConfig(level=app_settings.log_level.upper())
logger = logging.getLogger(__name__)

PUBLIC_PATHS = {"/health", "/api/auth/login"}

# Create Socket.IO server
sio = socketio.AsyncServer(
    cors_allowed_origins=app_settings.cors_origin_list(),
    async_mode="asgi",
)
socket_app = socketio.ASGIApp(sio)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    logger.info("Starting application...")
    validate_runtime_settings()
    user_store.ensure_bootstrap_user()
    bootstrap = user_store.get_by_username(app_settings.app_username) if app_settings.app_username else None
    owner_id = bootstrap["id"] if bootstrap else None
    CredentialsStore().migrate_legacy_plaintext(owner_id)
    setup_websocket(sio)
    strategy_bot_service.start_background()
    yield
    await strategy_bot_service.stop_background()
    logger.info("Shutting down application...")

# Create FastAPI app
app = FastAPI(
    title=app_settings.app_name,
    description="Backend API for trading web interface",
    version=app_settings.app_version,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def require_authenticated_user(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    if path in PUBLIC_PATHS or path.startswith("/socket.io"):
        return await call_next(request)

    user = authenticate_token(extract_bearer_token(request.headers.get("authorization")))
    if not user:
        return JSONResponse(
            status_code=401,
            content={"detail": "Not authenticated"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    request.state.user = user
    return await call_next(request)


# Include routers
app.include_router(auth_api.router, prefix="/api/auth", tags=["auth"])
app.include_router(signals.router, prefix="/api/signals", tags=["signals"])
app.include_router(positions.router, prefix="/api/positions", tags=["positions"])
app.include_router(markets.router, prefix="/api/markets", tags=["markets"])
app.include_router(performance.router, prefix="/api/performance", tags=["performance"])
app.include_router(advice.router, prefix="/api/advice", tags=["advice"])
app.include_router(strategy.router, prefix="/api/strategy", tags=["strategy"])
app.include_router(settings_api.router, prefix="/api/settings", tags=["settings"])
app.include_router(bot.router, prefix="/api/bot", tags=["bot"])

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": app_settings.app_name, "version": app_settings.app_version}

@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy"}

# Mount Socket.IO app
app.mount("/socket.io", socket_app)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=app_settings.host, port=app_settings.port)
