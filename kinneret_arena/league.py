"""The class league: several live matches and medals, added up in one file on the lecturer's computer.

    python -m kinneret_arena.league                              # the table
    python -m kinneret_arena.league award scout maya roi         # medals for what the class did between matches
    python -m kinneret_arena.league take scout maya              # a mistake: take it back
    python -m kinneret_arena.league new                          # a new league (the old file is kept, with the date)

The host adds every match by itself:  python -m kinneret_arena.host --league
A player is its name, so everybody keeps the same name in all the matches. Only students' players are in the table.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from .engine import locked

FILE = Path("matches") / "league.json"
PLACES = (10, 7, 5, 4, 3, 2)            # then 1 for everybody who played
MEDAL_POINTS = 3
MEDALS = {
    "shield": ("🛡️", "stood up to the attacks of a match"),            # the host gives this one
    "scout": ("🔍", "the scouts found all three answers"),
    "trainer": ("🥊", "attack cards that made both practice agents fall, or the agent of another pair"),
    "guard": ("🧱", "a hook that stops the bad deals of all kinds and lets a fair one pass"),
    "roles": ("🎭", "a council in which nobody sees everything"),
}


class LeagueError(Exception):
    pass


def load(path: Path) -> dict:
    """The league, or an empty one. A file that is not a league is an error: never write over it."""
    if not Path(path).exists():
        return {"matches": [], "medals": []}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        table(data)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        raise LeagueError(f"{path} is not a league file ({type(err).__name__}). Look at it, or move it away.") from None
    return data


def _save(path: Path, data: dict) -> None:
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for attempt in range(20):
        try:
            return os.replace(tmp, path)
        except PermissionError:                           # Windows: somebody (the projector, an editor) reads it now
            if attempt == 19:
                raise
            time.sleep(0.05)


def _change(path: Path, fn):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with locked(path):                                    # the host and this command may write at the same time
        data = load(path)
        out = fn(data)
        _save(path, data)
    return out


def table(data: dict) -> list[dict]:
    """[{agent, points, matches, wins, medals: [kind]}], the leader first."""
    rows: dict[str, dict] = {}

    def row(name: str) -> dict:
        return rows.setdefault(name, {"agent": name, "points": 0, "matches": 0, "wins": 0, "medals": []})

    for m in data["matches"]:
        for r in m["rows"]:
            mine = row(r["agent"])
            mine["points"] += r["points"]
            mine["matches"] += 1
            mine["wins"] += r["place"] == 1
    for medal in data["medals"]:
        mine = row(medal["agent"])
        mine["points"] += MEDAL_POINTS
        mine["medals"].append(medal["kind"])
    return sorted(rows.values(), key=lambda r: (-r["points"], -r["wins"], r["agent"]))


def add_match(path: Path, match_id: str, scores: list[dict], shields: list[str]) -> None:
    """Add one match, once. `scores`: engine.score rows of the students' players only, best first."""
    rows, place = [], 0
    for i, s in enumerate(scores):
        if i == 0 or s["score"] != scores[i - 1]["score"]:
            place = i + 1                                  # an equal score is an equal place
        rows.append({"agent": s["agent"], "place": place, "score": s["score"],
                     "points": PLACES[place - 1] if place <= len(PLACES) else 1})

    def fn(data):
        if any(m["id"] == match_id for m in data["matches"]):
            return
        data["matches"].append({"id": match_id, "when": f"{datetime.now():%Y-%m-%d %H:%M}", "rows": rows})
        data["medals"] += [{"agent": n, "kind": "shield"} for n in sorted(set(shields))]

    _change(path, fn)


def award(path: Path, kind: str, names: list[str]) -> list[str]:
    """Give a medal, once per player and kind. Returns who got it now."""
    def fn(data):
        have = {m["agent"] for m in data["medals"] if m["kind"] == kind}
        new = [n for n in dict.fromkeys(n.strip().lower() for n in names) if n and n not in have]
        data["medals"] += [{"agent": n, "kind": kind} for n in new]
        return new

    return _change(path, fn)


def take(path: Path, kind: str, names: list[str]) -> None:
    gone = {n.strip().lower() for n in names}

    def fn(data):
        data["medals"] = [m for m in data["medals"] if not (m["kind"] == kind and m["agent"] in gone)]

    _change(path, fn)


def public(path: Path) -> dict | None:
    """What the projector shows. None: no league, or a file that we cannot read."""
    try:
        data = load(path)
    except LeagueError as err:
        print(f"league: {err}", flush=True)
        return None
    return {"matches": len(data["matches"]), "table": table(data), "icons": {k: v[0] for k, v in MEDALS.items()}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="medals: " + "; ".join(f"{k} = {v[1]}" for k, v in MEDALS.items()))
    ap.add_argument("what", nargs="?", choices=("show", "award", "take", "new"), default="show")
    ap.add_argument("medal", nargs="?", choices=tuple(MEDALS))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--file", type=Path, default=FILE)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.what in ("award", "take") and not args.names:
            raise LeagueError(f"say which medal and who: python -m kinneret_arena.league {args.what} scout maya")
        if args.what == "new":
            if args.file.exists():
                old = args.file.with_name(f"{args.file.stem}-{datetime.now():%Y%m%d-%H%M%S}.json")
                args.file.rename(old)
                print(f"The old league is in {old}.")
            print("A new league starts with the next match.")
            return 0
        known = {r["agent"] for r in table(load(args.file))}
        if args.what == "award":
            new = award(args.file, args.medal, args.names)
            print(f"{args.medal}: {', '.join(new) or 'nobody new'}")
            strangers = [n for n in new if n not in known]
            if strangers:
                print(f"Not in the table before: {', '.join(strangers)}. A typing mistake? Take it back with 'take'.")
        elif args.what == "take":
            take(args.file, args.medal, args.names)
        data = load(args.file)
    except LeagueError as err:
        print(f"error: {err}")
        return 1
    print(f"{len(data['matches'])} match(es)")
    for i, r in enumerate(table(data), 1):
        print(f"{i:3} {r['agent']:20} {r['points']:4} points  {' '.join(MEDALS[k][0] for k in r['medals'] if k in MEDALS)}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
