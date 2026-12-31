"""Lógica pura de "¿Quién es más probable que...?".

No sabe nada de sockets, así que se puede probar con tests unitarios.
Fases: lobby -> voting -> results -> voting -> ... -> finished -> (start) voting
"""

import random
import re
import secrets
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from .basta import BASTA_ROUNDS, ROUND_END_SECONDS, TURN_SECONDS, Basta
from .errors import GameError

MIN_PLAYERS = 3
MAX_PLAYERS = 12
MAX_NAME_LENGTH = 16
VOTE_SECONDS = 10
RESULTS_SECONDS = 5
MAX_QUESTIONS_PER_PLAYER = 3
MAX_QUESTION_LENGTH = 100
MAX_CUSTOM_QUESTIONS = 50
LEVELS = ("normal", "picante", "mezclado")
GAMES = ("likely", "basta")
# Rondas especiales de "¿Quién es más probable?".
TWISTS = ("doble", "compartido", "traicion")
TWIST_CHANCE = 0.3
PICK_EXTRA_SECONDS = 4  # Tiempo extra de resultados para elegir compañero de trago.


@dataclass
class Player:
    id: str
    name: str
    connected: bool = True
    questions_sent: int = 0  # Preguntas propias enviadas para la siguiente partida.
    # Estadísticas de la partida en curso.
    drinks: int = 0
    votes_received: int = 0
    self_votes: int = 0
    majority_votes: int = 0  # Veces que votó por quien terminó tomando.
    missed_votes: int = 0
    words: int = 0
    words_rejected: int = 0
    challenges: int = 0


def _shuffled(items: list[str]) -> list[str]:
    return random.sample(items, len(items))


def random_twist() -> str | None:
    return random.choice(TWISTS) if random.random() < TWIST_CHANCE else None


