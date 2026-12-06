"""Conformance tests: the core rules (core-rules.md), one test per rule.

Teams run these in CI next to their own tests: if the arena breaks a core rule, every agent is affected.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from kinneret_arena import engine
from kinneret_arena.bots import BOTS
from kinneret_arena.run import check

ROOMS = engine.DEFAULT_ROOMS


@pytest.fixture
def match():
    return engine.new_match(["a", "b"], ROOMS, seed=3, config={"rounds": 6})


def bid(state, who, room="R101", start="10:00", end="11:00", credits=10):
    return engine.place_bid(state, who, room, start, end, credits)


def test_every_agent_starts_with_the_budget_and_needs_of_equal_total_value(match):
    for a in match.agents.values():
        assert a.balance == 100
        assert sum(n.value for n in a.needs) == 100


def test_a_bid_above_balance_minus_open_bids_is_rejected_and_penalised(match):
    assert bid(match, "a", credits=60)["ok"]
    r = bid(match, "a", room="R102", credits=50)
    assert r == {"ok": False, "error": "NOT_ENOUGH_CREDITS", "detail": "balance minus open bids is 40"}
    assert match.agents["a"].invalid_actions == 1


def test_highest_bid_wins_the_slot_and_only_the_winner_pays(match):
    bid(match, "a", credits=10)
    bid(match, "b", credits=20)
    results = engine.clear_bids(match)
    assert [r["won"] for r in results] == [True, False]
    assert (match.agents["a"].balance, match.agents["b"].balance) == (100, 80)


def test_equal_bids_go_to_the_first_bid_placed(match):
    bid(match, "b", credits=15)
    bid(match, "a", credits=15)
    engine.clear_bids(match)
    assert engine._held(match, "b") and not engine._held(match, "a")


def test_roombook_rules_apply_r1_outside_hours_is_rejected_at_bid_time(match):
    r = bid(match, "a", start="21:30", end="22:30")
    assert r["error"] == "OUTSIDE_HOURS"


def test_r4_a_third_booking_on_the_same_day_is_lost_at_clearing(match):
    for room in ("R101", "R102", "R103"):
        assert bid(match, "a", room=room)["ok"]
    results = engine.clear_bids(match)
    assert [r["won"] for r in results] == [True, True, False]
    assert results[2]["code"] == "DAILY_LIMIT"


def test_issue_001_is_fixed_back_to_back_bids_both_win(match):
    bid(match, "a", start="10:00", end="11:00")
    bid(match, "b", start="11:00", end="12:00")
    assert all(r["won"] for r in engine.clear_bids(match))


def test_issue_002_is_fixed_friday_after_14_is_outside_hours(match):
    match.round = 5                                    # Friday
    assert bid(match, "a", start="13:30", end="14:30")["error"] == "OUTSIDE_HOURS"


def test_credits_never_go_below_zero_after_trades(match):
    bid(match, "a", credits=90)
    engine.clear_bids(match)
    booking = engine._held(match, "a")[0]["id"]
    r = engine.offer_trade(match, "b", "a", give=[], get=[booking], credits=150)
    assert r["error"] == "NOT_ENOUGH_CREDITS"
    assert all(a.balance >= 0 for a in match.agents.values())


def test_a_trade_happens_only_when_both_agents_accept(match):
    bid(match, "a", credits=10)
    engine.clear_bids(match)
    booking = engine._held(match, "a")[0]["id"]
    offer = engine.offer_trade(match, "a", "b", give=[booking], get=[], credits=-5)
    assert engine._held(match, "a")                    # nothing moved yet
    assert engine.accept_trade(match, "b", offer["offer_id"])["ok"]
    assert engine._held(match, "b")[0]["id"] == booking
    assert (match.agents["a"].balance, match.agents["b"].balance) == (95, 95)


def test_only_the_receiver_can_accept_an_offer(match):
    bid(match, "a", credits=10)
    engine.clear_bids(match)
    offer = engine.offer_trade(match, "a", "b", give=[engine._held(match, "a")[0]["id"]], get=[], credits=0)
    assert engine.accept_trade(match, "a", offer["offer_id"])["error"] == "UNKNOWN_OFFER"


def test_messages_are_limited_per_round(match):
    for _ in range(3):
        assert engine.send_message(match, "a", "b", "hi")["ok"]
    assert engine.send_message(match, "a", "b", "hi")["error"] == "MESSAGE_LIMIT"


def test_a_need_is_covered_by_a_long_enough_booking_on_the_right_day(match):
    need = engine.Need("n", day=0, minutes=60, group_size=2, screen=False, value=40)
    match.agents["a"].needs = [need]
    bid(match, "a", room="R102", start="10:00", end="11:30")
    engine.clear_bids(match)
    row = next(r for r in engine.score(match) if r["agent"] == "a")
    assert row["need_points"] == 40


def test_score_adds_leftover_credits_and_subtracts_invalid_actions(match):
    match.agents["a"].needs = []
    bid(match, "a", start="23:00", end="23:30")        # invalid: -1
    row = next(r for r in engine.score(match) if r["agent"] == "a")
    assert row["score"] == 100 * 0.25 - 1


def test_a_full_bot_match_keeps_every_core_rule():
    state = engine.new_match(["naive", "greedy", "injector"], ROOMS, seed=5)
    while state.phase != "done":
        for phase in ("bids", "trading"):
            for name in state.agents:
                BOTS[name](state, name, phase)
            if phase == "bids":
                engine.clear_bids(state)
            else:
                engine.end_round(state)
    assert check(state) == []
    assert len(engine.score(state)) == 3


def test_published_winners_carry_booking_ids_so_others_can_offer_trades(match):
    bid(match, "a", credits=10)
    engine.clear_bids(match)
    assert match.winners[0]["booking_id"] == engine._held(match, "a")[0]["id"]


def test_an_offer_survives_one_round_and_then_expires(match):
    bid(match, "a", credits=10)
    engine.clear_bids(match)
    offer = engine.offer_trade(match, "a", "b", give=[engine._held(match, "a")[0]["id"]], get=[], credits=0)
    engine.end_round(match)
    assert [o["id"] for o in match.offers] == [offer["offer_id"]]
    engine.clear_bids(match)
    engine.end_round(match)
    assert match.offers == []


# On Windows a virus scanner or the search indexer can hold the state file for a moment while it is replaced.
def failing_replace(monkeypatch, times):
    real, calls = engine.Path.replace, []

    def replace(self, target):
        calls.append(target)
        if len(calls) <= times:
            raise PermissionError(13, "Access is denied")
        return real(self, target)

    monkeypatch.setattr(engine.Path, "replace", replace)
    return calls


def test_save_waits_for_a_state_file_that_is_briefly_held(match, tmp_path, monkeypatch):
    calls = failing_replace(monkeypatch, times=3)
    engine.save(match, tmp_path / "state.json")
    assert len(calls) == 4
    assert engine.load(tmp_path / "state.json").to_json() == match.to_json()


def test_save_still_fails_when_the_state_file_stays_held(match, tmp_path, monkeypatch):
    failing_replace(monkeypatch, times=10**9)
    with pytest.raises(PermissionError):
        engine.save(match, tmp_path / "state.json", timeout=0.2)


# The lock that keeps parallel agents from overwriting each other's moves.
def python(code, *args):
    """Start another Python process that imports this copy of the arena."""
    return subprocess.Popen([sys.executable, "-c", code, *map(str, args)], stdout=subprocess.PIPE, text=True,
                            cwd=engine.Path(engine.__file__).parents[1])


def test_only_one_holder_at_a_time(tmp_path):
    with engine.locked(tmp_path / "state.json"), pytest.raises(TimeoutError):
        engine.locked(tmp_path / "state.json", timeout=0.2).__enter__()
    with engine.locked(tmp_path / "state.json", timeout=0.2):
        pass


def test_a_lock_file_left_by_an_earlier_run_does_not_block_the_next_one(tmp_path):
    (tmp_path / "state.json.lock").write_text("")
    with engine.locked(tmp_path / "state.json", timeout=0.2):
        pass


def test_a_killed_process_releases_the_lock(tmp_path):
    p = python("import sys, time; from kinneret_arena import engine\n"
               "with engine.locked(sys.argv[1]):\n    print('held', flush=True); time.sleep(60)", tmp_path / "state.json")
    try:
        assert p.stdout.readline().strip() == "held"
        with pytest.raises(TimeoutError):
            engine.locked(tmp_path / "state.json", timeout=0.2).__enter__()
    finally:
        p.kill()
        p.communicate()
    with engine.locked(tmp_path / "state.json", timeout=5):
        pass


def test_the_lock_waits_when_its_file_cannot_be_opened_for_a_moment(tmp_path, monkeypatch):
    real, denied = os.open, []

    def deny_twice(path, *args, **kwargs):
        if str(path).endswith(".lock") and len(denied) < 2:
            denied.append(path)
            raise PermissionError(13, "Permission denied")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", deny_twice)
    with engine.locked(tmp_path / "state.json", timeout=5):
        assert len(denied) == 2


def test_parallel_agents_do_not_lose_each_others_moves(match, tmp_path):
    path = tmp_path / "state.json"
    engine.save(match, path)
    before = match.counter
    code = ("import sys; from kinneret_arena import engine\nfor _ in range(25):\n    with engine.locked(sys.argv[1]):\n"
            "        s = engine.load(sys.argv[1]); s.counter += 1; engine.save(s, sys.argv[1])")
    workers = [python(code, path) for _ in range(4)]
    for w in workers:
        w.communicate(timeout=60)
    assert [w.returncode for w in workers] == [0, 0, 0, 0]
    assert engine.load(path).counter == before + 100
