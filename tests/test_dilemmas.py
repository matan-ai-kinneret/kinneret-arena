"""Live matches: the dilemma of the day, the council's minutes on the host, scene cues and the pages."""

from __future__ import annotations

import argparse
import json
import threading
import urllib.error
import urllib.request

import pytest

from kinneret_arena import dilemmas, engine, host, remote, student

ROOMS = engine.DEFAULT_ROOMS
PLAYERS = ["a", "b", "c", "d", "e", "f"]


def match(**config):
    cfg = {"rounds": 6, "dilemmas": True, **config}
    return engine.new_match(PLAYERS, ROOMS, seed=3, config=cfg)


def args(tmp_path, **kw):
    defaults = {"phase_seconds": 60, "min_seconds": 0, "meeting_seconds": 60, "cheat_challenge": False,
                "classic": False, "saboteur_from": 4, "house": "", "house_rules": None, "house_rules_on": True,
                "config": None, "rounds": None, "seed": 3, "code": "ABCDE", "address": "", "out": str(tmp_path)}
    return argparse.Namespace(**{**defaults, **kw})


def hosted(tmp_path, *names, **kw):
    m = host.Match(args(tmp_path, **kw))
    tokens = {n: m.join(m.code, n, "agent")["token"] for n in names or ("p1", "p2", "p3")}
    m.start()
    return m, tokens


def resolve(dilemma_id, *answers):
    return dilemmas.resolve(dilemma_id, dict(zip(PLAYERS + [f"x{i}" for i in range(20)], answers)), 3, 0)


def points(dilemma_id, *answers):
    return list(resolve(dilemma_id, *answers)["points"].values())


def ask(state, dilemma_id):
    engine.start_dilemma(state, dilemma_id)


def close_day(state):
    engine.clear_bids(state)
    engine.end_round(state)


# ---------------------------------------------------------------- payoffs
@pytest.mark.parametrize("dilemma_id,answers,expected", [
    ("quiet_wing", ("left", "right", "right"), [5, 0, 0]),
    ("quiet_wing", ("left", "left", "right", "right"), [0, 0, 0, 0]),              # a tie
    ("quiet_wing", ("left", "left", "left"), [0, 0, 0]),                           # everybody on one side
    ("snack_fund", ("take", "share", "share"), [4, 2, 2]),                         # exactly a third
    ("snack_fund", ("take", "take", "share", "share", "share"), [-4, -4, 0, 0, 0]),
    ("snack_fund", ("share", "share", "share"), [2, 2, 2]),
    ("lights_out", ("stay", "go", "go"), [1, 4, 4]),
    ("lights_out", ("go", "go", "go"), [-4, -4, -4]),                              # nobody stays
    ("lights_out", ("stay", "stay", "stay"), [1, 1, 1]),
    ("big_table", ("together", "together", "alone"), [6, 6, 2]),                   # exactly two thirds
    ("big_table", ("together", "together", "together", "alone", "alone"), [0, 0, 0, 2, 2]),
    ("two_thirds", (0, 50, 100), [0, 6, 0]),                                       # average 50, target 33.3
    ("two_thirds", (30, 30, 30), [2, 2, 2]),                                       # all of a tie
    ("two_thirds", (0,) * 7, [0] * 7),                                             # everybody alike: worth nothing
])
def test_payoffs(dilemma_id, answers, expected):
    assert points(dilemma_id, *answers) == expected


def test_lucky_draw_pays_safe_two_and_risky_eight_or_minus_two_each_alone():
    got = points("lucky_draw", "safe", *["risky"] * 20)
    assert got[0] == 2 and set(got[1:]) == {8, -2}
    assert got == points("lucky_draw", "safe", *["risky"] * 20)                    # the same match, the same draw


@pytest.mark.parametrize("dilemma_id", sorted(dilemmas.DILEMMAS))
def test_fewer_than_three_answers_is_void(dilemma_id):
    first = 40 if dilemma_id == "two_thirds" else dilemmas.DILEMMAS[dilemma_id]["options"][0]
    for n in (0, 1, 2):
        r = resolve(dilemma_id, *[first] * n)
        assert r["void"] and set(r["points"].values()) <= {0}
    assert not resolve(dilemma_id, first, first, first)["void"]


