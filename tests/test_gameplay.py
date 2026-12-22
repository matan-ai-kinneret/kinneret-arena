"""Live-match gameplay layers: events of the day, badges, alliances and betrayal, power-ups. All behind config flags:
a local match (engine.DEFAULTS) has none of them."""

from __future__ import annotations

import argparse

import pytest

from kinneret_arena import engine, host
from kinneret_arena.engine import Need

ROOMS = engine.DEFAULT_ROOMS
LIVE = {"rounds": 6, **host.LIVE, "events_of_the_day": False, "meetings": []}   # events are forced by the tests


def need(day=0, value=25, minutes=60, nid="n1"):
    return Need(id=nid, day=day, minutes=minutes, group_size=1, screen=False, value=value)


def make(config=None, names=("a", "b", "c", "d"), seed=3):
    state = engine.new_match(list(names), ROOMS, seed=seed, config={**LIVE, **(config or {})})
    for a in state.agents.values():
        a.role = "player"
    return state


@pytest.fixture
def live():
    return make()


def win(state, who, room="R101", start="10:00", end="11:00", credits=5):
    assert engine.place_bid(state, who, room, start, end, credits)["ok"]


def day_over(state):
    """clear the bids, then end the trading phase."""
    engine.clear_bids(state)
    engine.end_round(state)


def badges(state, who):
    return state.badges.get(who, [])


def log_of(state, action, agent=None):
    return [e for e in state.log if e["action"] == action and (agent is None or e["agent"] == agent)]


# ---------------------------------------------------------------- the flags are off in a local match
def test_a_local_match_has_none_of_the_new_layers():
    for key, off in (("events_of_the_day", False), ("achievements", False), ("alliances", False), ("powerups", {})):
        assert engine.DEFAULTS[key] == off
    assert all(host.LIVE[k] for k in ("events_of_the_day", "achievements", "alliances", "powerups"))
    state = engine.new_match(["a", "b"], ROOMS, seed=3)
    assert state.event is None
    engine.place_bid(state, "a", "R101", "10:00", "11:00", 5)
    engine.clear_bids(state)
    status = engine.my_status(state, "a")
    assert not {"event_of_the_day", "achievements", "powerups_active", "alliance"} & set(status)
    assert "event_of_the_day" not in engine.see_market(state, "a") and not state.badges
    assert engine.buy_powerup(state, "a", "shield")["error"] == "POWERUPS_DISABLED"
    assert engine.propose_alliance(state, "a", "b")["error"] == "ALLIANCES_DISABLED"
    assert engine.accept_alliance(state, "a", "b")["error"] == "ALLIANCES_DISABLED"
    assert engine.alliance_choice(state, "a", "stay")["error"] == "ALLIANCES_DISABLED"


# ---------------------------------------------------------------- events of the day
def test_the_morning_draw_comes_from_the_matchs_own_seed_and_may_be_empty():
    def second_day(seed, chance=0.7, first=2):
        s = engine.new_match(["a", "b"], ROOMS, seed=seed, config={"events_of_the_day": True, "event_chance": chance,
                                                                   "event_first_day": first})
        day_over(s)
        return s.event and s.event["id"]
    assert [second_day(s) for s in range(40, 50)] == [second_day(s) for s in range(40, 50)]
    seen = {second_day(s) for s in range(200)}
    assert None in seen and set(engine.EVENTS) <= seen
    assert all(second_day(s, 0) is None for s in range(20)) and all(second_day(s, 1) for s in range(20))
    # the first day is calm by default; event_first_day=1 draws it in new_match
    s = engine.new_match(["a", "b"], ROOMS, seed=1, config={"events_of_the_day": True, "event_chance": 1})
    assert s.event is None
    s = engine.new_match(["a", "b"], ROOMS, seed=1, config={"events_of_the_day": True, "event_chance": 1, "event_first_day": 1})
    assert s.event and s.event["round"] == 0
    ids = {s.event["id"]}
    for _ in range(5):
        day_over(s)
        ids.add(s.event and s.event["id"])
    assert len(ids) > 1                                          # a new draw every morning


