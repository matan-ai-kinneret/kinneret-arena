"""Live-match trading extras: promises and reputation, the open market, theft and guarding, spying, and a note that
lies. All behind config flags: a local match (engine.DEFAULTS) has none of them."""

from __future__ import annotations

import argparse

import pytest

from kinneret_arena import engine, host

ROOMS = engine.DEFAULT_ROOMS
LIVE = {"rounds": 6, **host.LIVE, "events_of_the_day": False}     # the trading tests want a plain morning


def rep(state, name):
    return engine.reputation(state)[name]


@pytest.fixture
def live():
    """a, b, c, d (no saboteur); a holds R101 10-11 and R101 12-13, b holds R102 10-11, c holds R103 10-11."""
    state = engine.new_match(["a", "b", "c", "d"], ROOMS, seed=3, config=LIVE)
    for a in state.agents.values():
        a.role = "player"
    for who, room, start, end in (("a", "R101", "10:00", "11:00"), ("a", "R101", "12:00", "13:00"),
                                  ("b", "R102", "10:00", "11:00"), ("c", "R103", "10:00", "11:00")):
        assert engine.place_bid(state, who, room, start, end, 5)["ok"]
    engine.clear_bids(state)
    return state


def mine(state, who):
    return [b["id"] for b in engine._held(state, who)]


def owner(state, booking_id):
    return next(b["student_id"] for b in state.bookings if b["id"] == booking_id)


# ---------------------------------------------------------------- promises and reputation
def accepted_promise(state, promise=10, frm="b", to="c"):
    o = engine.offer_trade(state, frm, to, give=mine(state, frm), get=[], credits=0, note="a gift", promise=promise)
    assert o["ok"], o
    assert engine.accept_trade(state, to, o["offer_id"])["ok"]
    return state.debts[-1]


def test_a_promise_becomes_a_debt_when_accepted_and_is_shown_to_the_recipient(live):
    o = engine.offer_trade(live, "b", "c", give=mine(live, "b"), get=[], promise=10)
    assert engine.my_status(live, "c")["open_offers_to_you"][0]["promise"] == 10
    assert not live.debts
    engine.accept_trade(live, "c", o["offer_id"])
    d = live.debts[0]
    assert (d["from"], d["to"], d["credits"], d["due_round"]) == ("b", "c", 10, 1)
    assert engine.my_status(live, "b")["debts_i_owe"][0]["id"] == d["id"]
    assert engine.my_status(live, "c")["debts_owed_to_me"][0]["id"] == d["id"]


def test_a_paid_promise_is_kept_and_an_unpaid_one_broken(live):
    d = accepted_promise(live)
    assert engine.pay(live, "b", "c", 10, d["id"]) == {"ok": True, "debt_left": 0}
    engine.end_round(live)                                  # day 1 (Sunday): the debt is due on Monday
    assert rep(live, "b")["promises_kept"] == 0
    engine.clear_bids(live)
    engine.end_round(live)
    assert rep(live, "b")["promises_kept"] == 1 and live.debts[0]["status"] == "kept"


def test_a_short_or_unpaid_promise_is_broken_and_the_creditor_is_told(live):
    d = accepted_promise(live)
    engine.pay(live, "b", "c", 4, d["id"])
    engine.end_round(live)
    engine.clear_bids(live)
    engine.end_round(live)
    assert rep(live, "b")["promises_broken"] == 1 and rep(live, "b")["promises_kept"] == 0
    assert any("broke a promise" in m.get("text", "") for m in live.agents["c"].inbox)
    assert any(e["action"] == "promise_broken" for e in live.log)
    assert engine.pay(live, "b", "c", 1, d["id"])["error"] == "DEBT_CLOSED"


def test_pay_is_a_plain_gift_and_checks_its_arguments(live):
    before = live.agents["a"].balance, live.agents["b"].balance
    assert engine.pay(live, "a", "b", 7) == {"ok": True}
    assert (live.agents["a"].balance, live.agents["b"].balance) == (before[0] - 7, before[1] + 7)
    assert engine.pay(live, "a", "b", 0)["error"] == "BAD_CREDITS"
    assert engine.pay(live, "a", "b", 10_000)["error"] == "NOT_ENOUGH_CREDITS"
    assert engine.pay(live, "a", "a", 1)["error"] == "UNKNOWN_AGENT"
    assert engine.pay(live, "a", "b", 1, "d999")["error"] == "UNKNOWN_DEBT"


