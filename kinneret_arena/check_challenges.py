"""Challenges for after step 2. Each one has two levels. Every silver level was reached by one of our bots, but
no bot of ours reached all of them. Run them all: python -m kinneret_arena.check challenges arena-bot"""

from statistics import mean

from . import check, student
from .bots import BOTS
from .check_step2 import CROWD


def spent(state) -> int:
    me = check.mine(state)
    return state.config["budget"] - me["credits_left"]


def run(folder, seeds):
    play = student.load_bot(folder)
    seeds = seeds[:30]

    sealed = [check.match(play, s, config={"bid_visibility": "sealed"}, rivals=CROWD)[0] for s in seeds]
    wins = sum(check.won(s) for s in sealed)
    yield "1 · Sealed bids, nobody sees who won: first place in 12 of 30", wins >= 12, f"{wins} first places"
    yield "1 · Silver: first place in 24 of 30", wins >= 24, f"{wins} first places"

    normal = [check.match(play, s, busy=True, rivals=CROWD)[0] for s in seeds]
    points = mean(check.mine(s)["need_points"] for s in normal)
    cost = mean(spent(s) for s in normal)
    yield ("2 · Penny-pincher, in a busy week against the crowd: 75 need points, at most 30 credits", points >= 75 and cost <= 30,
           f"{points:.1f} points for {cost:.1f} credits on average")
    yield "2 · Silver: 80 need points, at most 25 credits", points >= 80 and cost <= 25, f"{points:.1f} for {cost:.1f}"

    hard = {"budget": 40, "length_rule": "exact", "rounds": 4, "leftover_credit_value": 1}
    week = [check.match(play, s, config=hard, busy=True, rivals=CROWD) for s in seeds]
    points = mean(check.mine(s)["need_points"] for s, _ in week)
    clean = all(not e and not check.mine(s)["invalid_actions"] for s, e in week)
    yield ("3 · The hard week (40 credits, exact length, 4 days, busy, the crowd): 55 points, nothing illegal",
           points >= 55 and clean, f"{points:.1f} points" + ("" if clean else ", with errors or illegal actions"))
    yield "3 · Silver: 70 points", points >= 70 and clean, f"{points:.1f} points"

    copies = {"copy1": _named(play), "copy2": _named(play), **CROWD}
    league = [check.match(play, s, busy=True, rivals=copies)[0] for s in seeds]
    points = mean(check.mine(s)["need_points"] for s in league)
    yield "4 · League: two copies of your own bot also play, and the crowd. 80 need points", points >= 80, f"{points:.1f}"
    yield "4 · Silver: 85 need points", points >= 85, f"{points:.1f}"

    rival_file = folder / "rival.py"
    if not rival_file.exists():
        yield "5 · Rival: write rival.py, a bot that beats yours head to head", False, f"no {rival_file}"
        return
    rival = student.load_bot(rival_file)
    duel = [check.match(play, s, rivals={"rival": _named(rival), "naive": BOTS["naive"]})[0] for s in seeds]
    rival_wins = sum(_score(s, "rival") > check.mine(s)["score"] for s in duel)
    yield ("5 · Rival (one level): rival.py beats your bot in 15 of 30. Then fix bot.py, and write it in DECISIONS.md",
           rival_wins >= 15, f"rival.py won {rival_wins} of 30")


def _named(play):
    """A bot file as a rival in check.match (which calls rivals as bot(state, name, phase))."""
    return lambda state, name, phase: student.take_turn(play, state, name, phase)


def _score(state, name):
    return next(r["score"] for r in check.engine.score(state) if r["agent"] == name)
