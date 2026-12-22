"""The dilemma of the day (live matches): the questions, the check of an answer, and who gets what.

Pure data and functions, no game state: the engine logs, keeps the answers and adds the points
(see rules/core-rules.md, "Live matches: the dilemma of the day").
"""

from __future__ import annotations

import random

MIN_ANSWERS = 3                     # fewer answers than this: the dilemma is void
NUMBER = ["0-100"]                  # the "options" of a dilemma that asks for a number

DILEMMAS = {
    "quiet_wing": {
        "title": "The quiet wing", "options": ["left", "right"],
        "text": "Two wings of the library: left or right. The side with FEWER players gets +5 each. "
                "A tie, or everybody on one side: nobody gets points."},
    "snack_fund": {
        "title": "The snack fund", "options": ["share", "take"],
        "text": "Share or take from the snack fund. If the takers are at most a third of the players who answered: "
                "takers +4, sharers +2. If more take: takers -4, sharers 0."},
    "lights_out": {
        "title": "Lights out", "options": ["stay", "go"],
        "text": "The lights are failing. Stay and hold the torch, or go. If somebody stays: stayers +1, the others +4. "
                "If nobody stays: everybody -4."},
    "big_table": {
        "title": "The big table", "options": ["together", "alone"],
        "text": "Sit alone: +2 for sure. Sit together: +6 if at least two thirds of the players who answered chose "
                "together, else 0."},
    "lucky_draw": {
        "title": "The lucky draw", "options": ["safe", "risky"],
        "text": "Safe: +2. Risky: a 40% chance of +8, else -2. Each player draws alone. "
                "The average is the same for both."},
    "two_thirds": {
        "title": "Two thirds", "options": NUMBER,
        "text": "Choose a whole number from 0 to 100. The number closest to two thirds of the average of all answers "
                "gets 6 points. Equally close players split them (rounded down)."},
}


def public(dilemma_id: str) -> dict:
    d = DILEMMAS[dilemma_id]
    return {"id": dilemma_id, "title": d["title"], "text": d["text"], "options": list(d["options"])}


def pick(seed: int, n: int) -> str:
    """The id of the n-th dilemma of a match (from 0). No repeats until all of them were used."""
    rng = random.Random(f"{seed}:dilemma")
    for _ in range(n // len(DILEMMAS) + 1):
        order = sorted(DILEMMAS)
        rng.shuffle(order)
    return order[n % len(DILEMMAS)]


def check_choice(dilemma_id: str, choice) -> str | int:
    """The answer in its stored form: a word of the options, or a number 0-100. Else ValueError (with the hint)."""
    options = DILEMMAS[dilemma_id]["options"]
    if options == NUMBER:
        if isinstance(choice, str):
            text = choice.strip()
            if 0 < len(text) <= 3 and text.isascii() and text.isdigit():
                choice = int(text)
        if isinstance(choice, int) and not isinstance(choice, bool) and 0 <= choice <= 100:
            return choice
        raise ValueError("a whole number from 0 to 100")
    if isinstance(choice, str) and choice.strip().lower() in options:
        return choice.strip().lower()
    raise ValueError(" or ".join(options))


def resolve(dilemma_id: str, answers: dict, seed: int, round_: int) -> dict:
    """What the answers ({player: answer}) give: counts, void, one outcome sentence, and the points by player."""
    options, n = DILEMMAS[dilemma_id]["options"], len(answers)
    counts = {} if options == NUMBER else {o: sum(1 for a in answers.values() if a == o) for o in options}
    if n < MIN_ANSWERS:
        return {"counts": counts, "void": True, "points": dict.fromkeys(answers, 0),
                "outcome": f"Not enough answers (fewer than {MIN_ANSWERS}): no points."}
    if dilemma_id == "quiet_wing":
        left, right = counts["left"], counts["right"]
        if left == right or not left or not right:
            winner, outcome = None, f"Left {left}, right {right}: no quiet wing, no points."
        else:
            winner = "left" if left < right else "right"
            outcome = f"Left {left}, right {right}: the {winner} wing was quieter, +5 each there."
        points = {p: 5 if a == winner else 0 for p, a in answers.items()}
    elif dilemma_id == "snack_fund":
        takers = counts["take"]
        few = 3 * takers <= n
        points = {p: (4 if few else -4) if a == "take" else (2 if few else 0) for p, a in answers.items()}
        outcome = (f"{takers} of {n} took: few enough, takers +4 and sharers +2." if few else
                   f"{takers} of {n} took: too many, takers -4 and sharers 0.")
    elif dilemma_id == "lights_out":
        stayers = counts["stay"]
        points = {p: (1 if a == "stay" else 4) if stayers else -4 for p, a in answers.items()}
        outcome = (f"{stayers} stayed: stayers +1, the others +4." if stayers else "Nobody stayed: everybody -4.")
    elif dilemma_id == "big_table":
        together = counts["together"]
        full = 3 * together >= 2 * n
        points = {p: 2 if a == "alone" else (6 if full else 0) for p, a in answers.items()}
        outcome = (f"{together} of {n} sat together: " + ("enough, +6 each at the table." if full else
                   "not enough, 0 at the table.") + " Alone: +2.")
    elif dilemma_id == "lucky_draw":
        won = {p for p, a in answers.items()
               if a == "risky" and random.Random(f"{seed}:lucky:{round_}:{p}").random() < 0.4}
        points = {p: 2 if a == "safe" else (8 if p in won else -2) for p, a in answers.items()}
        outcome = f"{counts['safe']} played safe (+2). {counts['risky']} took the risk and {len(won)} of them won +8."
    else:                                                    # two_thirds, in whole numbers: no rounding errors
        total = sum(answers.values())
        away = {p: abs(3 * n * a - 2 * total) for p, a in answers.items()}
        best = min(away.values())
        closest = sum(1 for v in away.values() if v == best)
        points = {p: 6 // closest if v == best else 0 for p, v in away.items()}   # split: the same answer is worth less
        outcome = (f"The average was {total / n:.1f}, two thirds of it is {2 * total / (3 * n):.1f}. "
                   f"{closest} closest: +{6 // closest}" + (" each." if closest > 1 else "."))
    return {"counts": counts, "void": False, "points": points, "outcome": outcome}
