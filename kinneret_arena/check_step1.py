"""Step 1: a bot that bids. Each check is a behaviour; none of them asks for one specific strategy."""

from statistics import mean

from . import check, student

WIN_SHARE = 0.5             # first place in a normal week, against the three bots
BUSY_POINTS = 70            # need points in a busy week, out of 100
OTHER_WEEKS = {             # the class may change the rules; the bot must stay legal
    "a small budget": {"budget": 20},
    "six needs": {"needs_per_agent": 6},
    "four days": {"rounds": 4},
    "exact length": {"length_rule": "exact"},
}


def run(folder, seeds):
    play = student.load_bot(folder)
    normal = [check.match(play, s) for s in seeds]
    busy = [check.match(play, s, busy=True) for s in seeds]
    other = {name: [check.match(play, s, config=c) for s in seeds[:20]] for name, c in OTHER_WEEKS.items()}

    everything = [("a normal week", normal), ("a busy week", busy), *other.items()]
    crash = next((f"{name}: {e[0]}" for name, ms in everything for _, e in ms if e), None)
    yield "It never crashes", crash is None, crash or "no errors"

    bad = next((f"{name}: {check.first_invalid(s)}" for name, ms in everything for s, _ in ms
                if check.mine(s)["invalid_actions"]), None)
    yield "Every action is legal, also when the rules change", bad is None, bad or "0 invalid actions"

    wins, need = sum(check.won(s) for s, _ in normal), round(WIN_SHARE * len(normal))
    lost = next((s.seed for s, _ in normal if not check.won(s)), None)
    yield (f"A normal week: first place in at least {need} of {len(normal)} matches", wins >= need,
           f"{wins} first places, mean score {mean(check.mine(s)['score'] for s, _ in normal):.1f}"
           + (f". Not first with seed {lost}: play it and read matches/latest/match-log.jsonl" if lost else ""))

    points = mean(check.mine(s)["need_points"] for s, _ in busy)
    worst = min(busy, key=lambda m: check.mine(m[0])["need_points"])[0].seed
    yield (f"A busy week: at least {BUSY_POINTS} need points on average", points >= BUSY_POINTS,
           f"{points:.1f} points. The worst seed is {worst}: play it with --busy")

    ok, detail = check.decisions(folder, 1)
    yield "DECISIONS.md: step 1 is answered in your own words", ok, detail
