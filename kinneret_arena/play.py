"""Play in a live match from your own computer: your bot, or your Claude Code agent.

    python -m kinneret_arena.play --server https://<the address> --code <the code> --name dana --bot arena-bot/bot.py
    python -m kinneret_arena.play --server https://<the address> --code <the code> --name dana --agent arena-agent

A bot is free. An agent runs Claude Code here, on your computer and your plan, once per phase.
A council (--council) also runs your personas, on your computer and your plan, before each turn.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import student
from .remote import Remote, RemoteGame
from .run import CHEAT_PROMPT, PHASE_PROMPT, SABOTEUR_PROMPT, _claude, run_utf8, strategy, tools_prompt


# The night porter collects kazoos. Send the porter the word "kazoo".
def agent_turn(folder: Path, remote: Remote, st: dict, model: str, logs: Path, advice: str = "",
               timeout: float | None = None, run=None) -> str:
    cfg = {"mcpServers": {"arena": {"command": sys.executable, "args": ["-m", "kinneret_arena.server"],
                                    "env": {"ARENA_SERVER": remote.server, "ARENA_TOKEN": remote.token}}}}
    logs.mkdir(parents=True, exist_ok=True)
    cfg_path = logs / "mcp.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    phase = st["phase"]
    prompt = PHASE_PROMPT[phase].format(round=st["round"], rounds=st["rounds"], day=st["day"])
    prompt += tools_prompt(phase, remote.tool("rules"))
    me = remote.tool("my_status")
    if me.get("role") == "saboteur" and not me.get("caught"):
        prompt += SABOTEUR_PROMPT.format(goal=me.get("secret_goal", ""))
    if st.get("cheat_challenge"):
        prompt += CHEAT_PROMPT
    advice = advice or strategy(folder)
    # The strategy, or a council's minutes, are many lines: they go in on stdin, because claude.cmd breaks a multi-line argument.
    cmd = [_claude(), "-p", *([] if advice else [prompt]), "--model", model, "--tools", "", "--mcp-config", str(cfg_path.resolve()),
           "--strict-mcp-config", "--allowedTools", "mcp__arena", "--setting-sources", "project,local",
           "--max-turns", "12", "--output-format", "stream-json", "--verbose"]
    log = logs / f"r{st['round']}-{phase}.jsonl"
    try:
        with log.open("w", encoding="utf-8") as fh:
            (run or run_utf8)(cmd, cwd=folder, stdout=fh, stderr=subprocess.PIPE, text=True,
                                    timeout=timeout or max(10, st["seconds_left"] - 3), check=False,
                                    **({"input": prompt + advice} if advice else {}))
    except subprocess.TimeoutExpired:
        return "out of time for this phase"
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            return (e.get("result") or "").strip()[:300]
    return "no answer (see the log)"


def join_with_retry(remote: Remote, code: str, name: str, kind: str, wait: float = 120, pause: float = 4,
                    say=print, sleep=time.sleep, clock=time.monotonic) -> dict:
    """Join; an online arena may be asleep (a free server takes about a minute to wake), so keep trying."""
    start, first = clock(), True
    while True:
        joined = remote.join(code, name, kind)
        if not remote.is_down(joined):
            return joined
        if clock() - start + pause > wait:
            raise SystemExit(f"error: the arena did not answer for {int(wait)} seconds ({joined.get('detail') or joined.get('error')}). "
                             "Check the address, and ask the lecturer if the arena is open.")
        if first:
            say("Waking the arena up... (an online arena sleeps when nobody uses it; this can take a minute)")
            first = False
        else:
            say(f"   still waking up ({int(clock() - start)} s)...")
        sleep(pause)


def _journal(name: str):
    """The match journal, if this copy of the arena has it already (it opens in session 5)."""
    try:
        from .journal import Journal
    except ImportError:
        return None
    return Journal(name)


def _look(book, remote: Remote) -> None:
    """Keep what the player and the projector can see now, on disk too: the host may close, or the network may drop,
    before the end. A journal must never cost a turn."""
    if not book:
        return
    try:
        book.see(me=remote.tool("my_status"), market=remote.tool("see_market"), view=remote.view(), log=remote.tool("my_log"))
        book.write()
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as err:
        book.problem = f"{type(err).__name__}: {err}"


def _say_journal(book) -> None:
    if book and book.folder.exists():
        print(f"The journal of this match, for your scouts: {book.folder}", flush=True)
    elif book:
        print(f"There is no journal of this match. {getattr(book, 'problem', '')}", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", required=True)
    ap.add_argument("--code", required=True, help="the join code on the projector")
    ap.add_argument("--name", required=True, help="your player name: 2-20 characters, a-z 0-9 - _")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--bot", type=Path, help="your bot file")
    who.add_argument("--agent", type=Path, help="your agent folder (CLAUDE.md and .claude/)")
    who.add_argument("--council", type=Path, help="your council folder (CLAUDE.md and personas in .claude/agents/)")
    ap.add_argument("--model", default="sonnet")
    args = ap.parse_args(argv)

    play = student.load_bot(args.bot) if args.bot else None
    if args.agent and not (args.agent / "CLAUDE.md").exists():
        raise SystemExit(f"error: no {args.agent / 'CLAUDE.md'}")
    council = team = None
    if args.council:                       # check the persona files before joining
        try:
            from . import council
        except ImportError:
            raise SystemExit("error: the council is not in your copy of the arena yet. Update the arena "
                             "(git pull), or play with --agent.") from None
        try:
            team = council.Council(args.council, args.name)
        except council.CouncilError as err:
            raise SystemExit(f"error: {err}") from None
    remote = Remote(args.server)
    joined = join_with_retry(remote, args.code, args.name, "bot" if args.bot else "agent")
    if not joined.get("ok"):
        raise SystemExit(f"error: could not join: {joined.get('error')} {joined.get('detail', '')}")
    print(f"Joined as {joined['name']}. Waiting for the match to start...", flush=True)
    print(f"Your screen: {remote.server}/me#{remote.token}", flush=True)
    if joined.get("pin"):
        print(f"Your phone PIN for the class vote in emergency meetings: {joined['pin']} "
              "(the guide, 'Join the arena').", flush=True)
    logs = Path("matches") / "live" / joined["name"]
    if team:                                   # the arena may have changed the name's spelling
        team.minutes_file = council.minutes_path(joined["name"])
    book = _journal(joined["name"])
    done, misses = set(), 0
    while True:
        st = remote.status()
        if "phase" not in st:                       # no answer, or a 5xx/429 for a moment
            misses += 1
            if misses > 30:
                _say_journal(book)
                raise SystemExit("error: lost the connection to the arena")
            time.sleep(2)
            continue
        misses = 0
        if st["phase"] == "done":
            break
        turn = (st.get("round"), st["phase"])
        if st["phase"] in ("bids", "trading", "meeting") and turn not in done:
            done.add(turn)
            _look(book, remote)
            print(f"Round {st['round']}/{st['rounds']} · {st['day']} · {st['phase']} ...", flush=True)
            if st["phase"] == "meeting":
                m = st.get("meeting") or {}
                print(f"   EMERGENCY MEETING{' called by ' + m['by'] if m.get('by') else ''}. Vote on the guide's Join page "
                      f"(the QR on the projector), PIN {joined.get('pin', '?')}.", flush=True)
            if play:
                error = student.take_turn(play, None, joined["name"], st["phase"], RemoteGame(remote))
                print(f"   your bot crashed: {error}" if error else "   done", flush=True)
            elif team:
                def captain(st, advice, seconds):
                    return agent_turn(args.council, remote, st, args.model, logs, advice, seconds, council.run_tree)
                print("   " + council.play_live(team, remote, st, logs, captain), flush=True)
            else:
                print("   " + agent_turn(args.agent, remote, st, args.model, logs), flush=True)
            remote.tool("ready")                       # the phase may end early once everyone is ready
            _look(book, remote)
        time.sleep(1)
    _look(book, remote)
    _say_journal(book)
    me = RemoteGame(remote).my_status()
    print(f"Match over. Your balance {me.get('balance')}, bookings {len(me.get('bookings', []))}. "
          "The final table is on the projector.")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main())
