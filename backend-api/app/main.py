import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import initialize_database
from app.routes.appointments import router as appointments_router
from app.routes.calendar import router as calendar_router
from app.routes.health import router as health_router
from app.routes.telephony import router as telephony_router
from app.services.scheduler import start_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    initialize_database()
    scheduler = start_scheduler()
    try:
        yield
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)


app = FastAPI(title="VoiceBook Backend API", version="0.2.0", lifespan=lifespan)
app.state.voice_engine_ws_url = os.getenv(
    "VOICE_ENGINE_WS_URL",
    "wss://localhost:8001/ws/call",
)
origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(appointments_router)
app.include_router(calendar_router)
app.include_router(telephony_router)
