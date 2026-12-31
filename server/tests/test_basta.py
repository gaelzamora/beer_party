import pytest

from app.game.basta import BASTA_ROUNDS, LETTERS
from app.game.errors import GameError
from app.game.room import Room


def make_basta(n=3):
    room = Room("ABCD", ["q"], shuffle=list)
    ids = [room.join(f"P{i}").id for i in range(n)]
    room.configure("normal", True, "basta")
    room.start()
    return room, ids


def test_letters_get_locked_and_turn_passes():
    room, (a, b, c) = make_basta()
    assert room.basta.turn_id == a
    room.play_letter(a, "A")
    assert room.basta.turn_id == b
    with pytest.raises(GameError, match="No es tu turno"):
        room.play_letter(a, "B")
    with pytest.raises(GameError, match="ya se usó"):
        room.play_letter(b, "A")
    with pytest.raises(GameError, match="no existe"):
        room.play_letter(b, "Z")


def test_running_out_of_time_makes_you_drink_and_start_next_round():
    room, (a, b, _) = make_basta()
    room.play_letter(a, "A")
    room.next()
    assert room.phase == "round_end"
    assert room.to_state()["basta"]["outcome"] == {"drinkers": [b], "reason": "timeout"}
    room.next()
    assert (room.phase, room.round, room.basta.turn_id, room.basta.used) == ("turn", 2, b, [])


def test_rejected_word_frees_letter_and_author_drinks():
    room, (a, b, c) = make_basta()
    room.play_letter(a, "A")
    with pytest.raises(GameError, match="tu propia"):
        room.challenge_word(a)
    room.challenge_word(b)
    with pytest.raises(GameError, match="no puedes votar"):
        room.judge_word(a, True)
    room.judge_word(c, False)
    assert room.phase == "turn"
    assert room.basta.used == []
    assert room.players[a].drinks == 1
    assert room.basta.turn_id == b


def test_upheld_word_makes_challenger_drink():
    room, (a, b, c) = make_basta()
    room.play_letter(a, "A")
    room.challenge_word(b)
    room.judge_word(c, True)  # Empate 1 a 1: la palabra vale.
    assert room.basta.used == ["A"]
    assert (room.players[a].drinks, room.players[b].drinks) == (0, 1)


def test_silent_voters_do_not_reject_a_word():
    room, (a, b, _, _) = make_basta(4)
    room.play_letter(a, "A")
    room.challenge_word(b)
    room.next()  # Se acaba el tiempo con un solo "no" de tres posibles.
    assert room.players[b].drinks == 1


def test_using_every_letter_makes_everyone_drink():
    room, _ = make_basta()
    for letter in LETTERS:
        room.play_letter(room.basta.turn_id, letter)
    assert room.basta.outcome["reason"] == "letters"
    assert [p.drinks for p in room.players.values()] == [1, 1, 1]


def test_disconnected_player_is_skipped():
    room, (a, b, c) = make_basta()
    room.disconnect(a)
    assert room.basta.turn_id == b
    room.play_letter(b, "A")
    room.play_letter(c, "B")
    assert room.basta.turn_id == b


def test_full_game_has_summary_and_can_switch_back():
    room, _ = make_basta()
    for _ in range(BASTA_ROUNDS * 2):
        room.next()
    state = room.to_state()
    assert state["phase"] == "finished"
    assert state["summary"]["column"] == "Palabras"
    assert sum(r["drinks"] for r in state["summary"]["ranking"]) == BASTA_ROUNDS
    room.configure("normal", True, "likely")
    assert room.to_state()["summary"]["column"] == "Palabras"  # El resumen es de lo que se jugó.
    room.start()
    assert (room.phase, room.basta) == ("voting", None)
