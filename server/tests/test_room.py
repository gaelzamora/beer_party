import json

import pytest

from app.game.errors import GameError
from app.game.room import RESULTS_SECONDS, VOTE_SECONDS, Room


def make_room(n=3, total_rounds=3):
    room = Room("ABCD", ["q1", "q2", "q3"], total_rounds, shuffle=list)
    ids = [room.join(f"P{i}").id for i in range(n)]
    return room, ids


def test_join_normalizes_name():
    room, _ = make_room(0)
    assert room.join("  Juan   Pérez ").name == "Juan Pérez"


@pytest.mark.parametrize("name", ["   ", "x" * 17, "p0"])
def test_join_rejects_invalid_or_duplicate_names(name):
    room, _ = make_room(1)
    with pytest.raises(GameError):
        room.join(name)


def test_needs_three_players():
    room, _ = make_room(2)
    with pytest.raises(GameError, match="al menos 3"):
        room.start()


def test_leaving_the_lobby_removes_player():
    room, ids = make_room()
    room.disconnect(ids[0])
    assert len(room.players) == 2


def test_voting_closes_when_everyone_voted():
    room, (a, b, c) = make_room()
    room.start()
    room.vote(a, b)
    room.vote(b, b)
    assert room.phase == "voting"
    room.vote(c, a)
    assert room.phase == "results"
    assert room.results == [{"playerId": b, "votes": 2}, {"playerId": a, "votes": 1}]
    assert room.losers == [b]


def test_tie_makes_all_tied_players_drink():
    room, (a, b, c, d) = make_room(4)
    room.start()
    for voter, target in [(a, b), (b, a), (c, a), (d, b)]:
        room.vote(voter, target)
    assert sorted(room.losers) == sorted([a, b])


def test_rejects_double_vote_and_unknown_target():
    room, (a, b, _) = make_room()
    room.start()
    with pytest.raises(GameError, match="no existe"):
        room.vote(a, "nadie")
    room.vote(a, b)
    with pytest.raises(GameError, match="Ya votaste"):
        room.vote(a, b)


def test_mid_game_only_existing_players_can_reconnect():
    room, ids = make_room()
    room.start()
    with pytest.raises(GameError, match="ya empezó"):
        room.join("Nuevo")
    room.disconnect(ids[0])
    back = room.join("", ids[0])
    assert back.id == ids[0] and back.connected


def test_last_missing_voter_disconnecting_closes_voting():
    room, (a, b, c) = make_room()
    room.start()
    room.vote(a, b)
    room.vote(b, a)
    room.disconnect(c)
    assert room.phase == "results"


def test_nobody_voted_nobody_drinks():
    room, _ = make_room()
    room.start()
    room.next()
    assert room.losers == []


def test_game_finishes_and_can_restart():
    room, _ = make_room(total_rounds=2)
    room.start()
    for _ in range(4):
        room.next()
    assert room.phase == "finished"
    room.start()
    assert (room.phase, room.round) == ("voting", 1)


def test_deck_refills_when_rounds_exceed_questions():
    room, _ = make_room(total_rounds=5)
    room.start()
    for _ in range(8):
        room.next()
    assert (room.phase, room.round) == ("voting", 5)
    assert room.question


def test_public_state_hides_secrets():
    room, (a, b, _) = make_room()
    room.start()
    room.vote(a, b)
    state = room.to_state()
    assert room.host_key not in json.dumps(state)
    assert state["players"][0] == {"id": a, "name": "P0", "connected": True, "hasVoted": True, "questionsSent": 0}


def test_each_timed_phase_has_a_countdown():
    room, _ = make_room(total_rounds=1)
    assert room.to_state()["secondsLeft"] is None
    room.start()
    assert VOTE_SECONDS - 1 < room.to_state()["secondsLeft"] <= VOTE_SECONDS
    room.next()
    assert RESULTS_SECONDS - 1 < room.to_state()["secondsLeft"] <= RESULTS_SECONDS
    room.next()
    assert room.to_state()["secondsLeft"] is None


def test_questions_do_not_repeat_across_games():
    room, _ = make_room(total_rounds=1)
    seen = []
    for _ in range(3):
        room.start()
        seen.append(room.question)
        room.next()
        room.next()
    assert sorted(seen) == ["q1", "q2", "q3"]


def test_player_questions_show_up_in_the_next_game():
    room, (a, b, _) = make_room(total_rounds=3)
    room.add_question(a, "  ¿Quién es más probable que   llore hoy? ")
    room.add_question(b, "pierda los zapatos")
    assert room.to_state()["customCount"] == 2
    room.start()
    seen = []
    for _ in range(3):
        seen.append(room.question)
        room.next()
        room.next()
    assert {"llore hoy", "pierda los zapatos"} <= set(seen)
    assert room.to_state()["customCount"] == 0


def test_question_limits():
    room, (a, b, _) = make_room()
    for bad in ["ab", "x" * 101]:
        with pytest.raises(GameError):
            room.add_question(a, bad)
    for i in range(3):
        room.add_question(a, f"pregunta {i}")
    with pytest.raises(GameError, match="Máximo 3"):
        room.add_question(a, "una más")
    with pytest.raises(GameError, match="ya está"):
        room.add_question(b, "PREGUNTA 0")
    room.start()
    with pytest.raises(GameError, match="antes de empezar"):
        room.add_question(b, "tarde")