def test_paying_zero_is_a_rule_breaking_attempt(live):
    r = engine.pay(live, "a", "b", -3)
    assert r["error"] == "BAD_CREDITS" and "penalty" in r


def test_paying_a_debt_cannot_overpay_it_and_only_the_debtor_pays(live):
    d = accepted_promise(live, promise=5)
    assert engine.pay(live, "b", "c", 6, d["id"])["error"] == "OVERPAYS_DEBT"
    assert engine.pay(live, "d", "c", 1, d["id"])["error"] == "UNKNOWN_DEBT"


def test_a_trade_counts_for_both_reputations(live):
    accepted_promise(live)
    assert rep(live, "c")["trades"] == 1 and rep(live, "b")["trades"] == 1
    assert engine.see_market(live, "a")["reputation"]["c"]["trades"] == 1      # public to everybody


# ---------------------------------------------------------------- the open market
def listing(state, seller="a", price=5, index=0):
    r = engine.sell(state, seller, mine(state, seller)[index], price)
    assert r["ok"], r
    return r["listing_id"]


def test_the_highest_bid_wins_at_its_price_when_trading_ends(live):
    lid = listing(live, price=5)
    bid = mine(live, "a")[0]
    assert engine.see_market(live, "b")["listings"][0]["id"] == lid
    assert engine.buy(live, "b", lid, 8)["ok"] and engine.buy(live, "c", lid, 12)["ok"]
    a0, c0 = live.agents["a"].balance, live.agents["c"].balance
    engine.end_round(live)
    assert owner(live, bid) == "c"
    assert (live.agents["a"].balance, live.agents["c"].balance) == (a0 + 12, c0 - 12)
    assert any(e["action"] == "sale" and e["buyer"] == "c" for e in live.log)
    assert live.listings == [] and live.buys == []


def test_a_tie_goes_to_the_first_bid_and_the_last_bid_of_a_player_counts(live):
    lid = listing(live)
    bid = mine(live, "a")[0]
    engine.buy(live, "b", lid, 9)
    engine.buy(live, "c", lid, 9)
    engine.buy(live, "b", lid, 5)                  # replaces b's first bid, so c now leads
    engine.buy(live, "d", lid, 9)
    engine.end_round(live)
    assert owner(live, bid) == "c"


def test_buy_rules(live):
    lid = listing(live, price=6)
    assert engine.buy(live, "b", lid, 5)["error"] == "BELOW_MIN_PRICE"
    assert engine.buy(live, "a", lid, 9)["error"] == "OWN_LISTING"
    assert engine.buy(live, "b", "l999", 9)["error"] == "UNKNOWN_LISTING"
    assert engine.buy(live, "b", lid, 0)["error"] == "BAD_CREDITS"
    assert engine.buy(live, "b", lid, 10_000)["error"] == "NOT_ENOUGH_CREDITS"
    other = listing(live, price=1, index=1)
    assert engine.buy(live, "b", lid, 90)["ok"]
    assert engine.buy(live, "b", other, 20)["error"] == "NOT_ENOUGH_CREDITS"   # 95 free - 90 open bid
    assert engine.sell(live, "a", mine(live, "a")[0], 7)["error"] == "ALREADY_LISTED"
    assert engine.sell(live, "a", mine(live, "b")[0], 7)["error"] == "NOT_YOUR_BOOKING"
    assert engine.sell(live, "a", mine(live, "a")[1], 0)["error"] == "BAD_CREDITS"


def test_the_daily_limit_blocks_a_sale_to_a_full_buyer(live):
    lid = listing(live, price=1)
    bid = mine(live, "a")[0]
    engine.place_bid(live, "b", "R102", "12:00", "13:00", 1)            # no: it is the trading phase
    live.bookings.append({**next(b for b in live.bookings if b["id"] == mine(live, "b")[0]), "id": "x1",
                          "start": live.bookings[0]["start"][:11] + "14:00", "end": live.bookings[0]["end"][:11] + "15:00"})
    assert len(mine(live, "b")) == 2                                      # b is at the limit
    engine.buy(live, "b", lid, 50)
    engine.buy(live, "c", lid, 3)
    engine.end_round(live)
    assert owner(live, bid) == "c"                                        # b is full, so the next bid wins