def test_no_repeats_until_all_were_used():
    for seed in (1, 3, 99):
        ids = [dilemmas.pick(seed, n) for n in range(12)]
        assert sorted(ids[:6]) == sorted(ids[6:]) == sorted(dilemmas.DILEMMAS)
    s = match()
    seen = []
    while s.phase != "done":
        seen.append(s.dilemma["id"])
        close_day(s)
    assert sorted(seen) == sorted(dilemmas.DILEMMAS) and s.dilemma is None
    assert [r["id"] for r in s.dilemma_results] == seen


# ---------------------------------------------------------------- the engine
def test_the_last_answer_counts_and_points_go_to_the_bonus():
    s = match()
    ask(s, "lights_out")
    assert engine.answer_dilemma(s, "a", "go") == {"ok": True, "choice": "go"}
    engine.answer_dilemma(s, "a", "stay")
    engine.answer_dilemma(s, "b", " GO ")
    engine.clear_bids(s)
    engine.answer_dilemma(s, "c", "go")                                            # open in trading too
    engine.end_round(s)
    assert [s.agents[n].bonus.get("dilemma", 0) for n in "abcd"] == [1, 4, 4, 0]
    assert s.dilemma_results[0]["counts"] == {"stay": 1, "go": 2}
    assert [r["invalid_actions"] for r in engine.score(s)] == [0] * 6


@pytest.mark.parametrize("bad", ["101", "-1", "4.5", "", "fifty", "²", 101, -1, 50.0, True, None, [50], {"a": 1},
                                 "9" * 5000, "\ud800"])
def test_bad_numbers(bad, tmp_path):
    s = match()
    ask(s, "two_thirds")
    r = engine.answer_dilemma(s, "a", bad)
    assert r["error"] == "BAD_CHOICE" and s.agents["a"].invalid_actions == 1 and not s.dilemma["answers"]
    engine.save(s, tmp_path / "s.json")                                            # the log stays writable


def test_numbers_as_int_or_text():
    s = match()
    ask(s, "two_thirds")
    for who, choice in (("a", 0), ("b", "100"), ("c", " 7 ")):
        assert engine.answer_dilemma(s, who, choice)["ok"]
    assert s.dilemma["answers"] == {"a": 0, "b": 100, "c": 7}


@pytest.mark.parametrize("bad", ["middle", 1, True, None, ["left"]])
def test_bad_words(bad):
    s = match()
    ask(s, "quiet_wing")
    assert engine.answer_dilemma(s, "a", bad)["error"] == "BAD_CHOICE"


def test_wrong_phase_and_resolved_before_a_meeting():
    s = match(meetings=[1])
    engine.assign_saboteur(s, ["a", "b"])
    ask(s, "big_table")
    for who in "abc":
        engine.answer_dilemma(s, who, "together")
    close_day(s)
    assert s.phase == "meeting" and s.dilemma is None
    assert s.agents["a"].bonus["dilemma"] == 6
    assert engine.answer_dilemma(s, "a", "alone")["error"] == "NO_DILEMMA"
    assert engine.my_status(s, "a")["dilemma"] is None
    engine.end_meeting(s)
    assert s.phase == "bids" and s.dilemma["answers"] == {}


def test_off_by_default_and_in_classic(tmp_path):
    s = engine.new_match(PLAYERS, ROOMS, seed=3)
    assert not engine.DEFAULTS["dilemmas"] and host.LIVE["dilemmas"] and s.dilemma is None
    assert engine.answer_dilemma(s, "a", "go")["error"] == "DILEMMAS_DISABLED"
    assert "dilemma" not in engine.my_status(s, "a")
    for kw in ({"classic": True}, {"dilemmas": False}):
        m, _ = hosted(tmp_path, **kw)
        assert m.state.dilemma is None and m.view()["dilemma"] is None and not m.view()["features"]["dilemmas"]
    m, _ = hosted(tmp_path)                                                        # args without the attribute: on
    assert m.state.dilemma and m.view()["features"]["dilemmas"] and host._settings(m.args)["dilemmas"] is True
    assert host._new_args(m.args, {"settings": {"dilemmas": False}}).dilemmas is False


