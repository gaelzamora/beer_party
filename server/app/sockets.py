"""Eventos de Socket.IO. Cada handler devuelve el ack: {"ok": True, ...} o {"ok": False, "error"}."""

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

import socketio

from .game.errors import GameError
from .game.room import Room
from .game.room_manager import RoomManager

logger = logging.getLogger(__name__)


@dataclass
class Session:
    code: str
    is_host: bool = False  # Una misma conexión puede ser host y jugador.
    player_id: str | None = None


def _fields(data: object, *names: str) -> list[str]:
    """Valida en la frontera que el payload traiga estos campos como texto."""
    if not isinstance(data, dict) or not all(isinstance(data.get(n), str) for n in names):
        raise GameError("Datos inválidos")
    return [data[n] for n in names]


def register_handlers(sio: socketio.AsyncServer, rooms: RoomManager) -> None:
    sessions: dict[str, Session] = {}

    timers: dict[str, tuple[float, asyncio.Task]] = {}  # sala -> (deadline, tarea)

    async def expire(room: Room, deadline: float) -> None:
        await asyncio.sleep(max(0.0, deadline - time.monotonic()))
        # La fase pudo cambiar antes (todos votaron) o la sala pudo borrarse.
        if rooms.get(room.code) is room and room.deadline == deadline:
            room.next()
            await broadcast(room)

    def schedule(room: Room) -> None:
        """Deja un solo temporizador por sala, el de la fase actual."""
        deadline, task = timers.get(room.code, (None, None))
        if deadline == room.deadline:
            return
        if task and task is not asyncio.current_task():
            task.cancel()
        timers.pop(room.code, None)
        if room.deadline is not None:
            timers[room.code] = (room.deadline, asyncio.create_task(expire(room, room.deadline)))

    async def broadcast(room: Room) -> None:
        schedule(room)
        await sio.emit("room:state", room.to_state(), room=room.code)

    async def handle(action: Callable[[], tuple[Room, dict]]) -> dict:
        try:
            room, extra = action()
        except GameError as err:
            return {"ok": False, "error": str(err)}
        except Exception:
            logger.exception("Error en un evento")
            return {"ok": False, "error": "Error inesperado"}
        await broadcast(room)
        return {"ok": True, **extra}

    async def attach(sid: str, code: str, *, is_host: bool = False, player_id: str | None = None) -> None:
        """Suma un rol a la conexión sin quitarle el que ya tenía en esa sala."""
        session = sessions.get(sid)
        if not session or session.code != code:
            session = sessions[sid] = Session(code)
        session.is_host = session.is_host or is_host
        session.player_id = player_id or session.player_id
        await sio.enter_room(sid, code)

    def host_room(sid: str) -> Room:
        session = sessions.get(sid)
        room = rooms.get(session.code) if session else None
        if not room or not session.is_host:
            raise GameError("No eres el host de una sala")
        return room

    async def host_create(sid: str, *_):
        room = rooms.create()
        await attach(sid, room.code, is_host=True)
        return await handle(lambda: (room, {"code": room.code, "hostKey": room.host_key}))

    async def host_resume(sid: str, data=None):
        try:
            code, host_key = _fields(data, "code", "hostKey")
        except GameError as err:
            return {"ok": False, "error": str(err)}
        room = rooms.get(code)
        if not room or room.host_key != host_key:
            return {"ok": False, "error": "La sala ya no existe"}
        await attach(sid, room.code, is_host=True)
        return await handle(lambda: (room, {}))

    async def host_start(sid: str, *_):
        def action():
            room = host_room(sid)
            room.start()
            return room, {}

        return await handle(action)

    async def host_settings(sid: str, data=None):
        def action():
            room = host_room(sid)
            (level,) = _fields(data, "level")
            if not isinstance(data.get("allowCustom"), bool):
                raise GameError("Datos inválidos")
            game = data.get("game")
            kisses = data.get("kisses")
            room.configure(
                level,
                data["allowCustom"],
                game if isinstance(game, str) else None,
                kisses if isinstance(kisses, bool) else None,
            )
            return room, {}

        return await handle(action)

    async def player_join(sid: str, data=None):
        try:
            code, name = _fields(data, "code", "name")
            room = rooms.get(code)
            if not room:
                raise GameError("No existe una sala con ese código")
            player_id = data.get("playerId")
            player = room.join(name, player_id if isinstance(player_id, str) else None)
        except GameError as err:
            return {"ok": False, "error": str(err)}
        await attach(sid, room.code, player_id=player.id)
        return await handle(lambda: (room, {"playerId": player.id}))

    async def player_vote(sid: str, data=None):
        def action():
            session = sessions.get(sid)
            room = rooms.get(session.code) if session else None
            if not room or not session.player_id:
                raise GameError("No estás en una sala")
            (target_id,) = _fields(data, "targetId")
            room.vote(session.player_id, target_id)
            return room, {}

        return await handle(action)

    async def player_question(sid: str, data=None):
        def action():
            session = sessions.get(sid)
            room = rooms.get(session.code) if session else None
            if not room or not session.player_id:
                raise GameError("No estás en una sala")
            (text,) = _fields(data, "text")
            room.add_question(session.player_id, text)
            return room, {}

        return await handle(action)

    def player_action(sid: str, apply: Callable[[Room, str], None]):
        """Ejecuta una acción de jugador sobre su sala."""

        def action():
            session = sessions.get(sid)
            room = rooms.get(session.code) if session else None
            if not room or not session.player_id:
                raise GameError("No estás en una sala")
            apply(room, session.player_id)
            return room, {}

        return handle(action)

    async def player_letter(sid: str, data=None):
        return await player_action(sid, lambda room, me: room.play_letter(me, *_fields(data, "letter")))

    async def player_challenge(sid: str, *_):
        return await player_action(sid, lambda room, me: room.challenge_word(me))

    async def player_judge(sid: str, data=None):
        def apply(room: Room, me: str) -> None:
            if not isinstance(data, dict) or not isinstance(data.get("valid"), bool):
                raise GameError("Datos inválidos")
            room.judge_word(me, data["valid"])

        return await player_action(sid, apply)

    async def player_pick(sid: str, data=None):
        return await player_action(sid, lambda room, me: room.pick(me, *_fields(data, "targetId")))

    async def player_kiss(sid: str, data=None):
        def apply(room: Room, me: str) -> None:
            if not isinstance(data, dict) or not isinstance(data.get("accept"), bool):
                raise GameError("Datos inválidos")
            room.answer_kiss(me, data["accept"])

        return await player_action(sid, apply)

    async def disconnect(sid: str, *_):
        session = sessions.pop(sid, None)
        if not session or not session.player_id:
            return
        room = rooms.get(session.code)
        # Si el jugador ya volvió con otro socket, no lo marcamos desconectado.
        if not room or any(
            s.code == session.code and s.player_id == session.player_id for s in sessions.values()
        ):
            return
        room.disconnect(session.player_id)
        await broadcast(room)

    for event, handler in {
        "host:create": host_create,
        "host:resume": host_resume,
        "host:start": host_start,
        "host:settings": host_settings,
        "player:join": player_join,
        "player:vote": player_vote,
        "player:letter": player_letter,
        "player:challenge": player_challenge,
        "player:judge": player_judge,
        "player:pick": player_pick,
        "player:kiss": player_kiss,
        "player:question": player_question,
        "disconnect": disconnect,
    }.items():
        sio.on(event, handler)