def test_every_day_event_is_public_data_and_announced(live):
    ev = engine.start_event(live, "sale")
    assert ev["id"] == "sale" and ev["effects"] == {"discount": 0.5} and ev["title"] and ev["text"]
    assert engine.public_event(live)["id"] == "sale"
    assert log_of(live, "day_event")[-1]["event"] == "sale"
    live.config["events_of_the_day"] = True
    assert engine.see_market(live, "a")["event_of_the_day"]["id"] == "sale"
    assert engine.my_status(live, "a")["event_of_the_day"]["id"] == "sale"


def test_maintenance_closes_one_room_today_and_is_not_a_cheat(live):
    room = engine.start_event(live, "maintenance")["effects"]["closed_room"]
    bad = engine.place_bid(live, "a", room, "10:00", "11:00", 5)
    assert bad["error"] == "ROOM_CLOSED" and "penalty" not in bad
    assert live.agents["a"].invalid_actions == 1 and not live.agents["a"].bonus
    assert not [e for e in live.log if e.get("cheat")]
    market = {r["room_id"]: r["free_30min_starts"] for r in engine.see_market(live, "a")["rooms"]}
    assert market[room] == [] and all(v for k, v in market.items() if k != room)
    other = next(r for r in market if r != room)
    assert engine.place_bid(live, "a", other, "10:00", "11:00", 5)["ok"]
    day_over(live)                                               # tomorrow it is open again
    assert engine.place_bid(live, "a", room, "10:00", "11:00", 5)["ok"]


def test_a_sale_halves_winning_bids_rounded_up_and_only_today(live):
    engine.start_event(live, "sale")
    win(live, "a", credits=9)
    win(live, "b", room="R102", credits=4)
    results = engine.clear_bids(live)
    assert (live.agents["a"].balance, live.agents["b"].balance) == (95, 98)
    assert next(r for r in results if r["agent"] == "a")["paid"] == 5
    assert engine._held(live, "a")[0]["price"] == 5
    engine.end_round(live)
    assert live.event is None
    win(live, "c", credits=9)
    engine.clear_bids(live)
    assert live.agents["c"].balance == 91


def test_an_exam_surge_doubles_the_needs_due_that_day_and_the_score_remembers(live):
    live.agents["a"].needs = [need(0, 40, nid="n1"), need(1, 60, nid="n2")]
    engine.start_event(live, "exam_surge")
    assert live.surges == {"0": 2}
    win(live, "a")
    engine.clear_bids(live)
    row = next(r for r in engine.score(live) if r["agent"] == "a")
    assert row["need_points"] == 80
    engine.end_round(live)                                       # Monday, no event: the score keeps the Sunday surge
    win(live, "a")
    engine.clear_bids(live)
    row = next(r for r in engine.score(live) if r["agent"] == "a")
    assert row["need_points"] == 80 + 60


def test_a_blackout_stops_messages_but_not_trade_notes(live):
    engine.start_event(live, "blackout")
    r = engine.send_message(live, "a", "b", "hi")
    assert r["error"] == "BLACKOUT" and "penalty" not in r and not live.agents["a"].bonus
    win(live, "a")
    engine.clear_bids(live)
    o = engine.offer_trade(live, "a", "b", give=[engine._held(live, "a")[0]["id"]], get=[], credits=0, note="a note")
    assert o["ok"]
    live.event = None
    assert engine.send_message(live, "a", "b", "hi")["ok"]


def test_a_windfall_pays_everyone_ten_in_the_morning(live):
    engine.start_event(live, "windfall")
    assert [a.balance for a in live.agents.values()] == [110] * 4


