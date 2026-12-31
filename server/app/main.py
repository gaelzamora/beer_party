import asyncio
import contextlib
import logging
import os
from pathlib import Path

import socketio
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .categories import NORMAL_CATEGORIES, SPICY_CATEGORIES
from .game.room import random_kiss, random_twist
from .game.room_manager import RoomManager
from .questions import NORMAL_QUESTIONS, SPICY_QUESTIONS
from .sockets import register_handlers

ROOM_MAX_IDLE_SECONDS = 2 * 60 * 60
SWEEP_EVERY_SECONDS = 10 * 60
CLIENT_DIST = Path(__file__).resolve().parents[2] / "client" / "dist"

logger = logging.getLogger("uvicorn.error")


def create_app(**room_options) -> socketio.ASGIApp:
    """`room_options` permite a los tests acortar tiempos y fijar las rondas especiales."""
    rooms = RoomManager(
        NORMAL_QUESTIONS,
        spicy_questions=SPICY_QUESTIONS,
        categories={"normal": NORMAL_CATEGORIES, "picante": SPICY_CATEGORIES},
        **{"pick_twist": random_twist, "pick_kiss": random_kiss, **room_options},
    )

    async def sweep_forever() -> None:
        while True:
            await asyncio.sleep(SWEEP_EVERY_SECONDS)
            if removed := rooms.sweep(ROOM_MAX_IDLE_SECONDS):
                logger.info("Salas inactivas borradas: %d", removed)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(sweep_forever())
        yield
        task.cancel()

    api = FastAPI(lifespan=lifespan)

    @api.get("/health")
    def health():
        return {"ok": True, "rooms": len(rooms)}

    # En producción el mismo servidor entrega el frontend ya compilado.
    if CLIENT_DIST.is_dir():
        api.mount("/assets", StaticFiles(directory=CLIENT_DIST / "assets"))

        @api.get("/{path:path}")
        def spa(path: str):
            return FileResponse(CLIENT_DIST / "index.html")

    # Dominios del frontend, separados por comas. Sin la variable solo se acepta el mismo origen.
    origins = [o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins=origins or None)
    register_handlers(sio, rooms)
    return socketio.ASGIApp(sio, other_asgi_app=api)


app = create_app()
