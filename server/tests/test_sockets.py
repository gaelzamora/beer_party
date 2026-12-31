"""Flujo completo contra un servidor real en un puerto libre."""

import asyncio

import aiohttp
import pytest
import socketio
import uvicorn

from app.main import create_app


@pytest.fixture
async def connect_to():
    """Levanta un servidor al llamarlo y devuelve su URL."""
    running = []

    async def _start(**options):
        server = uvicorn.Server(
            uvicorn.Config(create_app(total_rounds=1, pick_twist=lambda: None, pick_kiss=lambda: 0, **options), port=0, log_level="warning")
        )
        running.append((server, asyncio.create_task(server.serve())))
        while not server.started:
            await asyncio.sleep(0.01)
        return f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"

    yield _start

    for server, task in running:
        server.should_exit = True
        await task


@pytest.fixture
async def connect(connect_to):
    url = await connect_to(vote_seconds=1, results_seconds=0.2)
    clients = []

    async def _connect():
        client = socketio.AsyncClient()
        client.states = []
        client.on("room:state", client.states.append)
        await client.connect(url, transports=["websocket"])
        clients.append(client)
        return client

    yield _connect

    for client in clients:
        await client.disconnect()


async def wait_for_phase(client, phase):
    async with asyncio.timeout(2):
        while not (client.states and client.states[-1]["phase"] == phase):
            await asyncio.sleep(0.01)
    return client.states[-1]


async def test_full_round(connect):
    host = await connect()
    created = await host.call("host:create")
    players = [await connect() for _ in range(3)]
    ids = []
    for i, p in enumerate(players):
        res = await p.call("player:join", {"code": created["code"].lower(), "name": f"P{i}"})
        ids.append(res["playerId"])

    assert await host.call("host:start") == {"ok": True}
    assert (await wait_for_phase(host, "voting"))["question"]

    for player, target in zip(players, [ids[2], ids[2], ids[0]]):
        assert await player.call("player:vote", {"targetId": target}) == {"ok": True}
    assert (await wait_for_phase(host, "results"))["losers"] == [ids[2]]

    # Sin que nadie toque nada, la partida avanza sola.
    await wait_for_phase(host, "finished")


async def test_time_runs_out_without_votes(connect):
    host = await connect()
    created = await host.call("host:create")
    for i in range(3):
        player = await connect()
        await player.call("player:join", {"code": created["code"], "name": f"P{i}"})
    await host.call("host:start")
    assert (await wait_for_phase(host, "results"))["losers"] == []
    await wait_for_phase(host, "finished")


async def test_player_cannot_use_host_actions(connect):
    host, player = await connect(), await connect()
    created = await host.call("host:create")
    await player.call("player:join", {"code": created["code"], "name": "Tramposo"})
    res = await player.call("host:start")
    assert res == {"ok": False, "error": "No eres el host de una sala"}


async def test_rejects_unknown_code_and_bad_payload(connect):
    player = await connect()
    assert not (await player.call("player:join", {"code": "ZZZZ", "name": "Ana"}))["ok"]
    res = await player.call("player:join", {"code": 123})
    assert res == {"ok": False, "error": "Datos inválidos"}


async def test_host_can_resume_with_key(connect):
    host = await connect()
    created = await host.call("host:create")
    await host.disconnect()
    again = await connect()
    bad = await again.call("host:resume", {"code": created["code"], "hostKey": "malo"})
    assert not bad["ok"]
    good = {"code": created["code"], "hostKey": created["hostKey"]}
    assert await again.call("host:resume", good) == {"ok": True}


async def test_only_allowed_origins_can_connect(monkeypatch, connect_to):
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://fiesta.vercel.app/")
    url = await connect_to()
    async with aiohttp.ClientSession() as http:
        client = socketio.AsyncClient(http_session=http)
        await client.connect(url, headers={"Origin": "https://fiesta.vercel.app"}, transports=["websocket"])
        await client.disconnect()
        with pytest.raises(socketio.exceptions.ConnectionError):
            await socketio.AsyncClient(http_session=http).connect(
                url, headers={"Origin": "https://otro.com"}, transports=["websocket"]
            )


async def test_host_can_also_play(connect):
    host = await connect()
    created = await host.call("host:create")
    me = await host.call("player:join", {"code": created["code"], "name": "Host"})
    for i in range(2):
        player = await connect()
        await player.call("player:join", {"code": created["code"], "name": f"P{i}"})

    # Sigue siendo host después de unirse, y también puede votar.
    assert await host.call("host:start") == {"ok": True}
    assert await host.call("player:vote", {"targetId": me["playerId"]}) == {"ok": True}
    assert (await wait_for_phase(host, "results"))["losers"] == [me["playerId"]]


async def test_player_can_add_a_question(connect):
    host, player = await connect(), await connect()
    created = await host.call("host:create")
    await player.call("player:join", {"code": created["code"], "name": "Ana"})
    assert await player.call("player:question", {"text": "se duerma primero"}) == {"ok": True}
    async with asyncio.timeout(2):
        while host.states[-1]["customCount"] != 1:
            await asyncio.sleep(0.01)
    assert not (await host.call("player:question", {"text": "sin ser jugador"}))["ok"]


async def test_only_the_host_changes_the_mode(connect):
    host, player = await connect(), await connect()
    created = await host.call("host:create")
    await player.call("player:join", {"code": created["code"], "name": "Ana"})
    settings = {"level": "picante", "allowCustom": False}
    assert not (await player.call("host:settings", settings))["ok"]
    assert await host.call("host:settings", settings) == {"ok": True}
    async with asyncio.timeout(2):
        while player.states[-1]["level"] != "picante":
            await asyncio.sleep(0.01)
    assert not (await host.call("host:settings", {"level": "extremo", "allowCustom": True}))["ok"]


async def test_basta_turn_over_sockets(connect):
    host = await connect()
    created = await host.call("host:create")
    players = {}
    for i in range(3):
        client = await connect()
        res = await client.call("player:join", {"code": created["code"], "name": f"P{i}"})
        players[res["playerId"]] = client
    assert await host.call("host:settings", {"level": "normal", "allowCustom": True, "game": "basta"}) == {"ok": True}
    assert await host.call("host:start") == {"ok": True}
    turn = (await wait_for_phase(host, "turn"))["basta"]["turnId"]
    assert await players[turn].call("player:letter", {"letter": "A"}) == {"ok": True}
    other = players[turn]
    assert not (await other.call("player:challenge"))["ok"]
    challenger = next(c for pid, c in players.items() if pid != turn)
    assert await challenger.call("player:challenge") == {"ok": True}
    await wait_for_phase(host, "challenge")
    assert not (await challenger.call("player:judge", {"valid": "no"}))["ok"]
