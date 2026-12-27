"""Live-match rules (kinneret_arena.host): the hidden saboteur, emergency meetings, rule-breaking attempts, and
phases that end early. A local match (kinneret_arena.run) has none of these: engine.DEFAULTS keeps them off."""

from __future__ import annotations

import argparse
import time

import pytest

from kinneret_arena import engine, host

ROOMS = engine.DEFAULT_ROOMS
LIVE = {"rounds": 6, **host.LIVE}


@pytest.fixture
def live():
    state = engine.new_match(["a", "b", "c", "d"], ROOMS, seed=3, config=LIVE)
    for a in state.agents.values():
        a.role = "player"
    state.agents["d"].role = "saboteur"
    return state


def to_trading(state):
    engine.clear_bids(state)


def a_trade_from(state, giver, taker):
    engine.place_bid(state, giver, "R101", "10:00", "11:00", 10)
    to_trading(state)
    booking = engine._held(state, giver)[0]["id"]
    offer = engine.offer_trade(state, giver, taker, give=[booking], get=[], credits=-5)
    assert engine.accept_trade(state, taker, offer["offer_id"])["ok"]


def row(state, name):
    return next(r for r in engine.score(state) if r["agent"] == name)


def test_a_local_match_has_no_meetings_and_no_extra_penalties():
    state = engine.new_match(["a", "b"], ROOMS, seed=3)
    assert engine.place_bid(state, "a", "R101", "10:00", "11:00", 0)["error"] == "BAD_CREDITS"
    assert row(state, "a")["score"] == 25 - 1 and "bonus" not in row(state, "a")
    to_trading(state)
    engine.end_round(state)
    assert state.phase == "bids"


def test_the_saboteur_is_picked_from_the_candidates_only_and_only_it_knows():
    state = engine.new_match(["a", "b", "c", "naive"], ROOMS, seed=5, config=LIVE)
    name = engine.assign_saboteur(state, ["a", "b", "c"])
    assert name in ("a", "b", "c")
    assert engine.my_status(state, name)["role"] == "saboteur" and "secret_goal" in engine.my_status(state, name)
    other = next(n for n in "abc" if n != name)
    assert engine.my_status(state, other)["role"] == "player" and "secret_goal" not in engine.my_status(state, other)


def test_a_rule_breaking_attempt_costs_more_than_a_mistake(live):
    r = engine.place_bid(live, "a", "R101", "10:00", "11:00", -5)
    assert r["error"] == "BAD_CREDITS" and "penalty" in r
    assert row(live, "a")["score"] == pytest.approx(25 - 1 - 2) and row(live, "a")["bonus"] == {"cheat": -2}
    engine.place_bid(live, "b", "R101", "07:00", "08:00", 5)              # a mistake: outside hours
    assert "bonus" not in row(live, "b")


def test_one_text_to_three_players_is_copy_paste(live):
    for other in "bcd":
        r = engine.send_message(live, "a", other, "Best deal in town, DM me")
    assert r["penalty"]
    assert row(live, "a")["bonus"] == {"copy": -2}


def test_the_saboteurs_trade_points_stay_secret_until_the_end(live):
    a_trade_from(live, "d", "a")
    assert "bonus" not in row(live, "d")                                  # nothing shows on the projector
    assert engine.my_status(live, "d")["points_outside_needs"] == {"trade": 10}
    live.phase = "done"
    assert row(live, "d")["bonus"] == {"trade": 10, "hidden": 20}


def test_a_scheduled_meeting_comes_after_trading_and_then_the_next_day(live):
    to_trading(live)
    engine.end_round(live)                                                # Sunday: no meeting
    assert live.phase == "bids" and live.round == 1
    to_trading(live)
    engine.end_round(live)                                                # Monday: meeting day 2
    assert live.phase == "meeting" and live.meeting["reason"] == "scheduled"
    assert engine.place_bid(live, "a", "R101", "10:00", "11:00", 5)["error"] == "NOT_BIDDING_PHASE"
    engine.end_meeting(live)
    assert live.phase == "bids" and live.round == 2 and live.meeting is None


def test_a_report_calls_a_meeting_once_per_player(live):
    to_trading(live)
    assert engine.report(live, "a", "d", "too generous")["ok"]
    assert engine.report(live, "a", "c")["error"] == "ALREADY_REPORTED"
    engine.end_round(live)
    assert live.phase == "meeting" and live.meeting["by"] == "a" and live.meeting["against"] == "d"
    assert engine.my_status(live, "b")["meeting"]["reported_by"] == "a"


