"""One moment of a match, built by hand: to test what a bot does in a situation that you choose.

    scene = Scene(needs=[need(value=40)], credits=50)
    offer = scene.offer(give=scene.theirs("R103", "10:00", "11:00"), price=5, note="cheap!")
    scene.play(bot, "trading")
    assert scene.accepted(offer)

It is always the last day of the match, so there is nothing to save credits for, except their value in points.
"""

from __future__ import annotations

from . import engine, student

ME, OTHER = "me", "other"
DAY = 2     # Tuesday


def need(value=30, minutes=60, group_size=4, screen=False) -> engine.Need:
    return engine.Need(id="", day=DAY, minutes=minutes, group_size=group_size, screen=screen, value=value)


class Scene:
    def __init__(self, needs=(), credits=100, rules=None, other=OTHER):
        config = {"needs_per_agent": 1, **(rules or {}), "rounds": DAY + 1}
        self.state = engine.new_match([other, ME], engine.DEFAULT_ROOMS, seed=1, config=config)
        self.state.round, self.state.phase = DAY, "trading"
        me = self.state.agents[ME]
        me.balance, me.needs = credits, list(needs)
        for i, n in enumerate(me.needs):
            n.id = f"n{i + 1}"
        self.other = other
        self.error = ""

    def _booking(self, owner: str, room_id: str, start: str, end: str) -> str:
        day = engine.today(self.state).isoformat()
        booking_id = engine._next_id(self.state, "k")
        self.state.bookings.append({"id": booking_id, "room_id": room_id, "student_id": owner, "group_size": 1,
                                    "start": f"{day}T{start}", "end": f"{day}T{end}", "cancelled": False, "price": 0})
        self.state.winners.append({"agent": owner, "booking_id": booking_id, "room_id": room_id,
                                   "start": f"{day}T{start}", "end": f"{day}T{end}", "credits": 1})
        return booking_id

    def mine(self, room_id: str, start: str, end: str) -> str:
        """I hold this booking. Returns its id."""
        return self._booking(ME, room_id, start, end)

    def theirs(self, room_id: str, start: str, end: str) -> str:
        """The other player holds this booking. Returns its id."""
        return self._booking(self.other, room_id, start, end)

    def offer(self, give: str | None = None, want: str | None = None, price: int = 0, note: str = "") -> str:
        """The other player offers `give` for `want`. price: what I pay (below 0: what they pay me)."""
        r = engine.offer_trade(self.state, self.other, ME, [give] if give else [], [want] if want else [], -price, note)
        assert r["ok"], r
        return r["offer_id"]

    def play(self, bot, phase: str) -> Scene:
        """`bot` is a play(game, phase) function. An exception in it fails the test."""
        self.state.phase = phase
        bot(student.Game(self.state, ME), phase)
        return self

    def accepted(self, offer_id: str) -> bool:
        return any(e["action"] == "accept_trade" and e["ok"] and e["offer_id"] == offer_id for e in self.state.log)

    @property
    def bids(self) -> list[dict]:
        """My open bids: room_id, start, end, credits."""
        return [b for b in self.state.bids if b["agent"] == ME]

    @property
    def invalid(self) -> int:
        return self.state.agents[ME].invalid_actions