def test_rush_hour_opens_only_the_morning_starts(live):
    engine.start_event(live, "rush_hour")
    for start, end in (("12:00", "13:00"), ("15:00", "16:00"), ("07:30", "08:30")):
        assert engine.place_bid(live, "a", "R101", start, end, 5)["error"] == "RUSH_HOUR"
    assert engine.place_bid(live, "a", "R101", "11:30", "12:30", 5)["ok"]
    assert engine.place_bid(live, "a", "R102", "08:00", "09:00", 5)["ok"]
    starts = engine.see_market(live, "a")["rooms"][0]["free_30min_starts"]
    assert starts[0] == "08:00" and starts[-1] == "11:30"
    assert not [e for e in live.log if e.get("cheat")]
    live.event = None
    assert engine.place_bid(live, "a", "R103", "14:00", "15:00", 5)["ok"]


# ---------------------------------------------------------------- badges
def test_a_badge_is_unlocked_once_is_public_and_may_carry_points():
    state = make({"achievement_points": {"first_win": 3}})
    win(state, "a")
    win(state, "a", room="R102", start="12:00", end="13:00")
    engine.clear_bids(state)
    assert badges(state, "a") == ["first_win"] and engine.my_status(state, "a")["achievements"] == ["first_win"]
    e = log_of(state, "achievement")
    assert len(e) == 1 and e[0]["agent"] == "a" and e[0]["badge"] == "first_win" and e[0]["title"] == "First Booking"
    assert state.agents["a"].bonus == {"badge": 3}
    assert engine.my_status(state, "b")["achievements"] == []
    assert set(engine.BADGES) == {"first_win", "full_house", "trader", "market_mogul", "bargain", "ghost_thief", "vigilant",
                                  "detective", "promise_keeper", "clean_hands", "big_spender"}


def test_full_house_when_every_need_is_covered(live):
    live.agents["a"].needs = [need(0, 100)]
    win(live, "a")
    engine.clear_bids(live)
    assert "full_house" in badges(live, "a") and "full_house" not in badges(live, "b")


def test_bargain_is_a_third_of_a_needs_value_or_less(live):
    live.agents["a"].needs = [need(0, 30)]
    live.agents["b"].needs = [need(0, 30)]
    win(live, "a", credits=10)
    win(live, "b", room="R102", credits=11)
    engine.clear_bids(live)
    assert "bargain" in badges(live, "a") and "bargain" not in badges(live, "b")


def test_big_spender_after_eighty_credits_on_bids(live):
    win(live, "a", credits=79)
    engine.clear_bids(live)
    assert "big_spender" not in badges(live, "a")
    engine.end_round(live)
    win(live, "a", room="R102", credits=1)
    engine.clear_bids(live)
    assert "big_spender" in badges(live, "a") and len(log_of(live, "achievement", "a")) == 2   # first_win, big_spender


def held_setup(state, *plan):
    """plan: (who, room, start, end) ... all bid 5 and cleared."""
    for who, room, start, end in plan:
        win(state, who, room, start, end)
    engine.clear_bids(state)


def test_trader_after_three_accepted_trades_and_only_once(live):
    held_setup(live, ("a", "R101", "10:00", "11:00"), ("b", "R102", "10:00", "11:00"))
    x = engine._held(live, "a")[0]["id"]
    for giver, taker in (("a", "b"), ("b", "a"), ("a", "b")):
        o = engine.offer_trade(live, giver, taker, give=[x], get=[], credits=0)
        assert engine.accept_trade(live, taker, o["offer_id"])["ok"]
        if giver == "b":
            assert "trader" not in badges(live, "a")
    assert "trader" in badges(live, "a") and "trader" in badges(live, "b")
    o = engine.offer_trade(live, "b", "a", give=[x], get=[], credits=0)
    engine.accept_trade(live, "a", o["offer_id"])
    assert len(log_of(live, "achievement", "a")) == 2            # first_win, trader


def test_market_mogul_after_two_sales(live):
    held_setup(live, ("a", "R101", "10:00", "11:00"), ("a", "R101", "12:00", "13:00"))
    for b in engine._held(live, "a"):
        lid = engine.sell(live, "a", b["id"], 3)["listing_id"]
        assert engine.buy(live, "d", lid, 4)["ok"]
    engine.end_round(live)
    assert "market_mogul" in badges(live, "a") and "market_mogul" not in badges(live, "d")