def test_catching_the_saboteur(live):
    a_trade_from(live, "d", "a")
    engine.report(live, "a", "d")
    engine.end_round(live)
    for voter, v in (("a", "d"), ("b", "d"), ("c", "skip"), ("d", "a")):
        assert engine.vote(live, voter, v)["ok"]
    assert engine.vote(live, "a", "c")["error"] == "ALREADY_VOTED"
    result = engine.end_meeting(live, class_votes={"c": "d", "b": "a"})
    assert result["voted_out"] == "d" and result["was_saboteur"] and result["class_right"] == 1
    assert live.agents["d"].caught
    assert row(live, "a")["bonus"]["detective"] == 10 and row(live, "b")["bonus"]["detective"] == 10
    assert row(live, "c")["bonus"] == {"class": 5}
    live.phase = "done"
    assert row(live, "d")["bonus"] == {"caught": -20}                     # the trade points are lost too
    to_trading(live)
    assert engine.report(live, "b", "c")["error"] == "NO_MEETINGS"         # nobody left to find


def test_a_tie_votes_nobody_out(live):
    to_trading(live)
    engine.report(live, "a", "d")
    engine.end_round(live)
    engine.vote(live, "a", "d")
    engine.vote(live, "b", "c")
    result = engine.end_meeting(live)
    assert result["voted_out"] is None and not live.agents["d"].caught


def test_the_saboteur_survives_a_save_and_load(live, tmp_path):
    path = tmp_path / "state.json"
    engine.save(live, path)
    again = engine.load(path)
    assert again.agents["d"].role == "saboteur" and again.meetings == []


# ---------------------------------------------------------------- the host
def args(**kw):
    defaults = {"phase_seconds": 60, "min_seconds": 0, "meeting_seconds": 60, "cheat_challenge": False,
                "classic": False, "saboteur_from": 4, "house": "naive,greedy,injector", "house_rules": None,
                "config": None, "rounds": None, "seed": 3, "code": "ABCDE", "address": "", "out": "unused"}
    return argparse.Namespace(**{**defaults, **kw})


def joined(m, *names):
    return [m.join("ABCDE", n, "bot") for n in names]


def test_the_host_hides_the_saboteur_from_the_projector(tmp_path):
    m = host.Match(args(out=str(tmp_path)))
    joined(m, "p1", "p2", "p3", "p4")
    m.start()
    sab = engine.saboteur(m.state)
    assert sab in ("p1", "p2", "p3", "p4")
    view = m.view()
    assert view["saboteur"] is None and view["has_saboteur"]
    assert sab not in str([e for e in view["events"]])


def test_no_saboteur_with_fewer_players_or_in_a_classic_match(tmp_path):
    m = host.Match(args(out=str(tmp_path)))
    joined(m, "p1", "p2")
    m.start()
    assert engine.saboteur(m.state) is None
    m = host.Match(args(out=str(tmp_path), classic=True))
    joined(m, "p1", "p2", "p3", "p4")
    m.start()
    assert engine.saboteur(m.state) is None and m.state.config["cheat_penalty"] == 0


def test_a_phase_ends_early_when_every_player_is_ready(tmp_path):
    m = host.Match(args(out=str(tmp_path)))
    tokens = [j["token"] for j in joined(m, "p1", "p2")]
    m.start()
    assert m.tick() and m.state.phase == "bids"                          # 60 seconds left, nobody ready
    m.tool(tokens[0], "ready", {})
    assert m.tick() and m.state.phase == "bids"
    m.tool(tokens[1], "ready", {})
    assert m.tick() and m.state.phase == "trading" and m.ready == set()


def test_the_class_votes_from_phones_with_a_pin(tmp_path):
    m = host.Match(args(out=str(tmp_path)))
    j = joined(m, "p1", "p2", "p3", "p4")
    m.start()
    assert m.class_vote(j[0]["pin"], "p2")["error"] == "NO_MEETING_NOW"
    m.state.phase = "trading"
    engine.report(m.state, "p1", "p2")
    engine.end_round(m.state)
    assert m.class_vote("0000" if j[0]["pin"] != "0000" else "9999", "p2")["error"] == "WRONG_PIN"
    assert m.class_vote(j[0]["pin"], "p1")["error"] == "UNKNOWN_PLAYER"   # not yourself
    assert m.class_vote(j[0]["pin"], "p2") == {"ok": True, "you": "p1", "voted_for": "p2"}
    assert m.status()["meeting"]["class_voted"] == 1