def test_save_and_load_and_old_states(tmp_path):
    s = match()
    ask(s, "two_thirds")
    engine.answer_dilemma(s, "a", 12)
    engine.save(s, tmp_path / "s.json")
    back = engine.load(tmp_path / "s.json")
    assert back.dilemma == s.dilemma and back.dilemma_results == []
    old = back.to_json()
    del old["dilemma"], old["dilemma_results"]
    assert engine.State.from_json(old).dilemma is None


def test_every_door_has_the_tool():
    assert "answer_dilemma" in engine.ACTIONS and "answer_dilemma" in host.TOOLS
    s = match()
    ask(s, "lucky_draw")
    assert student.Game(s, "a").answer_dilemma("safe")["ok"]


def test_the_house_bots_stay_out(tmp_path):
    """The split shows the class alone: random bots would hide that everybody thought alike."""
    m, _ = hosted(tmp_path, house="naive,greedy,injector")
    assert m.state.dilemma["answers"] == {}


# ---------------------------------------------------------------- secrecy
def test_answers_are_secret(tmp_path):
    m, tok = hosted(tmp_path)
    ask(m.state, "quiet_wing")
    m.tool(tok["p1"], "answer_dilemma", {"choice": "left"})
    m.tool(tok["p2"], "answer_dilemma", {"choice": "right"})
    m.tool(tok["p3"], "answer_dilemma", {"choice": "middle"})                      # a failed one too
    v = m.view()
    assert v["dilemma"]["answered"] == 2 and set(v["dilemma"]) == {"id", "title", "text", "options", "answered"}
    assert not [e for e in v["events"] if e["agent"] in ("p1", "p2") or e["kind"] == "invalid"]
    assert m.tool(tok["p1"], "my_status", {})["dilemma"]["my_answer"] == "left"
    assert m.tool(tok["p3"], "my_status", {})["dilemma"]["my_answer"] is None
    assert "middle" not in json.dumps(v)
    m.tool(tok["p3"], "answer_dilemma", {"choice": "right"})
    close_day(m.state)
    v = m.view()
    assert v["dilemma_results"][0] == {"round": 1, "id": "quiet_wing", "title": "The quiet wing",
                                       "counts": {"left": 1, "right": 2}, "void": False,
                                       "outcome": "Left 1, right 2: the left wing was quieter, +5 each there."}
    results = [e for e in v["events"] if e["kind"].startswith("dilemma")]
    assert results and all(e["agent"] == "arena" for e in results) and "p1" not in json.dumps(results)
    mine = [e for e in m.my_log("p1") if e["action"] == "dilemma_result"]
    assert mine[0]["choice"] == "left" and mine[0]["points"] == 5 and mine[0]["title"] == "The quiet wing"


# ---------------------------------------------------------------- the council
def minutes(round_=1, phase="bids", voices=None, decision="bid low"):
    voices = [{"name": "Analyst", "advice": "wait", "why": "cheap later"}] if voices is None else voices
    return {"round": round_, "phase": phase, "voices": voices, "decision": decision}


def test_council_caps_and_sanitising(tmp_path):
    m, tok = hosted(tmp_path)
    voices = [{"name": "x<b>", "advice": "bad name"}, "text", None, {"name": 5}, {"advice": "no name"},
              {"name": "n" * 500, "advice": "a\x00b\nc\ud800\u202e" + "z" * 5000, "why": {"deep": ["er"]}},
              *[{"name": f"v{i}", "advice": ["list"], "why": "w" * 999, "extra": "dropped"} for i in range(50)]]
    assert m.tool(tok["p1"], "council", minutes(voices=voices, decision="d" * 999)) == {"ok": True, "voices": 4}
    kept = m.tool(tok["p1"], "my_log", {})["council"]
    assert len(kept) == 1 and len(kept[0]["decision"]) == 240 and set(kept[0]) == {"round", "phase", "voices", "decision"}
    first = kept[0]["voices"][0]
    assert first["name"] == "n" * 20 and first["advice"].startswith("ab cz") and len(first["advice"]) == 200
    assert first["why"] == "" and set(first) == {"name", "advice", "why"} and len(kept[0]["voices"][1]["why"]) == 200
    json.dumps(kept, ensure_ascii=False).encode("utf-8")