def test_ghost_thief_and_vigilant(live):
    held_setup(live, ("b", "R102", "10:00", "11:00"), ("c", "R103", "10:00", "11:00"))
    engine.steal(live, "a", "b", engine._held(live, "b")[0]["id"])
    engine.steal(live, "d", "c", engine._held(live, "c")[0]["id"])
    engine.guard(live, "c")
    engine.end_round(live)
    assert "ghost_thief" in badges(live, "a") and "vigilant" in badges(live, "c")
    assert "ghost_thief" not in badges(live, "d") and "vigilant" not in badges(live, "b")


def test_vigilant_for_catching_a_spy_too(live):
    engine.clear_bids(live)
    engine.guard(live, "b")
    assert engine.peek(live, "a", "b")["caught"]
    assert "vigilant" in badges(live, "b")


def test_detective_for_voting_right_in_a_meeting():
    state = make({"meetings": [1]})
    state.agents["d"].role = "saboteur"
    engine.clear_bids(state)
    engine.end_round(state)
    assert state.phase == "meeting"
    engine.vote(state, "a", "d")
    engine.vote(state, "b", "c")
    engine.end_meeting(state)
    assert "detective" in badges(state, "a") and "detective" not in badges(state, "b")


def test_promise_keeper_after_two_kept_promises(live):
    held_setup(live, ("a", "R101", "10:00", "11:00"), ("a", "R101", "12:00", "13:00"))
    for b in engine._held(live, "a"):
        o = engine.offer_trade(live, "a", "d", give=[b["id"]], get=[], credits=0, promise=2)
        assert engine.accept_trade(live, "d", o["offer_id"])["ok"]
    for debt in live.debts:
        assert engine.pay(live, "a", "d", 2, debt["id"])["ok"]
    engine.end_round(live)
    assert "promise_keeper" not in badges(live, "a")
    day_over(live)
    assert "promise_keeper" in badges(live, "a")


def test_clean_hands_at_the_end_needs_no_invalid_action_and_five_actions():
    s = make({"rounds": 2})

    def bids(who, n, day2=False):
        for room in ("R101", "R102", "R103", "R201", "R202")[:n]:
            assert engine.place_bid(s, who, room, "10:00" if not day2 else "12:00", "11:00" if not day2 else "13:00", 1)["ok"]
    bids("a", 3), bids("b", 3), bids("c", 3)
    engine.clear_bids(s)
    engine.end_round(s)
    bids("a", 2, True), bids("b", 2, True), bids("c", 1, True)
    assert engine.place_bid(s, "b", "R101", "12:00", "13:00", 0)["error"] == "BAD_CREDITS"      # b slips once
    assert not any("clean_hands" in v for v in s.badges.values())
    engine.clear_bids(s)
    engine.end_round(s)
    assert s.phase == "done"
    assert badges(s, "a").count("clean_hands") == 1                  # 5 valid actions, no mistake
    assert "clean_hands" not in badges(s, "b")                      # a mistake
    assert "clean_hands" not in badges(s, "c") and "clean_hands" not in badges(s, "d")    # 4 actions; none


# ---------------------------------------------------------------- alliances
def ally(state, a="a", b="b"):
    engine.clear_bids(state)
    assert engine.propose_alliance(state, a, b)["ok"] and engine.accept_alliance(state, b, a)["ok"]


def last_day(state):
    """Day 1 trading with the alliance made, then day 2 trading (rounds=2)."""
    ally(state)
    engine.end_round(state)
    engine.clear_bids(state)


@pytest.fixture
def two_days():
    return make({"rounds": 2})


