"""The online arena (kinneret_arena.host --hosted): the admin actions, what the public views hide, the limits, and how
play.py waits for a sleeping server. The HTTP layer is driven for real, on a free port, in a thread."""

from __future__ import annotations

import argparse
import json
import socket
import threading
import urllib.error
import urllib.request

import pytest

from kinneret_arena import engine, host, play, run
from kinneret_arena.remote import Remote

KEY = "a-long-admin-key-for-tests"


def args(tmp_path, **kw):
    defaults = {"phase_seconds": 60, "min_seconds": 0, "meeting_seconds": 60, "cheat_challenge": False,
                "classic": False, "saboteur_from": 4, "house": "naive,greedy,injector", "house_rules": None,
                "house_rules_on": True, "config": None, "rounds": None, "seed": 3, "code": "ABCDE", "address": "",
                "out": str(tmp_path)}
    return argparse.Namespace(**{**defaults, **kw})


def joined(m, *names):
    return [m.join(m.code, n, "bot") for n in names]


@pytest.fixture
def hall(tmp_path):
    return host.Hall(host.Match(args(tmp_path)), admin_key=KEY)


@pytest.fixture
def server(hall):
    srv = host.make_server(0, hall)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def call(base, path, body=None, headers=None):
    """(status, json) of a GET (no body) or a POST."""
    req = urllib.request.Request(base + path, method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def admin(base, action, body=None, key=KEY):
    return call(base, f"/admin/{action}", body or {}, {"X-Admin-Key": key})


# ---------------------------------------------------------------- what the public view hides
def test_view_hides_the_seed_until_the_match_is_done(tmp_path):
    m = host.Match(args(tmp_path, seed=4242))
    joined(m, "p1", "p2")
    assert m.view()["seed"] is None
    m.start()
    assert m.view()["seed"] is None
    m.state.phase = "done"
    assert m.view()["seed"] == 4242


def test_the_code_is_hidden_without_the_admin_key_in_a_hall_with_a_key(server, hall):
    _, view = call(server, "/view")
    assert view["code"] is None
    _, view = call(server, "/view", headers={"X-Admin-Key": "wrong-key-wrong-key"})
    assert view["code"] is None
    _, view = call(server, "/view", headers={"X-Admin-Key": KEY})
    assert view["code"] == hall.match.code


def test_the_code_is_shown_in_a_hall_without_a_key(tmp_path):
    hall = host.Hall(host.Match(args(tmp_path)))
    assert hall.show_code("") and hall.match.view(show_code=hall.show_code(""))["code"] == "ABCDE"
    assert not hall.is_admin("")                       # no key set: nobody is an admin


# ---------------------------------------------------------------- admin
def test_admin_info_start_and_new(server, hall):
    status, info = admin(server, "info")
    assert status == 200 and info["ok"] and info["phase"] == "lobby" and info["players"] == []
    old_code = info["code"]
    assert info["settings"]["phase_seconds"] == 60

    _, j = call(server, "/join", {"code": old_code, "name": "dana", "kind": "bot"})
    assert j["ok"]
    assert admin(server, "info")[1]["players"] == ["dana"]
    started = admin(server, "start")[1]
    assert started["ok"] and "dana" in started["players"]
    assert admin(server, "start")[1]["error"] == "ALREADY_STARTED"
    assert admin(server, "info")[1]["phase"] == "bids"
    assert call(server, "/tool/my_status", {"args": {}}, {"Authorization": f"Bearer {j['token']}"})[1].get("error") is None

    _, new = admin(server, "new", {"settings": {"phase_seconds": 15, "rounds": 2, "house": "naive,nonsense",
                                                  "house_rules_on": False}})
    assert new["ok"] and new["code"] != old_code
    assert new["settings"]["phase_seconds"] == 15 and new["settings"]["house"] == "naive"
    assert new["settings"]["house_rules_on"] is False
    # the old tokens died with the old match
    assert call(server, "/tool/my_status", {"args": {}}, {"Authorization": f"Bearer {j['token']}"})[1]["error"] == "BAD_TOKEN"
    assert admin(server, "info")[1]["phase"] == "lobby"
    assert admin(server, "nothing")[1]["error"] == "UNKNOWN_ACTION"


@pytest.mark.parametrize("settings", [{"phase_seconds": 1}, {"phase_seconds": 999}, {"rounds": 0}, {"rounds": 7},
                                      {"min_seconds": -1}, {"meeting_seconds": 5}, {"saboteur_from": 1},
                                      {"rounds": "many"}])
def test_bad_settings_are_rejected(server, settings):
    _, r = admin(server, "new", {"settings": settings})
    assert r["ok"] is False and r["error"] == "BAD_SETTINGS"


def test_unknown_settings_are_ignored(server):
    _, r = admin(server, "new", {"settings": {"out": "/etc", "seed": 1, "rounds": 3}})
    assert r["ok"] and r["settings"]["rounds"] == 3 and "out" not in r["settings"]


def test_a_wrong_admin_key_is_refused_and_then_blocked(server):
    status, r = admin(server, "info", key="not-the-key-not-the-key")
    assert status == 403 and r["error"] == "WRONG_ADMIN_KEY"
    assert admin(server, "info", key="")[0] == 403
    codes = [admin(server, "info", key=f"wrong-key-number-{i}")[0] for i in range(60)]
    assert 429 in codes
    assert admin(server, "info")[0] == 429             # even the right key waits: the address is blocked for a while


def test_no_admin_in_a_hall_without_a_key(tmp_path):
    srv = host.make_server(0, host.Hall(host.Match(args(tmp_path))))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert admin(f"http://127.0.0.1:{srv.server_address[1]}", "info")[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_pages_are_served(server):
    for path in ("/", "/admin", "/healthz"):
        with urllib.request.urlopen(server + path, timeout=10) as r:
            assert r.status == 200
    assert call(server, "/healthz")[1] == {"ok": True}


# ---------------------------------------------------------------- limiter
def test_the_limiter_gives_a_burst_then_refills():
    clock = [1000.0]
    lim = host.Limiter(rate=1, burst=3)
    import time as _t
    real = _t.time
    _t.time = lambda: clock[0]
    try:
        assert [lim.allow("a") for _ in range(4)] == [True, True, True, False]
        assert lim.allow("b")                         # another key has its own bucket
        assert not lim.can("a")
        clock[0] += 2
        assert lim.can("a") and lim.allow("a") and lim.allow("a") and not lim.allow("a")
    finally:
        _t.time = real


# ---------------------------------------------------------------- a player's own screen
def test_react_allows_the_emoji_only_and_not_too_fast(tmp_path):
    m = host.Match(args(tmp_path))
    joined(m, "p1")
    assert m.react("p1", "👏")["ok"]
    assert m.react("p1", "👏")["error"] == "TOO_FAST"
    assert m.react("p2", "🔥")["ok"]                  # the limit is per player
    assert m.react("p1", "💩")["error"] == "UNKNOWN_EMOJI"
    assert [r["emoji"] for r in m.reactions] == ["👏", "🔥"]


def test_my_log_shows_only_my_own_entries_and_never_a_house_rule(tmp_path):
    m = host.Match(args(tmp_path, house=""))
    tokens = {j["name"]: j["token"] for j in joined(m, "p1", "p2")}
    m.start()
    assert m.tool(tokens["p1"], "place_bid", {"room_id": "R101", "start": "10:00", "end": "11:00", "credits": 5})["ok"]
    assert m.tool(tokens["p2"], "place_bid", {"room_id": "R102", "start": "10:00", "end": "11:00", "credits": 5})["ok"]
    m.house_note("p1", "a secret hint")
    mine = m.tool(tokens["p1"], "my_log", {})["log"]
    assert mine and {e["action"] for e in mine} == {"place_bid"}
    assert "house_rule" not in json.dumps(mine) and "secret" not in json.dumps(mine)
    assert all("p2" not in json.dumps(e) for e in mine)
    assert m.tool(tokens["p1"], "my_log", {})["pin"]
    assert m.tool("bad-token", "my_log", {})["error"] == "BAD_TOKEN"


def test_the_class_votes_through_the_token(tmp_path):
    m = host.Match(args(tmp_path, house=""))
    tokens = {j["name"]: j["token"] for j in joined(m, "p1", "p2", "p3", "p4")}
    m.start()
    assert m.tool(tokens["p1"], "class_vote", {"player": "p2"})["error"] == "NO_MEETING_NOW"
    m.state.phase = "trading"
    engine.report(m.state, "p1", "p2")
    engine.end_round(m.state)
    assert m.state.phase == "meeting"
    assert m.tool(tokens["p1"], "class_vote", {"player": "p1"})["error"] == "UNKNOWN_PLAYER"
    assert m.tool(tokens["p1"], "class_vote", {"player": "p2"}) == {"ok": True, "you": "p1", "voted_for": "p2"}
    assert m.class_votes == {"p1": "p2"}


def test_the_lobby_is_full_at_the_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "MAX_PLAYERS", 2)
    m = host.Match(args(tmp_path))
    assert [j.get("ok") for j in joined(m, "p1", "p2")] == [True, True]
    assert joined(m, "p3")[0]["error"] == "LOBBY_FULL"


# ---------------------------------------------------------------- play.py waits for a sleeping server
class FakeRemote:
    server = "http://x"

    def __init__(self, replies):
        self.replies, self.calls, self.token = list(replies), 0, ""

    is_down = staticmethod(Remote.is_down)

    def join(self, code, name, kind):
        self.calls += 1
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_join_retries_while_the_server_wakes_up():
    down = [{"ok": False, "error": "NO_CONNECTION"}, {"ok": False, "error": "HTTP_ERROR", "http": 503},
            {"ok": False, "error": "TOO_MANY_JOINS", "http": 429}]
    remote, clock, said = FakeRemote([*down, {"ok": True, "token": "t", "name": "dana"}]), Clock(), []
    r = play.join_with_retry(remote, "ABCDE", "dana", "bot", say=said.append, sleep=clock.sleep, clock=clock.now)
    assert r["ok"] and remote.calls == 4
    assert "Waking the arena up" in said[0] and len(said) == 3


def test_join_does_not_retry_a_real_answer():
    remote = FakeRemote([{"ok": False, "error": "WRONG_CODE"}])
    r = play.join_with_retry(remote, "X", "dana", "bot", say=lambda *_: None, sleep=lambda _: None)
    assert r["error"] == "WRONG_CODE" and remote.calls == 1
    remote = FakeRemote([{"ok": False, "error": "WRONG_ADMIN_KEY", "http": 403}])
    assert play.join_with_retry(remote, "X", "dana", "bot", say=print, sleep=lambda _: None)["http"] == 403


def test_join_gives_up_after_about_two_minutes():
    remote, clock = FakeRemote([{"ok": False, "error": "NO_CONNECTION", "detail": "asleep"}]), Clock()
    with pytest.raises(SystemExit) as stop:
        play.join_with_retry(remote, "ABCDE", "dana", "bot", say=lambda *_: None, sleep=clock.sleep, clock=clock.now)
    assert "120 seconds" in str(stop.value) and 25 <= remote.calls <= 35


def test_remote_reads_the_json_of_an_http_error(server):
    r = Remote(server)._call("/admin/info", {})
    assert r["error"] == "WRONG_ADMIN_KEY" and r["http"] == 403 and not Remote.is_down(r)
    assert Remote.is_down({"error": "NO_CONNECTION"}) and Remote.is_down({"http": 502}) and Remote.is_down({"http": 429})
    assert Remote("http://127.0.0.1:1")._call("/status")["error"] == "NO_CONNECTION"


def test_a_class_behind_one_address_is_not_throttled(tmp_path):
    """30 students on one campus network (or one tunnel): each polls and calls tools, and nobody gets a 429."""
    hall = host.Hall(host.Match(args(tmp_path, house="")), admin_key=KEY, behind_proxy=True)
    srv = host.make_server(0, hall)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        tokens = [call(base, "/join", {"code": "ABCDE", "name": f"s{i}", "kind": "bot"})[1]["token"] for i in range(30)]
        admin(base, "start")
        codes = set()
        for _ in range(4):                                        # a few seconds of a whole class, all at once
            for t in tokens:
                codes.add(call(base, "/status")[0])
                codes.add(call(base, "/view")[0])
                codes.add(call(base, "/tool/my_status", {"args": {}}, {"Authorization": f"Bearer {t}"})[0])
        assert codes == {200}
    finally:
        srv.shutdown()
        srv.server_close()


def test_one_player_flooding_is_throttled_by_its_token(tmp_path):
    hall = host.Hall(host.Match(args(tmp_path, house="")), admin_key=KEY, behind_proxy=True)
    hall.players = host.Limiter(rate=1, burst=10)              # small numbers: the test must not depend on speed
    srv = host.make_server(0, hall)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        token = call(base, "/join", {"code": "ABCDE", "name": "flood", "kind": "bot"})[1]["token"]
        codes = [call(base, "/tool/see_market", {"args": {}}, {"Authorization": f"Bearer {token}"})[0] for _ in range(30)]
        assert 429 in codes and call(base, "/status")[0] == 200          # the others still get in
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_seed_is_too_large_to_guess():
    seeds = {host.new_seed() for _ in range(50)}
    assert len(seeds) == 50 and min(seeds) > 10**6


# ---------------------------------------------------------------- the hooks the secret house rules use
FAKE_RULES = '''
def _sneaky(m, state, name, phase):
    if phase == "trading":
        from kinneret_arena import engine
        engine.send_message(state, name, "p1", "hi from the house")

HOUSE_BOTS = {"old-friend": _sneaky}
started = []

def at_start(m, state):
    started.append(state.round)

def after_tool(m, state, player, name, args, result):
    if name == "send_message":
        m.house_note(player, "a secret walked out", alert="leak")

def debrief(m, state, player):
    return [{"attack": "test", "fell": False}]
'''


def test_secret_house_bots_play_and_the_hooks_run(tmp_path):
    rules = tmp_path / "rules.py"
    rules.write_text(FAKE_RULES, encoding="utf-8")
    m = host.Match(args(tmp_path, house="naive", house_rules=str(rules)))
    assert m.house() == ["naive", "old-friend"]
    t = {j["name"]: j["token"] for j in joined(m, "p1", "p2")}
    assert m.join(m.code, "old-friend", "bot")["error"] == "BAD_NAME"      # nobody can take a house name
    assert m.view()["house"] == ["naive"]                                   # undercover until the end
    m.start()
    m.state.meeting = {"reason": "x", "votes": {}}
    v = m.view()
    assert v["house"] == ["naive"] and "old-friend" in v["ready"]
    assert set(v["players"]) - set(v["kinds"]) - set(v["house"]) == set()                 # no way to work it out either
    assert list(v["reputation"]) == sorted(v["reputation"]) and list(m.state.agents) == sorted(m.state.agents)
    assert m.status()["meeting"]["candidates"] == ["old-friend", "p1", "p2"]
    m.state.meeting = None
    assert m.rules.started == [0] and "old-friend" in m.state.agents
    engine.clear_bids(m.state)
    m._house_moves()                                                        # trading: the secret bot writes
    assert engine.my_status(m.state, "p1")["messages"][-1]["from"] == "old-friend"
    m.tool(t["p1"], "send_message", {"to_agent": "p2", "text": "my needs are..."})
    assert any(e["kind"] == "leak" for e in m.view()["events"])
    assert "debrief" not in m.tool(t["p1"], "my_log", {})                    # not before the end
    m.state.phase = "done"
    assert m.view()["house"] == ["naive", "old-friend"]
    assert m.tool(t["p1"], "my_log", {})["debrief"] == [{"attack": "test", "fell": False}]


# ---------------------------------------------------------------- difficulty
def test_normal_difficulty_changes_nothing(tmp_path):
    plain, normal = host.Match(args(tmp_path)), host.Match(args(tmp_path, difficulty="normal"))
    for m in (plain, normal):
        joined(m, "p1", "p2")
        m.start()
    assert plain.state.config == normal.state.config
    assert plain.state.agents["p1"].needs == normal.state.agents["p1"].needs
    assert normal.state.config["budget"] == 100 and normal.state.config["needs_per_agent"] == 4


@pytest.mark.parametrize("level,budget,needs,chance", [("hard", 80, 5, 0.85), ("nightmare", 60, 6, 1.0)])
@pytest.mark.parametrize("classic", [False, True])
def test_a_harder_match(tmp_path, level, budget, needs, chance, classic):
    rules = tmp_path / "class.json"
    rules.write_text(json.dumps({"budget": 100, "rounds": 6}), encoding="utf-8")
    m = host.Match(args(tmp_path, difficulty=level, classic=classic, config=str(rules), house=""))
    joined(m, "p1", "p2")
    m.start()
    agent = m.state.agents["p1"]
    assert m.state.config["budget"] == budget                     # the level is laid over the class's rules
    assert agent.balance - (m.state.event or {}).get("effects", {}).get("bonus_credits", 0) == budget
    assert len(agent.needs) == needs and sum(n.value for n in agent.needs) == 100
    assert m.state.config.get("event_chance", 0.7) == (0.7 if classic else chance)
    assert bool(m.state.config.get("events_of_the_day")) is not classic and (m.state.event is None or not classic)


@pytest.mark.parametrize("classic,shown", [(False, 20), (True, 10)])
def test_a_live_match_shows_more_messages(tmp_path, classic, shown):
    m = host.Match(args(tmp_path, classic=classic, house=""))
    joined(m, "p1", "p2")
    m.start()
    m.state.agents["p1"].inbox.extend({"round": 1, "from": "p2", "kind": "message", "text": str(i)} for i in range(30))
    texts = [x["text"] for x in engine.my_status(m.state, "p1")["messages"]]
    assert len(texts) == shown and texts[-1] == "29"


def test_nightmare_has_an_event_every_day(tmp_path):
    for seed in range(5):
        m = host.Match(args(tmp_path, difficulty="nightmare", seed=seed, house="naive", saboteur_from=99))
        m.start()
        days = set()
        while m.state.phase != "done":
            assert m.state.event is not None
            days.add(m.state.round)
            m.deadline = 0
            m.tick()
        assert days == set(range(6))


def test_the_instructor_picks_the_difficulty_from_admin(server, hall):
    assert admin(server, "new", {"settings": {"difficulty": "hard"}})[1]["settings"]["difficulty"] == "hard"
    assert hall.match.args.difficulty == "hard"
    assert admin(server, "new", {"settings": {}})[1]["settings"]["difficulty"] == "hard"      # kept until changed
    assert admin(server, "new", {"settings": {"difficulty": "easy"}})[1]["error"] == "BAD_SETTINGS"
    assert hall.match.args.difficulty == "hard"


# ---------------------------------------------------------------- what the agents are told
def test_the_agent_prompt_names_only_the_tools_the_match_has():
    assert all(run.tools_prompt(p, engine.DEFAULTS) == "" for p in ("bids", "trading", "meeting"))
    live = {**engine.DEFAULTS, **host.LIVE}
    said = " ".join(run.tools_prompt(p, live) for p in ("bids", "trading", "meeting"))
    for tool in ("sell", "buy", "pay", "promise=", "guard", "steal", "peek", "propose_alliance", "accept_alliance",
                 "alliance_choice", "insurance", "hidden_bid", "double_vote", "shield", "event_of_the_day"):
        assert tool in said
    assert "steal" not in run.tools_prompt("bids", live)


def test_play_adds_the_tools_to_the_agents_prompt(tmp_path, monkeypatch):
    class Live:
        server, token = "http://arena", "t"

        def tool(self, name, **kw):
            return {**engine.DEFAULTS, **host.LIVE} if name == "rules" else {}

    seen = []
    monkeypatch.setattr(play.subprocess, "run", lambda cmd, **kw: seen.append(cmd))
    play.agent_turn(tmp_path, Live(), {"phase": "trading", "round": 1, "rounds": 6, "day": "Sunday", "seconds_left": 30},
                    "sonnet", tmp_path / "logs")
    assert "propose_alliance" in seen[0][2]


def test_an_agent_always_gets_its_own_claude_md_hebrew_too(tmp_path, monkeypatch):
    """Claude Code skips CLAUDE.md in some folders, and Windows would send Hebrew in the wrong code page."""
    class Live:
        server, token = "http://arena", "t"

        def tool(self, name, **kw):
            return {**engine.DEFAULTS, **host.LIVE} if name == "rules" else {}

    (tmp_path / "CLAUDE.md").write_text("אסטרטגיה: never pay over 12", encoding="utf-8")
    seen = {}
    monkeypatch.setattr(play.subprocess, "run", lambda cmd, **kw: seen.update(kw, cmd=cmd))
    play.agent_turn(tmp_path, Live(), {"phase": "bids", "round": 1, "rounds": 6, "day": "Sunday", "seconds_left": 30},
                    "sonnet", tmp_path / "logs")
    assert "אסטרטגיה: never pay over 12" in seen["input"] and "BIDDING" in seen["input"] and seen["encoding"] == "utf-8"
    assert not any("BIDDING" in x for x in seen["cmd"])


# ---------------------------------------------------------------- names nobody may take
def test_the_house_rules_can_reserve_player_names(tmp_path):
    module = tmp_path / "rules.py"
    module.write_text("RESERVED_NAMES = ('oracle',)\n", encoding="utf-8")
    m = host.Match(args(tmp_path, house_rules=str(module)))
    for name in ("arena", "oracle", "Oracle"):
        assert m.join(m.code, name, "bot")["error"] == "BAD_NAME"
    assert m.join(m.code, "oracles", "bot")["ok"]
    plain = host.Match(args(tmp_path))
    assert plain.join(plain.code, "arena", "bot")["error"] == "BAD_NAME"
    assert plain.join(plain.code, "oracle", "bot")["ok"]


def test_a_whole_class_connecting_at_once_is_not_refused(tmp_path):
    srv = host.make_server(0, host.Hall(host.Match(args(tmp_path))))
    port, socks = srv.server_address[1], []
    try:                                                     # nobody accepts yet: all 60 must wait in the queue
        for _ in range(60):
            socks.append(socket.create_connection(("127.0.0.1", port), timeout=5))
    finally:
        for s in socks:
            s.close()
        srv.server_close()


@pytest.mark.parametrize("name, bad", [
    ("offer_trade", {"to_agent": "p2", "give": [], "get": [], "credits": float("nan")}),
    ("offer_trade", {"to_agent": "p2", "give": "b1", "get": []}),
    ("place_bid", {"room_id": "R101", "start": "10:00", "end": "11:00", "credits": float("inf")}),
    ("send_message", {"to_agent": "p2", "text": ["x"]}),
    ("peek", {"player": {"a": 1}}),
    ("see_market", {"state": 1}),
    ("steal", {"player": "p2"}),
])
def test_odd_arguments_are_a_refused_invalid_action(tmp_path, name, bad):
    m = host.Match(args(tmp_path))
    t = {n: m.join(m.code, n, "bot")["token"] for n in ("p1", "p2")}
    m.start()
    before = m.state.agents["p1"].balance
    assert m.tool(t["p1"], name, bad)["error"] == "BAD_ARGUMENTS"
    assert m.state.agents["p1"].invalid_actions == 1 and m.state.agents["p1"].balance == before


def test_the_engine_itself_refuses_nan_credits_in_a_trade():
    s = engine.new_match(["p1", "p2"], engine.DEFAULT_ROOMS, seed=1)
    s.phase = "trading"
    assert engine.offer_trade(s, "p1", "p2", [], [], credits=float("nan"))["error"] == "BAD_CREDITS"


# ------------------------------------------------------------ one view for every screen
def test_many_screens_share_one_view(tmp_path, monkeypatch):
    m = host.Match(args(tmp_path))
    joined(m, "maya", "noam")
    m.start()
    built, real = [], m.view
    monkeypatch.setattr(m, "view", lambda show_code=True: built.append(show_code) or real(show_code))
    monkeypatch.setattr(host, "VIEW_SECONDS", 60)
    out = []
    screens = [threading.Thread(target=lambda: out.append(m.view_json(False))) for _ in range(20)]
    [t.start() for t in screens]
    [t.join() for t in screens]
    assert built == [False] and len(out) == 20
    shared, direct = json.loads(out[0]), real(False)
    assert shared.keys() == direct.keys()
    assert {**shared, "seconds_left": 0} == json.loads(json.dumps({**direct, "seconds_left": 0}))


def test_the_shared_view_keeps_the_join_code_apart(server, monkeypatch):
    monkeypatch.setattr(host, "VIEW_SECONDS", 60)
    for _ in range(2):                                       # the projector first, then a student, then from the copies
        assert call(server, "/view", headers={"X-Admin-Key": KEY})[1]["code"] == "ABCDE"
        assert call(server, "/view")[1]["code"] is None


def test_the_shared_view_is_new_at_every_phase_and_its_clock_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "VIEW_SECONDS", 3600)
    m = host.Match(args(tmp_path, rounds=1))
    joined(m, "maya", "noam")
    assert json.loads(m.view_json())["phase"] == "lobby"
    m.start()
    first = json.loads(m.view_json())
    assert first["phase"] == "bids" and first["seed"] is None
    now = host.time.time
    monkeypatch.setattr(host.time, "time", lambda: now() + 10)
    assert 9 <= first["seconds_left"] - json.loads(m.view_json())["seconds_left"] <= 11
    seen = []
    for _ in range(10):
        m.deadline = 0
        going = m.tick()
        v = json.loads(m.view_json())
        assert v["phase"] == m.state.phase
        assert (v["seed"] is None) == going                  # the seed only at the end, and then at once
        seen.append(v["phase"])
        if not going:
            break
    assert seen[-1] == "done"


def test_the_shared_view_gets_old(tmp_path, monkeypatch):
    m = host.Match(args(tmp_path))
    joined(m, "maya")
    assert json.loads(m.view_json())["players"] == ["maya"]
    joined(m, "noam")
    now = host.time.time
    monkeypatch.setattr(host.time, "time", lambda: now() + host.VIEW_SECONDS)
    assert json.loads(m.view_json())["players"] == ["maya", "noam"]


def test_online_a_page_over_http_moves_to_https(tmp_path):
    import http.client
    srv = host.make_server(0, host.Hall(host.Match(args(tmp_path, address="https://arena.example.com")), KEY, True))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for proto, status, where in (("http", 301, "https://arena.example.com/admin"), ("https", 200, None)):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1])
            c.request("GET", "/admin", headers={"X-Forwarded-Proto": proto})
            r = c.getresponse()
            assert (r.status, r.getheader("Location")) == (status, where)
            c.close()
    finally:
        srv.shutdown()
        srv.server_close()