def test_summary_counts_the_whole_game_and_resets():
    room, (a, b, c) = make_room(total_rounds=2)
    room.start()
    assert room.to_state()["summary"] is None
    for voter, target in [(a, b), (b, b), (c, a)]:
        room.vote(voter, target)
    room.next()  # ronda 2
    room.vote(a, b)
    room.next()  # se acaba el tiempo: b y c no votaron
    room.next()  # fin

    summary = room.to_state()["summary"]
    assert summary["ranking"][0] == {"playerId": b, "drinks": 2, "score": 3}
    titles = {t["title"]: t["playerIds"] for t in summary["titles"]}
    assert titles["Alma del desmadre"] == [b]
    assert titles["Narcisista"] == [b]
    assert titles["Lee mentes"] == [a]
    assert titles["Se quedó dormido"] == [b, c]
    assert titles["El santo de la noche"] == [c]

    room.start()
    room.next()
    room.next()
    room.next()
    room.next()
    assert all(r["drinks"] == 0 for r in room.to_state()["summary"]["ranking"])


@pytest.mark.parametrize("level, expected_spicy", [("normal", 0), ("picante", 4), ("mezclado", 2)])
def test_level_decides_which_questions_come_out(level, expected_spicy):
    room = Room("ABCD", [f"n{i}" for i in range(9)], 4, spicy_questions=[f"s{i}" for i in range(9)])
    for i in range(3):
        room.join(f"P{i}")
    room.configure(level, False)
    room.start()
    seen = []
    for _ in range(4):
        seen.append(room.question)
        room.next()
        room.next()
    assert sum(q.startswith("s") for q in seen) == expected_spicy
    assert len(set(seen)) == 4


def test_random_mode_rejects_player_questions():
    room, (a, _, _) = make_room()
    room.configure("normal", False)
    with pytest.raises(GameError, match="aleatorias"):
        room.add_question(a, "llore hoy")
    room.start()
    with pytest.raises(GameError, match="antes de empezar"):
        room.configure("picante", True)


@pytest.mark.parametrize(
    "twist, drinks", [(None, [0, 1, 0]), ("doble", [0, 2, 0]), ("traicion", [1, 0, 1]), ("compartido", [0, 1, 0])]
)
def test_special_rounds_change_who_drinks(twist, drinks):
    room = Room("ABCD", ["q1", "q2"], pick_twist=lambda: twist)
    a, b, c = (room.join(f"P{i}").id for i in range(3))
    room.start()
    for voter, target in [(a, b), (b, a), (c, b)]:
        room.vote(voter, target)
    assert [room.players[i].drinks for i in (a, b, c)] == drinks


def test_shared_drink_lets_only_the_loser_pick_once():
    room = Room("ABCD", ["q1", "q2"], pick_twist=lambda: "compartido")
    a, b, c = (room.join(f"P{i}").id for i in range(3))
    room.start()
    for voter in (a, b, c):
        room.vote(voter, b)
    with pytest.raises(GameError, match="No te toca"):
        room.pick(a, c)
    with pytest.raises(GameError, match="otra persona"):
        room.pick(b, b)
    room.pick(b, c)
    assert room.players[c].drinks == 1
    with pytest.raises(GameError, match="Ya elegiste"):
        room.pick(b, a)


def kiss_room(size=2):
    room = Room("ABCD", ["q1", "q2"], shuffle=list, pick_kiss=lambda: size)
    ids = [room.join(f"P{i}").id for i in range(4)]
    room.configure("picante", False, "likely", True)
    room.start()
    a, b, c, d = ids
    for voter, target in [(a, b), (b, c), (c, b), (d, b)]:
        room.vote(voter, target)
    return room, ids


def test_kiss_dares_are_off_by_default():
    room = Room("ABCD", ["q1"], pick_kiss=lambda: 2)
    for i in range(3):
        room.join(f"P{i}")
    room.start()
    assert room.twist is None


def test_most_voted_get_the_dare_and_whoever_passes_drinks():
    room, (a, b, c, _) = kiss_room()
    assert room.kiss["playerIds"] == [b, c]
    with pytest.raises(GameError, match="No tienes"):
        room.answer_kiss(a, True)
    room.answer_kiss(b, True)
    assert room.to_state()["kiss"] == {"playerIds": [b, c], "answered": [b], "passed": None}
    room.answer_kiss(c, False)
    assert room.drinkers == [c]
    assert (room.players[b].drinks, room.players[c].drinks) == (0, 1)


def test_three_way_dare_fills_with_others_and_silence_counts_as_pass():
    room, (_, b, c, _) = kiss_room(3)
    assert len(room.kiss["playerIds"]) == 3
    room.answer_kiss(b, True)
    room.next()
    assert room.phase == "results"
    assert b not in room.kiss["passed"] and c in room.kiss["passed"]
    room.next()
    assert room.phase == "voting"