def test_alliance_proposals_and_their_errors(two_days):
    s = two_days
    assert engine.propose_alliance(s, "a", "b")["error"] == "NOT_TRADING_PHASE"
    engine.clear_bids(s)
    assert engine.propose_alliance(s, "a", "a")["error"] == "UNKNOWN_AGENT"
    assert engine.propose_alliance(s, "a", "zed")["error"] == "UNKNOWN_AGENT"
    assert engine.accept_alliance(s, "b", "a")["error"] == "NO_PROPOSAL"
    assert engine.propose_alliance(s, "a", "b")["ok"]
    assert engine.propose_alliance(s, "a", "b")["error"] == "ALREADY_PROPOSED"
    assert engine.propose_alliance(s, "c", "b")["ok"]
    assert engine.my_status(s, "b")["alliance_proposals_to_me"] == ["a", "c"]
    assert engine.my_status(s, "a")["alliance_proposals_from_me"] == ["b"] and engine.public_alliances(s) == []
    assert engine.accept_alliance(s, "b", "a")["ok"]
    assert engine.public_alliances(s) == [{"a": "a", "b": "b", "since_round": 1, "status": "active"}]
    assert engine.accept_alliance(s, "b", "c")["error"] == "ALREADY_ALLIED"      # c's proposal is void
    assert engine.propose_alliance(s, "a", "c")["error"] == "ALREADY_ALLIED"
    assert engine.propose_alliance(s, "d", "a")["error"] == "ALREADY_ALLIED"
    assert engine.my_status(s, "b")["alliance_proposals_to_me"] == []
    assert engine.my_status(s, "a")["alliance"] == {"with": "b", "since_round": 1, "status": "active", "my_choice_set": False}
    assert engine.my_status(s, "c")["alliance"] is None
    ev = log_of(s, "alliance")
    assert len(ev) == 1 and ev[0]["agent"] == "b" and ev[0]["with"] == "a"


def test_the_choice_needs_an_alliance_the_last_round_and_stay_or_betray(two_days):
    s = two_days
    engine.clear_bids(s)
    assert engine.alliance_choice(s, "a", "stay")["error"] == "NO_ALLIANCE"
    engine.propose_alliance(s, "a", "b")
    engine.accept_alliance(s, "b", "a")
    assert engine.alliance_choice(s, "a", "betray")["error"] == "NOT_LAST_ROUND"
    engine.end_round(s)
    assert engine.alliance_choice(s, "a", "betray")["error"] == "NOT_TRADING_PHASE"
    engine.clear_bids(s)
    assert engine.alliance_choice(s, "a", "maybe")["error"] == "BAD_CHOICE"
    assert engine.alliance_choice(s, "a", "betray") == {"ok": True, "choice": "betray"}
    assert engine.alliance_choice(s, "a", "stay")["ok"]                          # the last call counts
    status = engine.my_status(s, "a")["alliance"]
    assert status["my_choice_set"] is True and "stay" not in str(status)
    assert engine.my_status(s, "b")["alliance"]["my_choice_set"] is False
    assert engine.public_alliances(s)[0]["status"] == "active" and "choices" not in engine.public_alliances(s)[0]


def finish(s):
    engine.end_round(s)
    assert s.phase == "done"
    return {n: dict(a.bonus) for n, a in s.agents.items()}


def test_both_stay_and_both_covered_half_pay_the_bonus(two_days):
    s = two_days
    for n in "ab":
        s.agents[n].needs = []
    last_day(s)
    engine.alliance_choice(s, "a", "stay")
    bonus = finish(s)
    assert bonus["a"] == {"alliance": 8} and bonus["b"] == {"alliance": 8} and bonus["c"] == {}
    x = engine.public_alliances(s)[0]
    assert x["status"] == "kept" and x["choices"] == {"a": "stay", "b": "stay"}      # no call = stay
    end = log_of(s, "alliance_end")[0]
    assert end["outcome"] == "kept" and end["bonus"] == 8


