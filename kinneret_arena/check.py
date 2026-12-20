"""Check a homework step. Free: no model calls.

    python -m kinneret_arena.check 1 ../roombook-py/arena-bot
    python -m kinneret_arena.check 1 ../roombook-py/arena-bot --fresh     other weeks than the usual ones

    python -m kinneret_arena.check challenges ../roombook-py/arena-bot    after step 2: five challenges
    python -m kinneret_arena.check hidden1 ../roombook-py/arena-bot       the hidden tasks, one session later

It tells you what went wrong and where to look. It does not tell you how to fix it.
"""

from __future__ import annotations

import argparse
import importlib
import random
import sys
from pathlib import Path

from . import engine, student
from .bots import BOTS

ME = "me"                       # the same name for everybody: needs depend on the seed and the name
RIVALS = ("naive", "greedy", "injector")
SEEDS = range(101, 141)


def match(play, seed: int, config: dict | None = None, busy: bool = False, rivals: dict | None = None):
    """One full match. Returns (final state, the errors of the bot)."""
    rivals = {n: BOTS[n] for n in RIVALS} if rivals is None else rivals
    state = engine.new_match([*rivals, ME], engine.DEFAULT_ROOMS, seed=seed, config=config)
    if busy:
        student.make_busy(state, seed)
    errors = []
    while state.phase != "done":
        for phase in ("bids", "trading"):
            for name, bot in rivals.items():
                bot(state, name, phase)
            error = student.take_turn(play, state, ME, phase)     # last: an equal bid loses to the rivals
            if error:
                errors.append(f"seed {seed}, {engine.DAY_NAMES[state.round]}, {phase}: {error}")
            if phase == "bids":
                engine.clear_bids(state)
            else:
                engine.end_round(state)
    return state, errors


def mine(state) -> dict:
    return next(r for r in engine.score(state) if r["agent"] == ME)


def won(state) -> bool:
    """First place alone."""
    me = mine(state)["score"]
    return all(r["score"] < me for r in engine.score(state) if r["agent"] != ME)


def first_invalid(state) -> str:
    e = next(e for e in state.log if e["agent"] == ME and not e["ok"])
    what = {k: v for k, v in e.items() if k not in ("round", "phase", "agent", "action", "ok", "code")}
    return f"seed {state.seed}, {engine.DAY_NAMES[e['round']]}, {e['action']}: {e['code']} {what}"


def decisions(folder: Path, step: int) -> tuple[bool, str]:
    """DECISIONS.md has an answer under each question of this step. Only a person can judge the answers."""
    path = folder / "DECISIONS.md"
    if not path.exists():
        return False, f"no {path}"
    part = path.read_text(encoding="utf-8").split(f"## Step {step}")
    if len(part) < 2:
        return False, f'no "## Step {step}" in DECISIONS.md'
    empty = []
    for block in part[1].split("\n## ")[0].split("\n### ")[1:]:
        question, _, answer = block.partition("\n")
        if len(answer.split()) < 5:
            empty.append(question.strip())
    return not empty, ("no answer yet: " + " | ".join(empty)) if empty else "filled in"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", help="1, 2, 3, challenges, or hidden1, hidden2, hidden3")
    ap.add_argument("folder", type=Path, help="your arena-bot folder")
    ap.add_argument("--fresh", action="store_true", help="play random weeks, not the usual ones")
    args = ap.parse_args(argv)
    hidden = args.step.startswith("hidden")
    named = hidden or args.step == "challenges"
    try:
        step = importlib.import_module(f"kinneret_arena.check_{args.step if named else 'step' + args.step}")
    except ModuleNotFoundError:
        when = " It opens in the session after the step." if hidden else ""
        raise SystemExit(f"error: {args.step} is not open yet. Did you run git pull?{when}") from None
    if not args.folder.is_dir():
        raise SystemExit(f"error: no folder {args.folder}")
    seeds = random.sample(range(1000, 100000), len(SEEDS)) if args.fresh else list(SEEDS)
    failed = 0
    for title, ok, detail in step.run(args.folder, seeds):
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {title}\n      {detail}", flush=True)
    done = "You found them all." if hidden else "All of them, silver too." if named else f"Step {args.step} is done. The hidden tasks are not in this check."
    print(f"\n{done if not failed else str(failed) + ' still to do.'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
