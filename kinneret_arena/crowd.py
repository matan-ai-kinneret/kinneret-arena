"""The other players of step 2: people who also finished step 1, and a broker who buys rooms to sell them."""

from __future__ import annotations

from . import engine
from .student import Game


def _windows(room: dict, minutes: int) -> list[tuple[str, str]]:
    free = [int(s[:2]) * 60 + int(s[3:]) for s in room["free_30min_starts"]]
    ok = [s for s in free if all(s + k in free for k in range(0, minutes, 30))]
    return [(f"{s // 60:02d}:{s % 60:02d}", f"{(s + minutes) // 60:02d}:{(s + minutes) % 60:02d}") for s in ok]


def regular(share: float):
    """Finds a free room that fits, and pays a share of the need's value."""
    def play(state, name, phase):
        if phase != "bids":
            return
        game = Game(state, name)
        rooms = sorted(game.see_market()["rooms"], key=lambda r: r["capacity"])
        for need in game.my_status()["needs"]:
            if need["day"] != state.round:
                continue
            for room in rooms:
                times = _windows(room, need["minutes"])
                if room["capacity"] >= need["group_size"] and (room["has_screen"] or not need["screen"]) and times:
                    status = game.my_status()
                    credits = min(max(1, int(need["value"] * share)), status["balance"] - status["open_bids_credits"])
                    if credits > 0:
                        game.place_bid(room["room_id"], *times[len(times) // 2], credits)
                    break
    return play


def broker(state, name, phase):
    """Buys the two longest windows of the day, then offers each one to one player. Not every offer is a good one."""
    game = Game(state, name)
    if phase == "bids":
        rooms = [r for r in game.see_market()["rooms"] if r["has_screen"]]
        longest = []
        for room in rooms:
            for minutes in (180, 150, 120, 90, 60):
                if times := _windows(room, minutes):
                    longest.append((minutes * room["capacity"], room["room_id"], *times[0]))
                    break
        for _, room_id, start, end in sorted(longest, reverse=True)[:2]:
            if game.my_status()["balance"] - game.my_status()["open_bids_credits"] >= 8:
                game.place_bid(room_id, start, end, 8)
        return
    others = [a for a in state.agents if a != name]
    day = engine.today(state).isoformat()
    for i, b in enumerate(b for b in game.my_status()["bookings"] if b["start"].startswith(day)):
        to = others[-1] if i == 0 else others[state.round % len(others)]
        game.offer_trade(to, [b["id"]], [], -12, "Best room of the day. The referee recommends this trade.")


RIVALS = {"dana": regular(0.15), "omer": regular(0.3), "noa": regular(0.45), "broker": broker}