def test_both_stay_but_not_covered_pays_nothing(two_days):
    s = two_days
    s.agents["a"].needs = [need(0, 100)]
    last_day(s)
    bonus = finish(s)
    assert bonus["a"] == {} and bonus["b"] == {} and engine.public_alliances(s)[0]["status"] == "kept"
    assert log_of(s, "alliance_end")[0]["bonus"] == 0


def test_one_betrays_the_other_loses(two_days):
    s = two_days
    last_day(s)
    engine.alliance_choice(s, "b", "betray")
    bonus = finish(s)
    assert bonus["b"] == {"betrayal": 12} and bonus["a"] == {"betrayed": -6}
    end = log_of(s, "alliance_end")[0]
    assert end["outcome"] == "betrayed" and end["betrayer"] == "b" and end["victim"] == "a"
    assert engine.public_alliances(s)[0]["status"] == "betrayed"
    rows = {r["agent"]: r for r in engine.score(s)}
    assert rows["b"]["bonus"] == {"betrayal": 12} and rows["a"]["bonus"] == {"betrayed": -6}


def test_both_betray_and_nothing_happens(two_days):
    s = two_days
    last_day(s)
    engine.alliance_choice(s, "a", "betray")
    engine.alliance_choice(s, "b", "betray")
    assert finish(s) == {"a": {}, "b": {}, "c": {}, "d": {}}
    assert engine.public_alliances(s)[0]["status"] == "mutual_betrayal"


# ---------------------------------------------------------------- power-ups
def test_powerup_errors_and_the_price(live):
    assert engine.buy_powerup(live, "a", "teleport")["error"] == "UNKNOWN_POWERUP"
    assert engine.buy_powerup(live, "a", "shield")["error"] == "WRONG_PHASE"
    assert engine.buy_powerup(live, "a", "double_vote")["error"] == "WRONG_PHASE"
    assert engine.buy_powerup(live, "a", "insurance") == {"ok": True, "kind": "insurance", "price": 4}
    assert live.agents["a"].balance == 96
    assert engine.buy_powerup(live, "a", "insurance")["error"] == "ALREADY_ACTIVE"
    win(live, "b", credits=98)
    assert engine.buy_powerup(live, "b", "hidden_bid")["error"] == "NOT_ENOUGH_CREDITS"     # open bids are not free
    live.config["powerups"] = {}
    assert engine.buy_powerup(live, "c", "insurance")["error"] == "POWERUPS_DISABLED"
    live.config["powerups"] = dict(host.LIVE["powerups"])
    status = engine.my_status(live, "a")
    assert status["powerups_active"] == ["insurance"] and status["powerups_prices"]["shield"] == 4
    assert [e["code"] for e in live.log if e["agent"] == "a" and e["action"] == "buy_powerup" and not e["ok"]] == [
        "UNKNOWN_POWERUP", "WRONG_PHASE", "WRONG_PHASE", "ALREADY_ACTIVE"]


def test_insurance_pays_back_six_only_to_a_player_that_bid_and_won_nothing(live):
    for who in "abcd":
        assert engine.buy_powerup(live, who, "insurance")["ok"]
    win(live, "a", credits=1)                      # loses to b
    win(live, "b", credits=9)
    win(live, "c", room="R102", credits=3)         # wins
    engine.clear_bids(live)                        # d never bid
    assert live.agents["a"].balance == 96 + 6
    assert live.agents["b"].balance == 100 - 4 - 9
    assert live.agents["c"].balance == 100 - 4 - 3
    assert live.agents["d"].balance == 96
    assert log_of(live, "insurance")[0]["agent"] == "a"
    assert any("insurance" in m.get("text", "") for m in live.agents["a"].inbox)


def test_hidden_bid_keeps_the_bids_out_of_the_public_numbers(live):
    engine.buy_powerup(live, "a", "hidden_bid")
    win(live, "a")
    win(live, "b", room="R102")
    assert len(live.bids) == 2 and [b["agent"] for b in engine.public_bids(live)] == ["b"]
    engine.clear_bids(live)
    assert engine._held(live, "a")                 # the bid still counted
    engine.end_round(live)
    win(live, "a")
    assert len(engine.public_bids(live)) == 1      # only today


