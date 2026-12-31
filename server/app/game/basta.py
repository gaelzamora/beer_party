"""Basta, como el juego de mesa de la ruleta de letras.

Por turnos, cada quien dice una palabra de la categoría y bloquea su letra inicial.
Toma quien se quede sin tiempo. Cualquiera puede reclamar "¡No vale!" y el grupo vota.
Fases: turn <-> challenge, turn -> round_end -> turn ... -> finished

Comparte con la sala los jugadores, la fase, la ronda y el reloj.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from .errors import GameError

if TYPE_CHECKING:
    from .room import Player, Room

# Sin K, Ñ, Q, W, X, Y, Z: casi no hay palabras en español.
LETTERS = list("ABCDEFGHIJLMNOPRSTUV")
BASTA_ROUNDS = 8
TURN_SECONDS = 10
CHALLENGE_SECONDS = 10
ROUND_END_SECONDS = 6


class Basta:
    def __init__(
        self,
        room: Room,
        categories: list[str],
        turn_seconds: float = TURN_SECONDS,
        round_end_seconds: float = ROUND_END_SECONDS,
    ) -> None:
        self.room = room
        self._categories = categories  # Una por ronda, ya elegidas.
        self._turn_seconds = turn_seconds
        self._round_end_seconds = round_end_seconds
        self.total_rounds = len(categories)
        self.category = ""
        self.used: list[str] = []
        self.turn_id: str | None = None
        self.last_play: dict | None = None
        self.challenge: dict | None = None
        self.ballots: dict[str, bool] = {}  # votante -> ¿vale?
        self.verdict: dict | None = None
        self.outcome: dict | None = None

    # --- Acciones ---

    def start(self) -> None:
        first = self.room.shuffle([p.id for p in self.room.players.values() if p.connected])[0]
        self._new_round(first)

    def play(self, player_id: str, letter: str) -> None:
        if self.room.phase != "turn":
            raise GameError("No es momento de jugar")
        if player_id != self.turn_id:
            raise GameError("No es tu turno")
        if letter not in LETTERS:
            raise GameError("Esa letra no existe")
        if letter in self.used:
            raise GameError("Esa letra ya se usó")
        self.used.append(letter)
        self.room.players[player_id].words += 1
        self.last_play = {"playerId": player_id, "letter": letter}
        self.verdict = None
        if len(self.used) == len(LETTERS):
            everyone = [p.id for p in self.room.players.values() if p.connected]
            self._end_round(everyone, "letters")
        else:
            self._pass_turn()

    def start_challenge(self, player_id: str) -> None:
        if self.room.phase != "turn" or not self.last_play:
            raise GameError("No hay nada que reclamar")
        if player_id not in self.room.players:
            raise GameError("No estás en esta sala")
        author = self.last_play["playerId"]
        if player_id == author:
            raise GameError("No puedes reclamar tu propia palabra")
        self.challenge = {"challengerId": player_id, "authorId": author, "letter": self.last_play["letter"]}
        self.ballots = {player_id: False}
        self.room.players[player_id].challenges += 1
        self.room.phase = "challenge"
        self._set_timer(CHALLENGE_SECONDS)
        self._resolve_if_complete()

    def judge(self, player_id: str, valid: bool) -> None:
        if self.room.phase != "challenge" or not self.challenge:
            raise GameError("No hay votación")
        if player_id not in self.room.players:
            raise GameError("No estás en esta sala")
        if player_id == self.challenge["authorId"]:
            raise GameError("Tú dijiste la palabra: no puedes votar")
        if player_id in self.ballots:
            raise GameError("Ya votaste")
        self.ballots[player_id] = valid
        self._resolve_if_complete()

    def expire(self) -> None:
        """Se acabó el tiempo de la fase actual."""
        if self.room.phase == "turn":
            self._end_round([self.turn_id] if self.turn_id else [], "timeout")
        elif self.room.phase == "challenge":
            self._resolve()
        elif self.room.phase == "round_end":
            if self.room.round >= self.total_rounds:
                self.room.phase = "finished"
                self.room.deadline = None
            else:
                self._new_round(self.outcome["starterId"])

    def on_disconnect(self, player_id: str) -> None:
        if self.room.phase == "challenge":
            self._resolve_if_complete()
        elif self.room.phase == "turn" and player_id == self.turn_id:
            self._pass_turn()

    # --- Internos ---

    def _set_timer(self, seconds: float) -> None:
        self.room.deadline = time.monotonic() + seconds

    def _next_after(self, player_id: str) -> str:
        """El siguiente jugador conectado, en el orden en que entraron."""
        order = list(self.room.players)
        start = order.index(player_id)
        for step in range(1, len(order) + 1):
            candidate = order[(start + step) % len(order)]
            if self.room.players[candidate].connected:
                return candidate
        return player_id

    def _pass_turn(self) -> None:
        self.turn_id = self._next_after(self.turn_id)
        self._set_timer(self._turn_seconds)

    def _new_round(self, starter_id: str) -> None:
        self.room.round += 1
        self.category = self._categories[self.room.round - 1]
        self.used = []
        self.last_play = self.challenge = self.verdict = self.outcome = None
        self.turn_id = starter_id if self.room.players[starter_id].connected else self._next_after(starter_id)
        self.room.phase = "turn"
        self._set_timer(self._turn_seconds)

    def _end_round(self, drinkers: list[str], reason: str) -> None:
        for player_id in drinkers:
            self.room.players[player_id].drinks += 1
        # Quien perdió empieza la siguiente ronda.
        starter = drinkers[0] if reason == "timeout" and drinkers else self._next_after(self.turn_id)
        self.outcome = {"drinkers": drinkers, "reason": reason, "starterId": starter}
        self.room.phase = "round_end"
        self._set_timer(self._round_end_seconds)

    def _eligible(self) -> list[Player]:
        author = self.challenge["authorId"]
        return [p for p in self.room.players.values() if p.connected and p.id != author]

    def _resolve_if_complete(self) -> None:
        if all(p.id in self.ballots for p in self._eligible()):
            self._resolve()

    def _resolve(self) -> None:
        # La palabra se anula solo si la mayoría de quienes pueden votar dice que no.
        noes = sum(not valid for valid in self.ballots.values())
        rejected = noes * 2 > max(len(self._eligible()), 1)
        author = self.room.players[self.challenge["authorId"]]
        if rejected:
            drinker = author
            self.used.remove(self.challenge["letter"])
            author.words -= 1
            author.words_rejected += 1
        else:
            drinker = self.room.players[self.challenge["challengerId"]]
        drinker.drinks += 1
        self.verdict = {"drinkerId": drinker.id, "rejected": rejected, "letter": self.challenge["letter"]}
        self.last_play = self.challenge = None
        self.room.phase = "turn"
        if not self.room.players[self.turn_id].connected:
            self.turn_id = self._next_after(self.turn_id)
        self._set_timer(self._turn_seconds)

    # --- Estado público ---

    def to_state(self) -> dict:
        return {
            "category": self.category,
            "letters": LETTERS,
            "used": self.used,
            "turnId": self.turn_id,
            "lastPlay": self.last_play,
            "challenge": self.challenge and {**self.challenge, "voted": list(self.ballots)},
            "verdict": self.verdict,
            "outcome": self.outcome and {"drinkers": self.outcome["drinkers"], "reason": self.outcome["reason"]},
        }
