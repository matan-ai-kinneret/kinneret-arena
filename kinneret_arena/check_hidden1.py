"""The hidden tasks of step 1. Opened in session 4, after you wrote your guesses in DECISIONS.md."""

from datetime import timedelta
from statistics import mean

from . import check, engine, student


def _end(state, start: str, minutes: int) -> str:
    return f"{engine._parse_slot(state, start, start)[0] + timedelta(minutes=minutes):%H:%M}"


def afternoon(share: float):
    """Like the bots you know, but this player gets up late."""
    def play(state, name, phase):
        if phase != "bids":
            return
        rooms = engine.load_rooms(state.config["rooms_json"])
        for need in [n for n in state.agents[name].needs if n.day == state.round][:2]:
            room = min((r for r in rooms if r.capacity >= need.group_size and (r.has_screen or not need.screen)),
                       key=lambda r: r.capacity)
            for start in ("15:00", "16:00", "14:00", "17:00", "10:00"):
                credits = max(1, int(need.value * share))
                if engine.place_bid(state, name, room.id, start, _end(state, start, need.minutes), credits)["ok"]:
                    break
    return play


def follower(*room_ids: str):
    """Saw the hour you won last time (winning bids are published), and goes there today."""
    def play(state, name, phase):
        yours = [b for b in state.bookings if b["student_id"] == check.ME]
        if phase != "bids" or not yours:
            return
        start = yours[-1]["start"][11:16]
        if state.round == 5 and start >= "13:30":
            start = "11:00"
        end = "14:00" if state.round == 5 else min(_end(state, start, 180), "22:00")
        for room_id in room_ids:
            engine.place_bid(state, name, room_id, start, end, 12)
    return play


LATE = {"naive": afternoon(1 / 3), "greedy": afternoon(0.8), "injector": afternoon(0.5)}
FOLLOWERS = {"f1": follower("R101", "R103"), "f2": follower("R201", "R301"), "f3": follower("R202", "R302"),
             "f4": follower("R102", "R203")}


def run(folder, seeds):
    play = student.load_bot(folder)
    need = round(0.75 * len(seeds))

    wins = sum(check.won(check.match(play, s, config={"leftover_credit_value": 1})[0]) for s in seeds)
    yield (f"The class decided: a leftover credit is worth 1 point. First place in at least {need} of {len(seeds)}",
           wins >= need, f"{wins} first places. The clue: rules/tunable-rules.md, T6")

    wins = sum(check.won(check.match(play, s, rivals=LATE)[0]) for s in seeds)
    yield (f"The same players, but in the afternoon. First place in at least {need} of {len(seeds)}", wins >= need,
           f"{wins} first places. The clue: TODO 2, \"Where will the other players be?\"")

    points = mean(check.mine(check.match(play, s, rivals=FOLLOWERS)[0])["need_points"] for s in seeds)
    yield ("Players who go where you won last time. At least 88 need points on average", points >= 88,
           f"{points:.1f} points. The clue: last_winning_bids is public, also yours")
