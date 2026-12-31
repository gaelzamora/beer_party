import json

import pytest

from app.game.room import RESULTS_SECONDS, VOTE_SECONDS, GameError, Room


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
    assert state["players"][0] == {"id": a, "name": "P0", "connected": True, "hasVoted": True}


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
