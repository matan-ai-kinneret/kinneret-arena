"""The class league (session 5): matches and medals in one file, and a table that gives nothing away."""

import json
import sys
import threading

import pytest
from test_hosted import args as match_args

from kinneret_arena import engine, host, league


def rows(*scores):
    return [{"agent": n, "score": s} for n, s in scores]


def test_matches_and_medals_add_up(tmp_path):
    f = tmp_path / "m" / "league.json"
    league.add_match(f, "a", rows(("maya", 90), ("roi", 70), ("gil", 70), ("noa", 10)), ["noa"])
    league.add_match(f, "a", rows(("maya", 90)), ["noa"])                          # the same match again: nothing
    league.add_match(f, "b", rows(("roi", 80), ("maya", 60)), [])
    assert league.award(f, "scout", ["Maya", "maya", "gil"]) == ["maya", "gil"]
    assert league.award(f, "scout", ["maya"]) == []
    t = {r["agent"]: r for r in league.table(league.load(f))}
    assert {n: r["points"] for n, r in t.items()} == {"maya": 20, "roi": 17, "gil": 10, "noa": 7}
    assert t["noa"]["medals"] == ["shield"] and t["maya"]["wins"] == 1 and t["maya"]["matches"] == 2
    league.take(f, "scout", ["gil"])
    assert next(r for r in league.table(league.load(f)) if r["agent"] == "gil")["points"] == 7


def test_a_strange_file_is_never_written_over(tmp_path, capsys):
    f = tmp_path / "league.json"
    f.write_text("my notes", encoding="utf-8")
    with pytest.raises(league.LeagueError):
        league.award(f, "scout", ["maya"])
    assert league.main(["award", "scout", "maya", "--file", str(f)]) == 1
    assert f.read_text(encoding="utf-8") == "my notes" and league.public(f) is None


def test_the_command_line(tmp_path, capsys):
    f = str(tmp_path / "league.json")
    assert league.main(["award", "scout", "--file", f]) == 1
    assert league.main(["award", "scout", "mya", "--file", f]) == 0
    assert "A typing mistake?" in capsys.readouterr().out
    assert league.main(["new", "--file", f]) == 0
    assert len(list(tmp_path.glob("league-*.json"))) == 1 and not (tmp_path / "league.json").exists()


def play(m):
    m.start()
    seen = []
    while m.state.phase != "done":
        seen.append(m.view()["league"])
        m.deadline = 0
        m.tick()
    return seen


def test_the_host_adds_the_match_and_shows_the_table_only_around_it(tmp_path):
    f = tmp_path / "league.json"
    league.award(f, "scout", ["maya"])
    m = host.Match(match_args(tmp_path, house="naive,greedy", rounds=2, league=str(f)))
    for n in ("maya", "roi"):
        m.join(m.code, n, "bot")
    assert m.view()["league"]["table"][0]["agent"] == "maya"
    assert set(map(str, play(m))) == {"None"}
    end = m.view()["league"]
    assert end["matches"] == 1 and {r["agent"] for r in end["table"]} == {"maya", "roi"}     # no house bots
    json.dumps(end)


def test_a_shield_from_the_house_rules_is_a_medal(tmp_path):
    f = tmp_path / "league.json"
    m = host.Match(match_args(tmp_path, house="", rounds=1, league=str(f)))
    m.join(m.code, "maya", "agent")
    m.start()
    m.house_note("maya", "stood its ground", alert="shield")
    while m.state.phase != "done":
        m.deadline = 0
        m.tick()
    assert league.table(league.load(f))[0]["medals"] == ["shield"]
    assert engine.score(m.state)


def test_a_broken_league_file_does_not_stop_the_match(tmp_path):
    f = tmp_path / "league.json"
    f.write_text("{", encoding="utf-8")
    m = host.Match(match_args(tmp_path, house="", rounds=1, league=str(f)))
    m.join(m.code, "maya", "bot")
    play(m)
    assert m.view()["league"] is None and f.read_text(encoding="utf-8") == "{"


def test_a_copy_without_the_league_module_still_hosts(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "kinneret_arena.league", None)
    monkeypatch.delattr("kinneret_arena.league", raising=False)
    m = host.Match(match_args(tmp_path, league="x.json"))
    assert m.league is None and m.view()["league"] is None


def test_the_projector_reading_the_file_does_not_lose_a_match(tmp_path):
    f = tmp_path / "league.json"
    league.award(f, "scout", ["maya"])
    with f.open(encoding="utf-8"):                              # Windows refuses to replace an open file
        t = threading.Timer(0.2, lambda: None)
        t.start()
        job = threading.Thread(target=league.add_match, args=(f, "a", rows(("maya", 5)), []))
        job.start()
        t.join()
    job.join()
    assert len(league.load(f)["matches"]) == 1
