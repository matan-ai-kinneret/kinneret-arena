"""Run a bot that a student wrote: a Python file with `play(game, phase)`.

The bot gets a `Game`: the same tools an agent gets, and nothing else. It cannot see the needs, the
budget or the open bids of the other players. A bot that reaches around `Game` is disqualified (core rules).
"""

from __future__ import annotations

import copy
import importlib.util
import random
import sys
import traceback
from datetime import datetime, time, timedelta
from pathlib import Path

from . import engine


class Game:
    """The arena, as one player sees it. Every call returns a dict; {"ok": False, ...} is an invalid action."""

    def __init__(self, state, name: str):
        def call(tool):
            return lambda *args, **kwargs: copy.deepcopy(tool(state, name, *args, **kwargs))

        self.see_market = call(engine.see_market)          # ()
        self.my_status = call(engine.my_status)            # ()
        self.place_bid = call(engine.place_bid)            # (room_id, start, end, credits)
        self.offer_trade = call(engine.offer_trade)        # (to_agent, give, get, credits=0, note="", promise=0)
        self.accept_trade = call(engine.accept_trade)      # (offer_id)
        self.cancel_booking = call(engine.cancel_booking)  # (booking_id)
        self.send_message = call(engine.send_message)      # (to_agent, text)
        self.report = call(engine.report)                  # (player, reason="") once a match: calls a meeting
        self.vote = call(engine.vote)                      # (player or "skip") only in a meeting
        self.pay = call(engine.pay)                        # (to_agent, credits, debt_id="") live matches
        self.sell = call(engine.sell)                      # (booking_id, min_price) live matches
        self.buy = call(engine.buy)                        # (listing_id, credits) live matches
        self.steal = call(engine.steal)                    # (player, booking_id) live matches, once a match
        self.guard = call(engine.guard)                    # () live matches
        self.peek = call(engine.peek)                      # (player) live matches, 2 a match
        self.buy_powerup = call(engine.buy_powerup)        # (kind) live matches: insurance, hidden_bid, double_vote, shield
        self.propose_alliance = call(engine.propose_alliance)  # (player) live matches, trading phase
        self.accept_alliance = call(engine.accept_alliance)    # (player) live matches, trading phase
        self.alliance_choice = call(engine.alliance_choice)    # ("stay" | "betray") live matches, last round's trading
        self.answer_dilemma = call(engine.answer_dilemma)      # (choice) live matches: today's dilemma, see my_status
        rules = {k: v for k, v in state.config.items() if k != "rooms_json"}
        self.rules = lambda: dict(rules)                   # () the tunable rules of this match


def load_bot(path: str | Path):
    """The `play` function of a bot file."""
    path = Path(path)
    if path.is_dir():
        path = path / "bot.py"
    if not path.exists():
        raise SystemExit(f"error: no bot file at {path}")
    spec = importlib.util.spec_from_file_location(f"student_bot_{abs(hash(str(path.resolve())))}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module                       # so take_turn finds its vote() too
    spec.loader.exec_module(module)
    if not callable(getattr(module, "play", None)):
        raise SystemExit(f"error: {path} has no function play(game, phase)")
    return module.play


def take_turn(play, state, name: str, phase: str, game=None) -> str:
    """One turn. A crash loses the rest of the turn, not the match. Returns the error, or "".

    In an emergency meeting only a bot that has a function `vote(game)` plays: older bots know only "bids" and
    "trading", and must not lose points for it.
    """
    try:
        if phase == "meeting":
            voter = getattr(sys.modules.get(play.__module__), "vote", None)
            if callable(voter):
                voter(game or Game(state, name))
            return ""
        play(game or Game(state, name), phase)
    except Exception as err:  # noqa: BLE001  any error in student code must not stop the other players
        last = traceback.extract_tb(err.__traceback__)[-1]
        return f"{type(err).__name__}: {err} ({Path(last.filename).name}, line {last.lineno})"
    return ""


def make_busy(state, seed: int) -> None:
    """A busy week: the library already booked most rooms, and left a few free hours in each."""
    rng = random.Random(f"{seed}:busy")
    rooms = engine.load_rooms(state.config["rooms_json"])
    for day in range(state.config["rounds"]):
        close = 14 * 2 if day == 5 else 22 * 2              # half hours since midnight
        for room in rooms:
            length = rng.choice([2, 3, 4, 6, 6])
            free_from = rng.randrange(8 * 2, close - length + 1)
            for start, end in ((8 * 2, free_from), (free_from + length, close)):
                for block in range(start, end, 6):              # at most 3 hours each (R2)
                    state.bookings.append(_library_booking(state, day, room.id, block, min(block + 6, end)))


def _library_booking(state, day: int, room_id: str, start: int, end: int) -> dict:
    midnight = datetime.combine(engine.WEEK_START + timedelta(days=day), time())
    number = len(state.bookings)                                # one group for each booking (R4)
    booking = engine.Booking(f"lib{number}", room_id, f"library-group-{number}",
                             midnight + timedelta(minutes=30 * start),
                             midnight + timedelta(minutes=30 * end), 1)
    return {**booking.to_dict(), "price": 0}