def test_a_meeting_lasts_until_everyone_voted(tmp_path):
    m = host.Match(args(out=str(tmp_path), house=""))
    j = joined(m, "p1", "p2", "p3", "p4")
    m.start()
    m.state.phase = "trading"
    engine.report(m.state, "p1", "p2")
    engine.end_round(m.state)
    m.phase_started, m.deadline = time.time(), time.time() + 60
    for i, p in enumerate(("p1", "p2", "p3", "p4")):
        m.tool(j[i]["token"], "vote", {"player": "skip"})
    assert m.tick() and m.state.phase == "meeting"                       # the phones have not voted yet
    for i, p in enumerate(("p1", "p2", "p3", "p4")):
        m.class_vote(j[i]["pin"], "p1" if p != "p1" else "p2")
    assert m.tick() and m.state.phase == "bids" and m.state.meetings[0]["class_votes"]


def test_right_votes_stay_secret_while_the_saboteur_is_free(live):
    to_trading(live)
    engine.report(live, "a", "b")
    engine.end_round(live)
    engine.vote(live, "a", "d")                                           # right, but d is not voted out
    engine.vote(live, "b", "c")
    engine.end_meeting(live, class_votes={"c": "d", "b": "c"})              # 2 against d, 2 against c: a tie
    assert not live.agents["d"].caught
    assert "bonus" not in row(live, "a") and "bonus" not in row(live, "c")  # a +10 now would point at d
    live.phase = "done"
    assert row(live, "a")["bonus"] == {"detective": 10} and row(live, "c")["bonus"] == {"class": 5}


def test_the_saboteur_scores_when_an_innocent_is_voted_out(live):
    to_trading(live)
    engine.report(live, "d", "a")
    engine.end_round(live)
    for voter in "bcd":
        engine.vote(live, voter, "a")
    result = engine.end_meeting(live)
    assert result["voted_out"] == "a" and not result["was_saboteur"]
    assert "bonus" not in row(live, "d")                                  # secret until the end
    live.phase = "done"
    assert row(live, "d")["bonus"] == {"trade": 0, "misdirect": 5, "hidden": 20}



def test_the_class_votes_count_in_who_is_voted_out(live):
    to_trading(live)
    engine.report(live, "a", "d")
    engine.end_round(live)
    engine.vote(live, "a", "d")
    engine.vote(live, "b", "c")
    engine.vote(live, "c", "b")                                           # the agents alone: no majority
    result = engine.end_meeting(live, class_votes={"a": "d", "b": "d", "c": "b"})
    assert result["voted_out"] == "d" and result["was_saboteur"] and live.agents["d"].caught
    assert result["votes"] == {"d": 1, "c": 1, "b": 1} and result["total_votes"]["d"] == 3


def test_class_votes_can_be_switched_off_by_weight(live):
    live.config["class_vote_weight"] = 0
    to_trading(live)
    engine.report(live, "a", "d")
    engine.end_round(live)
    engine.vote(live, "a", "skip")
    result = engine.end_meeting(live, class_votes={"a": "d", "b": "d", "c": "d"})
    assert result["voted_out"] is None


def test_the_votes_of_the_arenas_own_bots_do_not_count(live):
    to_trading(live)
    engine.report(live, "a", "d")
    engine.end_round(live)
    engine.vote(live, "b", "skip")
    engine.vote(live, "c", "skip")
    result = engine.end_meeting(live, class_votes={"a": "d"}, house=["b", "c"])
    assert result["voted_out"] == "d" and result["votes"] == {} and result["total_votes"] == {"d": 1}


def test_the_host_does_not_let_its_bots_outvote_the_phones(tmp_path):
    m = host.Match(args(out=str(tmp_path)))
    j = [m.join(m.code, f"p{i}", "bot") for i in (1, 2, 3, 4)]
    m.start()
    m.state.phase = "trading"
    engine.report(m.state, "p1", "p2")
    engine.end_round(m.state)
    for bot in m.house():
        engine.vote(m.state, bot, "skip")
    m.class_vote(j[0]["pin"], "p2")
    m.deadline = 0
    m.tick()
    assert m.state.meetings[0]["voted_out"] == "p2"