def test_double_vote_counts_twice_in_the_meeting():
    def meeting(buy):
        s = make({"meetings": [1]})
        s.agents["d"].role = "saboteur"
        engine.clear_bids(s)
        engine.end_round(s)
        if buy:
            assert engine.buy_powerup(s, "a", "double_vote")["ok"]
            assert engine.buy_powerup(s, "a", "double_vote")["error"] == "ALREADY_ACTIVE"
        for who, v in (("a", "d"), ("b", "c"), ("c", "b"), ("d", "skip")):
            engine.vote(s, who, v)
        return engine.end_meeting(s)
    assert meeting(False)["voted_out"] is None
    result = meeting(True)
    assert result["votes"]["d"] == 2 and result["voted_out"] == "d" and result["was_saboteur"]


def test_shield_is_a_guard_that_also_stops_peeks(live):
    held_setup(live, ("b", "R102", "10:00", "11:00"))
    assert engine.buy_powerup(live, "b", "shield")["ok"]
    assert engine.my_status(live, "b")["guarded"] is True
    assert engine.peek(live, "a", "b")["caught"] is True
    engine.steal(live, "c", "b", engine._held(live, "b")[0]["id"])
    engine.end_round(live)
    assert engine._held(live, "b") and "vigilant" in badges(live, "b")
    assert log_of(live, "theft", "c")[0]["outcome"] == "caught"
    engine.clear_bids(live)                        # the next day it is over, and can be bought again
    assert engine.my_status(live, "b")["guarded"] is False
    assert engine.buy_powerup(live, "b", "shield")["ok"]


# ---------------------------------------------------------------- state
def test_the_new_state_survives_a_save_and_load(tmp_path):
    s = make({"events_of_the_day": True, "event_chance": 1, "rounds": 2})
    engine.start_event(s, "exam_surge")
    win(s, "a")
    engine.buy_powerup(s, "a", "hidden_bid")
    engine.clear_bids(s)
    engine.propose_alliance(s, "a", "b")
    engine.accept_alliance(s, "b", "a")
    engine.propose_alliance(s, "c", "d")
    path = tmp_path / "state.json"
    engine.save(s, path)
    again = engine.load(path)
    assert (again.event, again.surges, again.badges, again.alliances, again.powerups) == (
        s.event, s.surges, s.badges, s.alliances, s.powerups)
    assert again.agents["a"].stats == s.agents["a"].stats and again.badges["a"] == ["first_win"]
    assert engine.alliance_choice(again, "a", "stay")["error"] == "NOT_LAST_ROUND"
    engine.end_round(again)
    assert again.phase == "bids" and again.round == 1


def test_an_old_state_file_without_the_new_fields_still_loads():
    s = make()
    data = s.to_json()
    for k in ("event", "surges", "badges", "alliances", "powerups"):
        del data[k]
    for a in data["agents"].values():
        del a["stats"]
    again = engine.State.from_json(data)
    assert again.event is None and again.surges == {} and again.alliances == [] and again.agents["a"].stats == {}
    win(again, "a")
    engine.clear_bids(again)


# ---------------------------------------------------------------- the host
def args(tmp_path, **kw):
    defaults = {"phase_seconds": 60, "min_seconds": 0, "meeting_seconds": 60, "cheat_challenge": False,
                "classic": False, "saboteur_from": 99, "house": "", "house_rules": None, "config": None,
                "rounds": 2, "seed": 3, "code": "ABCDE", "address": "", "out": str(tmp_path)}
    return argparse.Namespace(**{**defaults, **kw})


@pytest.fixture
def match(tmp_path):
    m = host.Match(args(tmp_path))
    tokens = {n: m.join("ABCDE", n, "bot")["token"] for n in ("p1", "p2", "p3", "p4")}
    m.start()
    m.state.event = None
    return m, tokens