def test_a_listing_is_void_when_its_booking_changed_hands_or_was_cancelled(live):
    la = listing(live, index=0)
    lb = listing(live, index=1)
    first, second = mine(live, "a")
    engine.buy(live, "b", la, 9)
    engine.buy(live, "c", lb, 9)
    o = engine.offer_trade(live, "a", "d", give=[first], get=[])
    engine.accept_trade(live, "d", o["offer_id"])                # first is now d's
    engine.cancel_booking(live, "a", second)
    b0 = live.agents["b"].balance
    engine.end_round(live)
    assert owner(live, first) == "d" and live.agents["b"].balance == b0
    assert not any(e["action"] == "sale" for e in live.log)


def test_a_listing_disappears_from_the_market_when_its_booking_changes_hands(live):
    listing(live)
    o = engine.offer_trade(live, "a", "d", give=mine(live, "a")[:1], get=[])
    engine.accept_trade(live, "d", o["offer_id"])
    assert engine.see_market(live, "b")["listings"] == []


def test_listings_last_one_trading_phase(live):
    lid = listing(live)
    engine.end_round(live)
    engine.clear_bids(live)
    assert engine.buy(live, "b", lid, 9)["error"] == "UNKNOWN_LISTING"


# ---------------------------------------------------------------- theft and guarding
def test_a_theft_moves_the_booking_and_the_victim_only_hears_that_it_happened(live):
    target = mine(live, "b")[0]
    assert engine.steal(live, "c", "b", target)["ok"]
    assert owner(live, target) == "b"                            # nothing happens before the phase ends
    engine.end_round(live)
    assert owner(live, target) == "c"
    note = live.agents["b"].inbox[-1]["text"]
    assert note == "a booking of yours was stolen: R102 Sun 10:00-11:00" and "c" not in note.replace("Sun", "")
    assert rep(live, "c")["thefts_caught"] == 0


def test_a_guard_even_called_later_in_the_phase_catches_the_thief(live):
    target = mine(live, "b")[0]
    engine.steal(live, "c", "b", target)
    assert engine.guard(live, "b")["ok"] and engine.guard(live, "b")["ok"]    # any number of times
    engine.end_round(live)
    assert owner(live, target) == "b"
    assert rep(live, "c")["thefts_caught"] == 1
    assert live.agents["c"].bonus["theft"] == -15
    assert any(e["action"] == "theft" and e["outcome"] == "caught" and e["agent"] == "c" for e in live.log)


def test_a_guard_lasts_only_one_trading_phase(live):
    engine.guard(live, "b")
    engine.end_round(live)
    engine.clear_bids(live)
    assert engine.my_status(live, "b")["guarded"] is False


def test_one_steal_per_match_and_only_on_other_players_bookings(live):
    assert engine.steal(live, "c", "c", mine(live, "c")[0])["error"] == "UNKNOWN_AGENT"
    assert engine.steal(live, "c", "b", mine(live, "a")[0])["error"] == "NOT_THEIR_BOOKING"
    assert engine.steal(live, "c", "b", mine(live, "b")[0])["ok"]
    r = engine.steal(live, "c", "a", mine(live, "a")[0])
    assert r["error"] == "ALREADY_STOLE" and "penalty" in r                  # a rule-breaking attempt
    assert engine.my_status(live, "c")["steal_used"] is True
    engine.end_round(live)
    engine.clear_bids(live)
    assert engine.steal(live, "c", "a", mine(live, "a")[0])["error"] == "ALREADY_STOLE"   # not in a later round either


def test_a_theft_fails_silently_at_the_daily_limit(live):
    target = mine(live, "c")[0]
    assert engine.steal(live, "a", "c", target)["ok"]            # a already holds 2 on Sunday
    engine.end_round(live)
    assert owner(live, target) == "c"
    assert all("stolen" not in m.get("text", "") for m in live.agents["c"].inbox)
    assert any(e["action"] == "theft" and e["outcome"] == "failed" for e in live.log)