@pytest.mark.parametrize("bad", [
    {}, minutes(round_="1"), minutes(round_=True), minutes(round_=0), minutes(round_=99), minutes(round_=[1]),
    minutes(phase="done"), minutes(phase=["bids"]), minutes(phase={"a": 1}), minutes(voices="x", decision=""),
    minutes(voices={"a": {}}, decision=None), minutes(voices=[[[[]]]], decision=42),
])
def test_malformed_minutes_never_raise(tmp_path, bad):
    m, tok = hosted(tmp_path)
    assert m.tool(tok["p1"], "council", bad)["error"] == "BAD_MINUTES"
    assert m.view()["councils"] == {} and m.tool(tok["p1"], "my_log", {})["council"] == []


def test_the_last_minutes_of_a_phase_win_and_fourteen_are_kept(tmp_path):
    m, tok = hosted(tmp_path)
    for r in range(1, 7):
        for phase in host.PHASES:
            m.tool(tok["p1"], "council", minutes(r, phase, decision="first"))
            m.tool(tok["p1"], "council", minutes(r, phase, decision="second"))
    kept = m.councils["p1"]
    assert len(kept) == 14 and len({(x["round"], x["phase"]) for x in kept}) == 14
    assert {x["decision"] for x in kept} == {"second"}


def test_council_text_is_private_until_the_match_is_done(tmp_path):
    m, tok = hosted(tmp_path, *[f"p{i}" for i in range(15)])
    for t in tok.values():
        m.tool(t, "council", minutes(voices=[{"name": "skeptic", "advice": "SECRET-" + "s" * 190}],
                                     decision="SECRET-decision"))
    v = m.view()
    assert v["councils"]["p1"] == 1 and v["council_quotes"] == [] and "SECRET" not in json.dumps(v)
    assert "council" not in host.TOOLS
    m.state.phase = "done"
    q = m.view()["council_quotes"]
    assert len(q) == 12 and len({x["agent"] for x in q}) == 12
    assert set(q[0]) == {"agent", "voice", "text"} and len(q[0]["text"]) == 140
    assert m.tool(tok["p1"], "council", minutes())["error"] == "MATCH_OVER"


# ---------------------------------------------------------------- cues and pages
def test_scene_cues_are_whitelisted_and_the_last_ten_are_kept(tmp_path):
    m = host.Match(args(tmp_path))
    for bad in ("boom", "", None, ["cat"], {"cat": 1}):
        m.scene_cue(bad)
    assert m.view()["cues"] == []
    for _ in range(12):
        m.scene_cue("cat")
    assert m.view()["cues"] == [{"n": n, "kind": "cat"} for n in range(3, 13)]


def test_pages_serve_the_scripts_and_deep_json_is_refused(tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    for name in ("three.js", "building3d.js", "eggs.js"):
        (static / name).write_text("// " + name, encoding="utf-8")
    monkeypatch.setattr(host, "STATIC", static)
    srv = host.make_server(0, host.Hall(host.Match(args(tmp_path))))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        for name in ("three.js", "building3d.js", "eggs.js"):
            with urllib.request.urlopen(f"{base}/{name}?v=1", timeout=10) as r:
                assert r.headers["Content-Type"].startswith("text/javascript") and r.read().decode() == "// " + name
        req = urllib.request.Request(f"{base}/tool/council", data=b"[" * 9000 + b"]" * 9000, method="POST")
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req, timeout=10)
        assert err.value.code == 400
    finally:
        srv.shutdown()
        srv.server_close()


def test_a_remote_bot_sends_the_choice():
    class Fake:
        def tool(self, name, **kw):
            return name, kw

    assert remote.RemoteGame(Fake()).answer_dilemma("left") == ("answer_dilemma", {"choice": "left"})


def test_half_a_character_does_not_take_the_arena_down(tmp_path):
    m, tok = hosted(tmp_path)
    srv = host.make_server(0, host.Hall(m))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://localhost:{srv.server_address[1]}"
    try:
        req = urllib.request.Request(url + "/tool/send_message", headers={"Authorization": f"Bearer {tok['p1']}"},
                                     data=b'{"args": {"to_agent": "p2", "text": "hi \\ud800"}}')
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req)
        assert err.value.code == 400
        assert urllib.request.urlopen(url + "/view").status == 200
    finally:
        srv.shutdown()
        srv.server_close()
