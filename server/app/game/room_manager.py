import random
import time

from .room import RESULTS_SECONDS, VOTE_SECONDS, Room

CODE_LENGTH = 4
# Sin letras que se confunden al dictarlas o leerlas (I, O, L).
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ"


class RoomManager:
    """Salas en memoria. Para correr varias instancias habría que moverlas a Redis."""

    def __init__(
        self,
        questions: list[str],
        total_rounds: int = 10,
        vote_seconds: float = VOTE_SECONDS,
        results_seconds: float = RESULTS_SECONDS,
        spicy_questions: list[str] | None = None,
    ) -> None:
        self._questions = questions
        self._total_rounds = total_rounds
        self._timing = {"vote_seconds": vote_seconds, "results_seconds": results_seconds, "spicy_questions": spicy_questions}
        self._rooms: dict[str, Room] = {}

    def create(self) -> Room:
        code = ""
        while not code or code in self._rooms:
            code = "".join(random.choices(ALPHABET, k=CODE_LENGTH))
        room = Room(code, self._questions, self._total_rounds, **self._timing)
        self._rooms[code] = room
        return room

    def get(self, code: str) -> Room | None:
        return self._rooms.get(code.strip().upper())

    def sweep(self, max_idle_seconds: float, now: float | None = None) -> int:
        """Borra salas sin actividad y devuelve cuántas borró."""
        now = time.monotonic() if now is None else now
        idle = [c for c, r in self._rooms.items() if now - r.last_activity > max_idle_seconds]
        for code in idle:
            del self._rooms[code]
        return len(idle)

    def __len__(self) -> int:
        return len(self._rooms)
