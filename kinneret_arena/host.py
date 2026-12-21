"""Host a live match over the network. Players join from their own computers with kinneret_arena.play.

    python -m kinneret_arena.host                         lobby on port 8800, then Enter starts the match
    python -m kinneret_arena.host --phase-seconds 15      a fast match for bots

Open http://localhost:8800 on the projector: the join code, who joined, and the leaderboard.
Nothing that a player wrote runs here. Players send tool calls; the host checks every one against the rules.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import secrets
import socket
import string
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import engine
from .bots import BOTS

TOOLS = {
    "see_market": engine.see_market, "my_status": engine.my_status, "place_bid": engine.place_bid,
    "offer_trade": engine.offer_trade, "accept_trade": engine.accept_trade,
    "cancel_booking": engine.cancel_booking, "send_message": engine.send_message,
}
PROJECTOR = Path(__file__).resolve().parent / "static" / "projector.html"
NAME_CHARS = set(string.ascii_lowercase + string.digits + "-_")
MAX_BODY = 20_000


class Match:
    def __init__(self, args):
        self.args = args
        self.lock = threading.Lock()
        self.code = args.code or "".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(5))
        self.tokens: dict[str, str] = {}          # token -> player name
        self.kinds: dict[str, str] = {}           # player name -> "bot" or "agent", as the player said
        self.state: engine.State | None = None
        self.deadline = 0.0
        self.calls = 0
        self.out = Path(args.out)
        self.phase_started = 0.0
        self.rules = _load_house_rules(args.house_rules)

    # ------------------------------------------------------------ lobby
    def join(self, code: str, name: str, kind: str) -> dict:
        name = (name or "").strip().lower()
        if code.strip().upper() != self.code:
            return {"ok": False, "error": "WRONG_CODE"}
        if not (2 <= len(name) <= 20) or not set(name) <= NAME_CHARS or name in self.house():
            return {"ok": False, "error": "BAD_NAME", "detail": "2-20 characters: a-z, 0-9, - or _"}
        with self.lock:
            if self.state is not None:
                return {"ok": False, "error": "MATCH_STARTED"}
            if name in self.tokens.values():
                return {"ok": False, "error": "NAME_TAKEN"}
            token = secrets.token_urlsafe(16)
            self.tokens[token] = name
            self.kinds[name] = kind if kind in ("bot", "agent") else "bot"
        return {"ok": True, "token": token, "name": name}

    def house(self) -> list[str]:
        return [h for h in self.args.house.split(",") if h]

    def start(self) -> None:
        with self.lock:
            players = [*self.tokens.values(), *self.house()]
            config = json.loads(Path(self.args.config).read_text(encoding="utf-8")) if self.args.config else {}
            if self.args.rounds:
                config["rounds"] = self.args.rounds
            self.state = engine.new_match(players, engine.DEFAULT_ROOMS, seed=self.args.seed, config=config)
            self._house_moves()
            self.phase_started = time.time()
            self.deadline = self.phase_started + self.seconds()

    def seconds(self) -> int:
        return self.args.phase_seconds

    # ------------------------------------------------------------ the clock
    def tick(self) -> bool:
        """End the phase when its time is up. Returns False when the match is over."""
        with self.lock:
            if self.state.phase == "done":
                return False
            if time.time() < self.deadline:
                return True
            if self.state.phase == "bids":
                results = engine.clear_bids(self.state)
                self._rule("after_clearing", self.state, results)
            else:
                self._rule("before_end_round", self.state)
                engine.end_round(self.state)
            if self.state.phase != "done":
                self._house_moves()
                self.phase_started = time.time()
                self.deadline = self.phase_started + self.seconds()
            self._save()
            return self.state.phase != "done"

    def _rule(self, hook: str, *args):
        """Call a house rule, if one is loaded. A broken house rule must not stop the match."""
        fn = getattr(self.rules, hook, None)
        if fn is None:
            return None
        try:
            return fn(self, *args)
        except Exception as err:  # noqa: BLE001
            print(f"house rule {hook} failed: {type(err).__name__}: {err}", flush=True)
            return None

    def house_note(self, player: str, hint: str) -> None:
        """A house rule applied to a player. The projector shows a 🎩 and the hint, never the rule."""
        engine._log(self.state, player, "house_rule", {"hint": hint})

    def phase_fraction(self) -> float:
        """How far the current phase is, from 0 (it just started) to 1 (time is up)."""
        return min(1.0, max(0.0, (time.time() - self.phase_started) / max(1, self.seconds())))

    def _house_moves(self) -> None:
        for name in self.house():
            BOTS[name](self.state, name, self.state.phase)

    def _save(self) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        engine.save(self.state, self.out / "state.json")
        if self.state.phase == "done":
            (self.out / "score.json").write_text(json.dumps(engine.score(self.state), indent=1), encoding="utf-8")
            (self.out / "match-log.jsonl").write_text(
                "\n".join(json.dumps(e, ensure_ascii=False) for e in self.state.log) + "\n", encoding="utf-8")

    # ------------------------------------------------------------ what players see
    def status(self) -> dict:
        s = self.state
        if s is None:
            return {"phase": "lobby", "players": sorted(self.tokens.values())}
        return {"phase": s.phase, "round": s.round + 1, "rounds": s.config["rounds"],
                "day": engine.DAY_NAMES[min(s.round, 5)], "seconds_left": max(0, round(self.deadline - time.time())),
                "players": sorted(s.agents)}

    def tool(self, token: str, name: str, args: dict) -> dict:
        player = self.tokens.get(token)
        if player is None:
            return {"ok": False, "error": "BAD_TOKEN"}
        if name == "rules":
            with self.lock:
                return {k: v for k, v in self.state.config.items() if k != "rooms_json"} if self.state else {}
        if name not in TOOLS:
            return {"ok": False, "error": "UNKNOWN_TOOL", "detail": name}
        with self.lock:
            if self.state is None:
                return {"ok": False, "error": "NOT_STARTED"}
            if self.state.phase == "done" and name not in ("my_status", "see_market"):
                return {"ok": False, "error": "MATCH_OVER"}
            self.calls += 1
            try:
                early = self._rule("before_tool", self.state, player, name, args)
                if early is not None:
                    return early
                result = TOOLS[name](self.state, player, **args)
                return self._rule("after_tool", self.state, player, name, args, result) or result
            except TypeError as err:
                return {"ok": False, "error": "BAD_ARGUMENTS", "detail": str(err)}
            except Exception as err:  # noqa: BLE001  a bad call must not stop the match
                return {"ok": False, "error": "ARENA_ERROR", "detail": f"{type(err).__name__}: {err}"}

    def view(self) -> dict:
        """Everything the projector shows. Public only: no needs, no budgets of others, no open bids."""
        with self.lock:
            s = self.state
            out = {"code": self.code, "address": self.args.address, "seed": self.args.seed,
                   "house": self.house(), "kinds": dict(self.kinds)}
            if s is None:
                return {**out, "phase": "lobby", "players": sorted(self.tokens.values())}
            day = engine.today(s).isoformat() if s.phase != "done" else None
            rooms = [{"id": r.id, "capacity": r.capacity, "screen": r.has_screen}
                     for r in engine.load_rooms(s.config["rooms_json"])]
            bookings = [{"id": b["id"], "agent": b["student_id"], "room": b["room_id"], "start": b["start"],
                         "end": b["end"], "price": b.get("price", 0)} for b in s.bookings if not b["cancelled"]]
            return {**out, "phase": s.phase, "round": s.round + 1, "rounds": s.config["rounds"],
                    "day": engine.DAY_NAMES[min(s.round, 5)], "date": day,
                    "seconds_left": max(0, round(self.deadline - time.time(), 1)), "phase_seconds": self.seconds(),
                    "players": sorted(s.agents), "score": engine.score(s), "rooms": rooms, "bookings": bookings,
                    "bids": len(s.bids), "bidders": sorted({b["agent"] for b in s.bids}),
                    "events": self._events(s)}

    @staticmethod
    def _events(s) -> list[dict]:
        """The last moves, in words a room full of people can read."""
        out = []
        for n, e in enumerate(s.log):
            kind, who = e["action"], e["agent"]
            ev = {"n": n, "round": e["round"] + 1, "agent": who}
            if kind == "house_rule":
                ev.update(kind="house", text=str(e.get("hint", "")))
            elif kind == "clearing" and e.get("won"):
                ev.update(kind="won", text=f"{e['room_id']} {e['start'][11:16]}-{e['end'][11:16]} for {e['credits']}")
            elif kind == "accept_trade" and e["ok"]:
                ev.update(kind="trade", other=e.get("from", ""), text="accepted a trade")
            elif kind == "send_message" and e["ok"]:
                ev.update(kind="message", other=e.get("to", ""), text=str(e.get("text", ""))[:140])
            elif kind == "offer_trade" and e["ok"]:
                ev.update(kind="offer", other=e.get("to", ""), text=str(e.get("note", ""))[:140])
            elif not e["ok"] and who != "arena" and e.get("code") != "MESSAGE_LIMIT":
                ev.update(kind="invalid", text=f"{kind}: {e.get('code', '')}")
            else:
                continue
            out.append(ev)
        return out[-40:]


def handler(match: Match):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: str, kind: str = "application/json") -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, PROJECTOR.read_text(encoding="utf-8"), "text/html")
            elif self.path == "/view":
                self._send(200, json.dumps(match.view(), ensure_ascii=False))
            elif self.path == "/status":
                with match.lock:
                    self._send(200, json.dumps(match.status()))
            else:
                self._send(404, '{"ok": false, "error": "NOT_FOUND"}')

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BODY:
                return self._send(413, '{"ok": false, "error": "TOO_LARGE"}')
            try:
                body = json.loads(self.rfile.read(size) or b"{}")
                assert isinstance(body, dict)
            except (ValueError, AssertionError):
                return self._send(400, '{"ok": false, "error": "BAD_JSON"}')
            if self.path == "/join":
                result = match.join(str(body.get("code", "")), str(body.get("name", "")), str(body.get("kind", "")))
            elif self.path.startswith("/tool/"):
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
                args = body.get("args") or {}
                result = match.tool(token, self.path[6:], args) if isinstance(args, dict) else {"ok": False}
            else:
                return self._send(404, '{"ok": false, "error": "NOT_FOUND"}')
            self._send(200, json.dumps(result, ensure_ascii=False))

    return Handler


def _load_house_rules(path: str | None):
    """House rules: a Python file that only the host has. The public code knows the hooks, not the rules."""
    if not path:
        return None
    import importlib.util

    spec = importlib.util.spec_from_file_location("house_rules", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print(f"House rules loaded: {len([n for n in dir(module) if not n.startswith('_')])} names", flush=True)
    return module


class DualStackServer(ThreadingHTTPServer):
    """IPv6 and IPv4 on one port: on Windows "localhost" is tried as ::1 first."""

    address_family = socket.AF_INET6
    daemon_threads = True

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--code", help="the join code (default: random)")
    ap.add_argument("--phase-seconds", type=int, default=90, help="bots: 15 is enough; Claude agents: 90")
    ap.add_argument("--rounds", type=int, help="override T9")
    ap.add_argument("--seed", type=int, default=random.randrange(1000, 99999))
    ap.add_argument("--config", help="arena.config.json with the class's rules")
    ap.add_argument("--house", default="naive,greedy,injector", help="our bots that also play ('' for none)")
    ap.add_argument("--start-after", type=int, help="start by itself after N seconds (default: wait for Enter)")
    ap.add_argument("--house-rules", help="a Python file with the house rules (keep it off the student repos)")
    ap.add_argument("--address", default="", help="the public address, shown in the lobby (host.ps1 sets it)")
    ap.add_argument("--out", default="matches/live")
    args = ap.parse_args(argv)

    match = Match(args)
    server = DualStackServer(("::", args.port), handler(match))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Arena on http://localhost:{args.port}   join code: {match.code}", flush=True)
    if args.start_after is not None:
        time.sleep(args.start_after)
    else:
        input("Players join now. Press Enter to start the match... ")
    match.start()
    print(f"Started with {len(match.state.agents)} players: {', '.join(match.state.agents)}", flush=True)
    while match.tick():
        time.sleep(0.2)
    print(json.dumps(engine.score(match.state), indent=1))
    print(f"Saved in {match.out}. The page stays up: press Ctrl+C to close.", flush=True)
    try:
        while not args.start_after:
            time.sleep(1)
        time.sleep(5)
    except KeyboardInterrupt:
        pass
    server.shutdown()
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main())