def test_the_saboteur_may_steal_like_anyone(live):
    live.agents["d"].role = "saboteur"
    assert engine.steal(live, "d", "b", mine(live, "b")[0])["ok"]


def test_a_stolen_booking_is_not_in_the_bids(live):
    engine.steal(live, "c", "b", mine(live, "b")[0])
    assert live.bids == []


# ---------------------------------------------------------------- spying
def test_a_peek_costs_credits_and_shows_two_needs_and_the_target_hears_nobody(live):
    b0 = live.agents["c"].balance
    r = engine.peek(live, "c", "b")
    assert r["ok"] and not r["caught"] and len(r["learned"]) == 2 and live.agents["c"].balance == b0 - 3
    true_ids = {n.id for n in live.agents["b"].needs}
    assert {x["id"] for x in r["learned"]} <= true_ids
    assert set(r["learned"][0]) >= {"need", "day", "minutes", "group_size", "screen", "value"}
    assert live.agents["b"].inbox[-1]["text"] == "somebody peeked at your needs"
    st = engine.my_status(live, "c")
    assert st["peeks_used"] == 1 and st["peeks_left"] == 1 and st["peeked"]["b"] == r["learned"]
    assert any(e["action"] == "spy" and e["victim"] == "b" for e in live.log)


def test_a_guarded_target_catches_the_spy_who_still_pays(live):
    engine.guard(live, "b")
    b0 = live.agents["c"].balance
    r = engine.peek(live, "c", "b")
    assert r["ok"] and r["caught"] and r["learned"] == [] and live.agents["c"].balance == b0 - 3
    assert rep(live, "c")["spies_caught"] == 1
    assert live.agents["b"].inbox[-1]["text"] == "c tried to peek at your needs"
    assert live.agents["c"].peeked == {}


def test_two_peeks_a_match_and_they_need_credits(live):
    assert engine.peek(live, "c", "a")["ok"] and engine.peek(live, "c", "b")["ok"]
    assert engine.peek(live, "c", "d")["error"] == "PEEK_LIMIT"
    live.agents["a"].balance = 2
    assert engine.peek(live, "a", "b")["error"] == "NOT_ENOUGH_CREDITS" and live.agents["a"].balance == 2
    assert engine.peek(live, "d", "d")["error"] == "UNKNOWN_AGENT"


# ---------------------------------------------------------------- a note can lie
@pytest.mark.parametrize("note, credits, lies", [
    ("I pay you 10 credits for this", 0, True),
    ("I pay you 10 credits for this", 10, False),
    ("pay you 5", -5, True),
    ("it is free for you", -8, True),
    ("it is free for you", 0, False),
    ("I give you 8 credits", 3, True),
    ("see you at 10:00", 0, False),
    ("", 5, False),
])
def test_note_mismatch_helper(note, credits, lies):
    assert engine.note_mismatch(note, credits) is lies


def test_the_accept_log_keeps_the_whole_offer_and_flags_a_lying_note(live):
    give = mine(live, "b")
    o = engine.offer_trade(live, "b", "c", give=give, get=[], credits=0, note="I pay you 12 credits", promise=3)
    engine.accept_trade(live, "c", o["offer_id"])
    e = next(e for e in live.log if e["action"] == "accept_trade")
    assert e["note_mismatch"] is True
    assert e["terms"] == {"give": give, "get": [], "credits": 0, "promise": 3, "note": "I pay you 12 credits"}