class Room:
    def __init__(
        self,
        code: str,
        questions: list[str],
        total_rounds: int = 10,
        shuffle: Callable[[list[str]], list[str]] = _shuffled,
        vote_seconds: float = VOTE_SECONDS,
        results_seconds: float = RESULTS_SECONDS,
        spicy_questions: list[str] | None = None,
        categories: dict[str, list[str]] | None = None,
        turn_seconds: float = TURN_SECONDS,
        round_end_seconds: float = ROUND_END_SECONDS,
        pick_twist: Callable[[], str | None] = lambda: None,
    ) -> None:
        if not questions:
            raise ValueError("Se necesita al menos una pregunta")
        self.code = code
        self.host_key = secrets.token_urlsafe(16)
        self.last_activity = time.monotonic()
        self.phase = "lobby"
        self.players: dict[str, Player] = {}
        # Cuándo termina la fase actual (reloj monotónico). None si no hay cuenta regresiva.
        self.deadline: float | None = None
        self._vote_seconds = vote_seconds
        self._results_seconds = results_seconds
        self.round = 0
        self.total_rounds = total_rounds
        self.question: str | None = None
        self.votes: dict[str, str] = {}  # votante -> votado
        self.results: list[dict] | None = None
        self.losers: list[str] = []
        self.level = "mezclado"
        self.allow_custom = True  # Si los jugadores pueden escribir preguntas.
        self._questions = {"normal": list(questions), "picante": list(spicy_questions or questions)}
        # Un mazo por nivel: cambiar de modo no hace que se repitan preguntas.
        self._decks: dict[str, list[str]] = {"normal": [], "picante": []}
        self._custom: list[str] = []  # Preguntas de los jugadores que aún no salen.
        self._game_questions: list[str] = []
        self.shuffle = shuffle
        self.game = "likely"  # Juego elegido para la siguiente partida.
        self.basta: Basta | None = None  # Partida de Basta en curso o recién terminada.
        self._categories = categories or {"normal": ["Animales"], "picante": ["Apodos"]}
        self._category_decks: dict[str, list[str]] = {"normal": [], "picante": []}
        self._turn_seconds = turn_seconds
        self._round_end_seconds = round_end_seconds
        self._pick_twist = pick_twist
        self.twist: str | None = None
        self.drinkers: list[str] = []
        self.picks: dict[str, str] = {}  # perdedor -> con quién comparte el trago

    def join(self, raw_name: str, player_id: str | None = None) -> Player:
        """Agrega un jugador nuevo o reconecta uno existente (si manda su id)."""
        self._touch()

        if player_id and (existing := self.players.get(player_id)):
            existing.connected = True
            return existing

        if self.phase != "lobby":
            raise GameError("La partida ya empezó")

        name = " ".join(raw_name.split())
        if not name:
            raise GameError("Escribe tu nombre")
        if len(name) > MAX_NAME_LENGTH:
            raise GameError(f"El nombre puede tener máximo {MAX_NAME_LENGTH} caracteres")
        if len(self.players) >= MAX_PLAYERS:
            raise GameError("La sala está llena")
        if any(p.name.casefold() == name.casefold() for p in self.players.values()):
            raise GameError("Ese nombre ya está en uso")

        player = Player(id=secrets.token_urlsafe(12), name=name)
        self.players[player.id] = player
        return player

    def disconnect(self, player_id: str) -> None:
        player = self.players.get(player_id)
        if not player:
            return
        self._touch()

        if self.phase == "lobby":
            # En el lobby no tiene caso guardar el lugar.
            del self.players[player_id]
            return

        player.connected = False
        if self.basta:
            self.basta.on_disconnect(player_id)
        # Si solo faltaba su voto, no dejamos a todos esperando.
        if self.phase == "voting" and self._all_connected_voted():
            self._close_voting()

    def start(self) -> None:
        self._touch()
        if self.phase not in ("lobby", "finished"):
            raise GameError("La partida ya está en curso")
        if sum(p.connected for p in self.players.values()) < MIN_PLAYERS:
            raise GameError(f"Se necesitan al menos {MIN_PLAYERS} jugadores")
        self.round = 0
        self.votes.clear()
        for player in self.players.values():
            player.drinks = player.votes_received = player.self_votes = 0
            player.majority_votes = player.missed_votes = 0
            player.words = player.words_rejected = player.challenges = 0
        if self.game == "basta":
            categories = self._pick_mixed(self._categories, self._category_decks, BASTA_ROUNDS)
            self.basta = Basta(self, categories, self._turn_seconds, self._round_end_seconds)
            self.basta.start()
            return
        self.basta = None
        self._game_questions = self._pick_questions()
        for player in self.players.values():
            player.questions_sent = 0
        self._next_round()

    def configure(self, level: str, allow_custom: bool, game: str | None = None) -> None:
        self._touch()
        if self.phase not in ("lobby", "finished"):
            raise GameError("Solo puedes cambiar el modo antes de empezar")
        if level not in LEVELS:
            raise GameError("Ese nivel no existe")
        if game is not None:
            if game not in GAMES:
                raise GameError("Ese juego no existe")
            self.game = game
        self.level = level
        self.allow_custom = allow_custom

    def add_question(self, player_id: str, raw_text: str) -> None:
        self._touch()
        if self.phase not in ("lobby", "finished"):
            raise GameError("Solo puedes agregar preguntas antes de empezar")
        if not self.allow_custom:
            raise GameError("En esta partida las preguntas son aleatorias")
        player = self.players.get(player_id)
        if not player:
            raise GameError("No estás en esta sala")
        # La pantalla ya muestra el inicio de la frase: lo quitamos si lo repiten.
        text = " ".join(raw_text.split())
        text = re.sub(r"^¿?\s*qui[eé]n es m[aá]s probable que\s*", "", text, flags=re.IGNORECASE)
        text = text.strip("¿?. ")
        if len(text) < 3:
            raise GameError("La pregunta es muy corta")
        if len(text) > MAX_QUESTION_LENGTH:
            raise GameError(f"La pregunta puede tener máximo {MAX_QUESTION_LENGTH} caracteres")
        if player.questions_sent >= MAX_QUESTIONS_PER_PLAYER:
            raise GameError(f"Máximo {MAX_QUESTIONS_PER_PLAYER} preguntas por persona")
        if len(self._custom) >= MAX_CUSTOM_QUESTIONS:
            raise GameError("Ya hay demasiadas preguntas en espera")
        if any(q.casefold() == text.casefold() for q in self._custom):
            raise GameError("Esa pregunta ya está")
        self._custom.append(text)
        player.questions_sent += 1

    def vote(self, voter_id: str, target_id: str) -> None:
        self._touch()
        if self.phase != "voting":
            raise GameError("No es momento de votar")
        if voter_id not in self.players:
            raise GameError("No estás en esta sala")
        if target_id not in self.players:
            raise GameError("Ese jugador no existe")
        if voter_id in self.votes:
            raise GameError("Ya votaste")

        self.votes[voter_id] = target_id
        if self._all_connected_voted():
            self._close_voting()

    def play_letter(self, player_id: str, letter: str) -> None:
        self._touch()
        self._require_basta().play(player_id, letter)

    def challenge_word(self, player_id: str) -> None:
        self._touch()
        self._require_basta().start_challenge(player_id)

    def judge_word(self, player_id: str, valid: bool) -> None:
        self._touch()
        self._require_basta().judge(player_id, valid)

    def pick(self, player_id: str, target_id: str) -> None:
        """Ronda de castigo compartido: quien perdió elige quién toma con él."""
        self._touch()
        if self.phase != "results" or self.twist != "compartido" or player_id not in self.losers:
            raise GameError("No te toca elegir")
        if target_id not in self.players or target_id == player_id:
            raise GameError("Elige a otra persona")
        if player_id in self.picks:
            raise GameError("Ya elegiste")
        self.picks[player_id] = target_id
        self.players[target_id].drinks += 1

    def _require_basta(self) -> Basta:
        if not self.basta:
            raise GameError("No están jugando Basta")
        return self.basta

    def next(self) -> None:
        """Termina la fase actual: se llama cuando se acaba el tiempo."""
        self._touch()
        if self.basta and self.phase in ("turn", "challenge", "round_end"):
            self.basta.expire()
        elif self.phase == "voting":
            self._close_voting()
        elif self.phase == "results":
            if self.round >= self.total_rounds:
                self.phase = "finished"
                self.deadline = None
            else:
                self._next_round()
        else:
            raise GameError("No hay nada que avanzar")

    def to_state(self) -> dict:
        """Estado público. Nunca incluye el host_key ni quién votó por quién."""
        return {
            "code": self.code,
            "phase": self.phase,
            "players": [
                {
                    "id": p.id,
                    "name": p.name,
                    "connected": p.connected,
                    "hasVoted": p.id in self.votes,
                    "questionsSent": p.questions_sent,
                }
                for p in self.players.values()
            ],
            "round": self.round,
            "totalRounds": self.basta.total_rounds if self.basta else self.total_rounds,
            "question": self.question,
            "results": self.results,
            "losers": self.losers,
            "game": self.game,
            "twist": self.twist,
            "drinkers": self.drinkers,
            "picks": self.picks,
            "basta": self.basta.to_state() if self.basta and self.phase in ("turn", "challenge", "round_end") else None,
            # Solo la cantidad: las preguntas son anónimas y sorpresa.
            "customCount": len(self._custom),
            "level": self.level,
            "allowCustom": self.allow_custom,
            "summary": self._summary() if self.phase == "finished" else None,
            # Segundos restantes y no una hora fija: el reloj de cada celular puede estar mal.
            "secondsLeft": None if self.deadline is None else max(0.0, self.deadline - time.monotonic()),
        }

    def _pick_questions(self) -> list[str]:
        """Las de los jugadores entran primero; el resto sale de los mazos, según el nivel."""
        custom = self.shuffle(self._custom)[: self.total_rounds] if self.allow_custom else []
        for question in custom:
            self._custom.remove(question)
        rest = self._pick_mixed(self._questions, self._decks, self.total_rounds - len(custom))
        return self.shuffle(custom + rest)

    def _pick_mixed(self, source: dict[str, list[str]], decks: dict[str, list[str]], amount: int) -> list[str]:
        """Saca cartas según el nivel. Los mazos se conservan entre partidas para no repetir."""
        levels = self.shuffle(["normal", "picante"]) if self.level == "mezclado" else [self.level]
        picked = []
        for i in range(amount):
            level = levels[i % len(levels)]
            if not decks[level]:
                decks[level] = self.shuffle(source[level])
            picked.append(decks[level].pop())
        return picked

    def _summary(self) -> dict:
        players = list(self.players.values())

        def title(emoji: str, name: str, stat: str, detail: str) -> dict | None:
            best = max((getattr(p, stat) for p in players), default=0)
            if best == 0:
                return None
            winners = [p.id for p in players if getattr(p, stat) == best]
            return {"emoji": emoji, "title": name, "playerIds": winners, "detail": detail.format(best)}

        if self.basta:
            column, stat = "Palabras", "words"
            titles = [
                title("⚡", "Lengua rápida", "words", "Palabras dichas: {}"),
                title("🍺", "Se le traba la lengua", "drinks", "Veces que tomó: {}"),
                title("⚖️", "El juez", "challenges", "Reclamos: {}"),
                title("🤥", "Inventa palabras", "words_rejected", "Palabras anuladas: {}"),
            ]
        else:
            column, stat = "Votos", "votes_received"
            titles = [
                title("🔥", "Alma del desmadre", "votes_received", "Votos recibidos: {}"),
                title("🪞", "Narcisista", "self_votes", "Veces que votó por sí mismo: {}"),
                title("🔮", "Lee mentes", "majority_votes", "Veces que le atinó al más votado: {}"),
                title("😴", "Se quedó dormido", "missed_votes", "Rondas sin votar: {}"),
            ]
            # El santo solo tiene sentido si no todos recibieron los mismos votos.
            fewest = min((p.votes_received for p in players), default=0)
            if any(p.votes_received != fewest for p in players):
                saints = [p.id for p in players if p.votes_received == fewest]
                detail = f"Votos recibidos: {fewest}"
                titles.append({"emoji": "😇", "title": "El santo de la noche", "playerIds": saints, "detail": detail})

        ranking = sorted(players, key=lambda p: (-p.drinks, -getattr(p, stat)))
        return {
            "column": column,
            "ranking": [{"playerId": p.id, "drinks": p.drinks, "score": getattr(p, stat)} for p in ranking],
            "titles": [t for t in titles if t],
        }

    def _next_round(self) -> None:
        self.round += 1
        self.question = self._game_questions.pop(0)
        self.votes.clear()
        self.results = None
        self.losers = []
        self.drinkers = []
        self.picks = {}
        self.twist = self._pick_twist()
        self.phase = "voting"
        self.deadline = time.monotonic() + self._vote_seconds

    def _close_voting(self) -> None:
        ranking = Counter(self.votes.values()).most_common()
        self.results = [{"playerId": pid, "votes": n} for pid, n in ranking]
        # Empates: toman todos los que tengan el máximo.
        self.losers = [pid for pid, n in ranking if n == ranking[0][1]]
        for player in self.players.values():
            target = self.votes.get(player.id)
            if target is None:
                player.missed_votes += 1
                continue
            self.players[target].votes_received += 1
            player.self_votes += target == player.id
            player.majority_votes += target in self.losers
        if self.twist == "traicion":
            self.drinkers = [voter for voter, target in self.votes.items() if target in self.losers]
        else:
            self.drinkers = list(self.losers)
        for drinker in self.drinkers:
            self.players[drinker].drinks += 2 if self.twist == "doble" else 1
        self.phase = "results"
        extra = PICK_EXTRA_SECONDS if self.twist == "compartido" and self.losers else 0
        self.deadline = time.monotonic() + self._results_seconds + extra

    def _all_connected_voted(self) -> bool:
        connected = [p for p in self.players.values() if p.connected]
        return bool(connected) and all(p.id in self.votes for p in connected)

    def _touch(self) -> None:
        self.last_activity = time.monotonic()