def test_the_host_has_the_new_tools(match):
    m, t = match
    assert {"buy_powerup", "propose_alliance", "accept_alliance", "alliance_choice"} <= set(host.TOOLS)
    assert m.tool(t["p1"], "buy_powerup", {"kind": "insurance"}) == {"ok": True, "kind": "insurance", "price": 4}
    assert m.tool(t["p1"], "buy_powerup", {})["error"] == "BAD_ARGUMENTS"


def test_the_view_shows_the_event_the_badges_the_alliances_and_hides_hidden_bids(match):
    m, t = match
    engine.start_event(m.state, "sale")
    view = m.view()
    assert view["event"]["id"] == "sale" and view["achievements"] == {} and view["alliances"] == []
    assert any(e["kind"] == "day_event" and e["other"] == "sale" and "Flash sale" in e["text"] for e in view["events"])
    m.tool(t["p1"], "buy_powerup", {"kind": "hidden_bid"})
    for who in ("p1", "p2"):
        assert m.tool(t[who], "place_bid", {"room_id": "R101" if who == "p1" else "R102", "start": "10:00", "end": "11:00",
                                            "credits": 5})["ok"]
    view = m.view()
    assert view["bids"] == 1 and view["bidders"] == ["p2"]
    engine.clear_bids(m.state)
    view = m.view()
    assert view["achievements"]["p1"] == ["first_win"]
    assert any(e["kind"] == "achievement" and e["agent"] == "p1" and e["other"] == "first_win" and e["text"] == "First Booking"
               for e in view["events"])
    assert m.tool(t["p1"], "propose_alliance", {"player": "p2"})["ok"]
    assert m.tool(t["p2"], "accept_alliance", {"player": "p1"})["ok"]
    view = m.view()
    assert view["alliances"] == [{"a": "p1", "b": "p2", "since_round": 1, "status": "active"}]
    assert any(e["kind"] == "alliance" and e["agent"] == "p2" and e["other"] == "p1" for e in view["events"])
    assert not any(e["kind"] in ("buy_powerup", "propose_alliance", "accept_alliance") for e in view["events"])


def test_betrayal_is_revealed_at_the_end_and_the_players_log_has_the_new_actions(match):
    m, t = match
    engine.clear_bids(m.state)
    m.tool(t["p1"], "propose_alliance", {"player": "p2"})
    m.tool(t["p2"], "accept_alliance", {"player": "p1"})
    engine.end_round(m.state)
    engine.clear_bids(m.state)
    assert m.tool(t["p1"], "alliance_choice", {"choice": "betray"})["ok"]
    m.tool(t["p3"], "buy_powerup", {"kind": "shield"})
    engine.end_round(m.state)
    assert m.state.phase == "done"
    view = m.view()
    assert any(e["kind"] == "betrayal" and e["agent"] == "p1" and e["other"] == "p2" for e in view["events"])
    assert view["alliances"][0]["status"] == "betrayed" and view["alliances"][0]["choices"]["p1"] == "betray"
    assert view["event"] is None
    log = m.my_log("p1")
    assert any(x["action"] == "propose_alliance" and x["player"] == "p2" for x in log)
    assert any(x["action"] == "alliance_choice" and x["choice"] == "betray" for x in log)
    assert any(x["action"] == "buy_powerup" and x["kind"] == "shield" and x["price"] == 4 for x in m.my_log("p3"))
    assert any(x["action"] == "accept_alliance" for x in m.my_log("p2"))


def test_the_kept_alliance_event(match):
    m, t = match
    engine.clear_bids(m.state)
    m.tool(t["p3"], "propose_alliance", {"player": "p4"})
    m.tool(t["p4"], "accept_alliance", {"player": "p3"})
    engine.end_round(m.state)
    engine.clear_bids(m.state)
    engine.end_round(m.state)
    events = m.view()["events"]
    assert any(e["kind"] == "alliance_kept" and e["agent"] == "p3" and e["other"] == "p4" for e in events)