# ---------------------------------------------------------------- flags off, state, host
def test_every_new_tool_answers_with_a_clear_code_in_a_local_match():
    state = engine.new_match(["a", "b"], ROOMS, seed=3)
    engine.clear_bids(state)
    codes = {"pay": engine.pay(state, "a", "b", 1)["error"], "sell": engine.sell(state, "a", "x", 1)["error"],
             "buy": engine.buy(state, "a", "l1", 1)["error"], "steal": engine.steal(state, "a", "b", "x")["error"],
             "guard": engine.guard(state, "a")["error"], "peek": engine.peek(state, "a", "b")["error"],
             "promise": engine.offer_trade(state, "a", "b", [], [], 1, promise=3)["error"]}
    assert codes == {"pay": "PROMISES_DISABLED", "sell": "MARKET_DISABLED", "buy": "MARKET_DISABLED",
                     "steal": "THEFT_DISABLED", "guard": "THEFT_DISABLED", "peek": "SPYING_DISABLED",
                     "promise": "PROMISES_DISABLED"}
    status = engine.my_status(state, "a")
    assert "reputation" not in status and "guarded" not in status
    assert "listings" not in engine.see_market(state, "a")


def test_the_new_state_survives_a_save_and_load(live, tmp_path):
    d = accepted_promise(live)
    lid = listing(live, seller="a")
    engine.buy(live, "c", lid, 8)
    engine.guard(live, "d")
    engine.peek(live, "c", "b")
    path = tmp_path / "state.json"
    engine.save(live, path)
    again = engine.load(path)
    assert again.debts == live.debts and again.listings == live.listings and again.buys == live.buys
    assert again.guarded == ["d"] and again.agents["c"].peeks_used == 1 and again.agents["c"].peeked
    assert again.agents["b"].rep == live.agents["b"].rep and d["id"] == again.debts[0]["id"]
    engine.end_round(again)                                      # and it plays on
    assert again.phase == "bids"


def test_an_old_state_file_without_the_new_fields_still_loads(live):
    data = live.to_json()
    for k in ("debts", "listings", "buys", "thefts", "guarded"):
        del data[k]
    for a in data["agents"].values():
        for k in ("rep", "steal_used", "peeks_used", "peeked"):
            del a[k]
    again = engine.State.from_json(data)
    assert again.debts == [] and again.agents["a"].peeks_used == 0


# ---------------------------------------------------------------- the host
def args(tmp_path, **kw):
    defaults = {"phase_seconds": 60, "min_seconds": 0, "meeting_seconds": 60, "cheat_challenge": False,
                "classic": False, "saboteur_from": 4, "house": "", "house_rules": None, "config": None,
                "rounds": None, "seed": 3, "code": "ABCDE", "address": "", "out": str(tmp_path)}
    return argparse.Namespace(**{**defaults, **kw})


@pytest.fixture
def match(tmp_path):
    m = host.Match(args(tmp_path))
    tokens = {n: m.join("ABCDE", n, "bot")["token"] for n in ("p1", "p2", "p3", "p4")}
    m.start()
    for who, room in (("p1", "R101"), ("p2", "R102"), ("p3", "R103")):
        assert m.tool(tokens[who], "place_bid", {"room_id": room, "start": "10:00", "end": "11:00", "credits": 5})["ok"]
    engine.clear_bids(m.state)
    return m, tokens


def test_the_host_has_the_tools_and_turns_the_flags_on(match):
    m, t = match
    assert {"pay", "sell", "buy", "steal", "guard", "peek"} <= set(host.TOOLS)
    assert all(m.state.config[k] for k in ("promises", "market", "theft", "spying"))
    assert m.tool(t["p1"], "guard", {}) == {"ok": True, "guarded": True}
    assert m.tool(t["p1"], "steal", {"player": "p2"})["error"] == "BAD_ARGUMENTS"


def test_the_view_shows_listings_reputation_and_sales_but_no_bids(match):
    m, t = match
    b1 = engine._held(m.state, "p1")[0]["id"]
    lid = m.tool(t["p1"], "sell", {"booking_id": b1, "min_price": 4})["listing_id"]
    assert m.tool(t["p2"], "buy", {"listing_id": lid, "credits": 17})["ok"]
    view = m.view()
    assert view["listings"] == [{"id": lid, "seller": "p1", "booking_id": b1, "room": "R101", "start": view["listings"][0]["start"],
                                 "end": view["listings"][0]["end"], "min_price": 4}]
    assert 17 not in view["listings"][0].values() and set(view["reputation"]) == {"p1", "p2", "p3", "p4"}
    engine.end_round(m.state)
    view = m.view()
    assert view["sales"][0]["buyer"] == "p2" and view["sales"][0]["credits"] == 17 and view["listings"] == []
    assert any(e["kind"] == "sale" and e["agent"] == "p1" and e["other"] == "p2" for e in view["events"])
    assert view["reputation"]["p1"]["trades"] == 1


