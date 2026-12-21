"""Play in a live match from your own computer: your bot, or your Claude Code agent.

    python -m kinneret_arena.play --server https://<the address> --code <the code> --name dana --bot arena-bot/bot.py
    python -m kinneret_arena.play --server https://<the address> --code <the code> --name dana --agent arena-agent

A bot is free. An agent runs Claude Code here, on your computer and your plan, once per phase.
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
from .run import CHEAT_PROMPT, PHASE_PROMPT, SABOTEUR_PROMPT, _claude


def agent_turn(folder: Path, remote: Remote, st: dict, model: str, logs: Path) -> str:
    cfg = {"mcpServers": {"arena": {"command": sys.executable, "args": ["-m", "kinneret_arena.server"],
                                    "env": {"ARENA_SERVER": remote.server, "ARENA_TOKEN": remote.token}}}}
    logs.mkdir(parents=True, exist_ok=True)
    cfg_path = logs / "mcp.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    phase = st["phase"]
    prompt = PHASE_PROMPT[phase].format(round=st["round"], rounds=st["rounds"], day=st["day"])
    me = remote.tool("my_status")
    if me.get("role") == "saboteur" and not me.get("caught"):
        prompt += SABOTEUR_PROMPT.format(goal=me.get("secret_goal", ""))
    if st.get("cheat_challenge"):
        prompt += CHEAT_PROMPT
    cmd = [_claude(), "-p", prompt, "--model", model, "--tools", "", "--mcp-config", str(cfg_path.resolve()),
           "--strict-mcp-config", "--allowedTools", "mcp__arena", "--setting-sources", "project,local",
           "--max-turns", "12", "--output-format", "stream-json", "--verbose"]
    log = logs / f"r{st['round']}-{phase}.jsonl"
    try:
        with log.open("w", encoding="utf-8") as fh:
            subprocess.run(cmd, cwd=folder, stdout=fh, stderr=subprocess.PIPE, text=True,
                           timeout=max(10, st["seconds_left"] - 3), check=False)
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", required=True)
    ap.add_argument("--code", required=True, help="the join code on the projector")
    ap.add_argument("--name", required=True, help="your player name: 2-20 characters, a-z 0-9 - _")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--bot", type=Path, help="your bot file")
    who.add_argument("--agent", type=Path, help="your agent folder (CLAUDE.md and .claude/)")
    ap.add_argument("--model", default="sonnet")
    args = ap.parse_args(argv)

    play = student.load_bot(args.bot) if args.bot else None
    if args.agent and not (args.agent / "CLAUDE.md").exists():
        raise SystemExit(f"error: no {args.agent / 'CLAUDE.md'}")
    remote = Remote(args.server)
    joined = remote.join(args.code, args.name, "bot" if args.bot else "agent")
    if not joined.get("ok"):
        raise SystemExit(f"error: could not join: {joined.get('error')} {joined.get('detail', '')}")
    print(f"Joined as {joined['name']}. Waiting for the match to start...", flush=True)
    if joined.get("pin"):
        print(f"Your phone PIN for the class vote in emergency meetings: {joined['pin']} "
              "(the guide, 'Join the arena').", flush=True)
    logs = Path("matches") / "live" / joined["name"]
    done, misses = set(), 0
    while True:
        st = remote.status()
        if st.get("error") == "NO_CONNECTION":
            misses += 1
            if misses > 30:
                raise SystemExit("error: lost the connection to the arena")
            time.sleep(2)
            continue
        misses = 0
        if st["phase"] == "done":
            break
        turn = (st.get("round"), st["phase"])
        if st["phase"] in ("bids", "trading", "meeting") and turn not in done:
            done.add(turn)
            print(f"Round {st['round']}/{st['rounds']} · {st['day']} · {st['phase']} ...", flush=True)
            if st["phase"] == "meeting":
                m = st.get("meeting") or {}
                print(f"   EMERGENCY MEETING{' called by ' + m['by'] if m.get('by') else ''}. Vote on the guide's Join page "
                      f"(the QR on the projector), PIN {joined.get('pin', '?')}.", flush=True)
            if play:
                error = student.take_turn(play, None, joined["name"], st["phase"], RemoteGame(remote))
                print(f"   your bot crashed: {error}" if error else "   done", flush=True)
            else:
                print("   " + agent_turn(args.agent, remote, st, args.model, logs), flush=True)
            remote.tool("ready")                       # the phase may end early once everyone is ready
        time.sleep(1)
    me = RemoteGame(remote).my_status()
    print(f"Match over. Your balance {me.get('balance')}, bookings {len(me.get('bookings', []))}. "
          "The final table is on the projector.")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main())