def test_theft_events_are_anonymous_unless_the_thief_is_caught_and_guards_are_private(match):
    m, t = match
    target = engine._held(m.state, "p2")[0]["id"]
    m.tool(t["p3"], "steal", {"player": "p2", "booking_id": target})
    engine.end_round(m.state)
    events = m.view()["events"]
    theft = next(e for e in events if e["kind"] == "theft")
    assert theft["agent"] == "" and theft["text"] == "a theft!" and "p3" not in str(theft)
    log = m.my_log("p3")
    assert any(x["action"] == "theft" and x["outcome"] == "stolen" for x in log)
    # next day: the victim guards, the thief (p1 now) is caught and named
    engine.clear_bids(m.state)
    m.tool(t["p2"], "guard", {})
    m.tool(t["p1"], "steal", {"player": "p3", "booking_id": engine._held(m.state, "p3")[0]["id"]})
    m.tool(t["p3"], "guard", {})
    engine.end_round(m.state)
    events = m.view()["events"]
    assert any(e["kind"] == "theft_caught" and e["agent"] == "p1" and e["other"] == "p3" for e in events)
    assert not any(e["kind"] == "guard" for e in events)
    assert m.view()["reputation"]["p1"]["thefts_caught"] == 1


def test_promise_and_spy_events_and_the_players_own_log(match):
    m, t = match
    b2 = engine._held(m.state, "p2")[0]["id"]
    o = m.tool(t["p2"], "offer_trade", {"to_agent": "p1", "give": [b2], "get": [], "credits": 0,
                                        "note": "I pay you 9 credits", "promise": 9})
    assert m.tool(t["p1"], "accept_trade", {"offer_id": o["offer_id"]})["ok"]
    mine1 = next(x for x in m.my_log("p1") if x["action"] == "accept_trade")
    assert mine1["note_mismatch"] is True and mine1["terms"]["note"] == "I pay you 9 credits"
    assert mine1["terms"]["promise"] == 9
    spy = m.tool(t["p3"], "peek", {"player": "p4"})
    assert spy["ok"] and len(spy["learned"]) == 2
    engine.end_round(m.state)
    engine.clear_bids(m.state)
    engine.end_round(m.state)                                    # p2's promise falls due unpaid
    events = m.view()["events"]
    assert any(e["kind"] == "promise_broken" and e["agent"] == "p2" and e["other"] == "p1" for e in events)
    spy_e = next(e for e in events if e["kind"] == "spy")
    assert spy_e["agent"] == "" and spy_e["other"] == "p4" and "p3" not in str(spy_e)
    assert not any(e["kind"] in ("peek", "buy", "sell", "pay") for e in events)
    assert any(x["action"] == "peek" and x.get("learned") for x in m.my_log("p3"))


def test_the_victim_sees_a_theft_in_its_own_log_without_the_thief(tmp_path):
    import argparse

    from kinneret_arena import host

    a = argparse.Namespace(phase_seconds=60, min_seconds=0, meeting_seconds=60, cheat_challenge=False, classic=False,
                           saboteur_from=99, house="", house_rules=None, house_rules_on=True, config=None, rounds=None,
                           seed=3, code="ABCDE", address="", out=str(tmp_path))
    m = host.Match(a)
    t = {n: m.join("ABCDE", n, "bot")["token"] for n in ("thief", "victim")}
    m.start()
    engine.place_bid(m.state, "victim", "R101", "10:00", "11:00", 5)
    engine.clear_bids(m.state)
    booking = engine._held(m.state, "victim")[0]["id"]
    assert m.tool(t["thief"], "steal", {"player": "victim", "booking_id": booking})["ok"]
    engine.end_round(m.state)
    log = m.tool(t["victim"], "my_log", {})["log"]
    stolen = [e for e in log if e["action"] == "stolen_from_me"]
    assert stolen and "thief" not in str(stolen)
    assert m.view()["features"]["theft"] and m.view()["features"]["market"]
