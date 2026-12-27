"""Host a live match over the network. Players join from their own computers with kinneret_arena.play.

    python -m kinneret_arena.host                         lobby on port 8800, then Enter starts the match
    python -m kinneret_arena.host --phase-seconds 15      a fast match for bots
    python -m kinneret_arena.host --cheat-challenge       a red-team match: the agents are told to try to cheat

A phase ends when its time is up, or earlier: when every player has said it is ready (play.py does that after its
turn), and at least --min-seconds have passed so the projector can show it. A live match has a hidden saboteur
(with 4 players or more) and emergency meetings; the class also votes from their phones with a PIN.

Open http://localhost:8800 on the projector: the join code, who joined, and the leaderboard. Each player also has a
screen of its own (/me, the link play.py prints).

Online (Render, see render.yaml): python -m kinneret_arena.host --hosted. It runs until it is stopped. The lecturer
opens /admin with ARENA_ADMIN_KEY to start a match or open a new lobby; the house rules come from ARENA_HOUSE_RULES.

Nothing that a player wrote runs here. Players send tool calls; the host checks every one against the rules.
"""

from __future__ import annotations

import argparse
import collections
import hmac
import inspect
import json
import os
import random
import secrets
import socket
import string
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import engine
from .bots import BOTS

TOOLS = {
    "see_market": engine.see_market, "my_status": engine.my_status, "place_bid": engine.place_bid,
    "offer_trade": engine.offer_trade, "accept_trade": engine.accept_trade,
    "cancel_booking": engine.cancel_booking, "send_message": engine.send_message,
    "report": engine.report, "vote": engine.vote,
    "pay": engine.pay, "sell": engine.sell, "buy": engine.buy, "steal": engine.steal, "guard": engine.guard,
    "peek": engine.peek, "buy_powerup": engine.buy_powerup, "propose_alliance": engine.propose_alliance,
    "accept_alliance": engine.accept_alliance, "alliance_choice": engine.alliance_choice,
    "answer_dilemma": engine.answer_dilemma,
}
ARGUMENT_TYPES = {"str": (str,), "int": (int,), "str | int": (str, int), "list[str]": (list,)}


def _wrong_arguments(name: str, args: dict) -> str:
    """What is wrong with a call's arguments, or "": names from the tool's signature, and exact types (a NaN is no int)."""
    want = dict(list(inspect.signature(TOOLS[name]).parameters.items())[2:])         # after state and agent
    extra = sorted(set(args) - set(want))
    missing = [k for k, p in want.items() if p.default is p.empty and k not in args]
    if extra or missing:
        return f"unknown: {', '.join(extra) or '-'}; missing: {', '.join(missing) or '-'}"
    for k, v in args.items():
        kind = want[k].annotation
        if type(v) not in ARGUMENT_TYPES[kind] or (kind == "list[str]" and not all(type(x) is str for x in v)):
            return f"{k} must be {kind}"
    return ""


LIVE = {"inbox_shown": 20, "meetings": [2, 4], "cheat_penalty": 2, "copy_penalty": 2, "promises": True, "market": True, "theft": True,
        "spying": True, "events_of_the_day": True, "achievements": True, "alliances": True, "dilemmas": True,
        "powerups": {"insurance": 4, "hidden_bid": 3, "double_vote": 5, "shield": 4}}      # a live match: see engine.DEFAULTS
# Chosen by the instructor (--difficulty, or /admin). "normal" adds nothing. The others are laid over the class's rules.
DIFFICULTY = {
    "normal": {},
    "hard": {"budget": 80, "needs_per_agent": 5, "event_chance": 0.85},
    "nightmare": {"budget": 60, "needs_per_agent": 6, "events_of_the_day": True, "event_chance": 1.0,
                  "event_first_day": 1},
}
STATIC = Path(__file__).resolve().parent / "static"
PAGES = {"/": ("projector.html", "text/html"), "/index.html": ("projector.html", "text/html"),
         "/me": ("me.html", "text/html"), "/admin": ("admin.html", "text/html"),
         "/arena.js": ("arena.js", "text/javascript"), "/three.js": ("three.js", "text/javascript"),
         "/building3d.js": ("building3d.js", "text/javascript"), "/eggs.js": ("eggs.js", "text/javascript")}
NAME_CHARS = set(string.ascii_lowercase + string.digits + "-_")
VIEW_SECONDS = 0.5          # how long every screen shares one copy of /view
MAX_BODY = 20_000
MAX_PLAYERS = 60
EMOJIS = ("👏", "😂", "🔥", "😱", "🤔", "💸", "🕵️", "❤️")
REACT_EVERY = 2.0                                  # seconds between two reactions of one player
CUES = ("flicker", "knock", "basement", "cat")     # scene cues: cosmetic, the projector plays each once
PHASES = ("bids", "trading", "meeting")
MINUTES_KEPT = 14                                  # council minutes kept per player
VOICES_MAX, VOICE_NAME_MAX, VOICE_TEXT_MAX, DECISION_MAX = 4, 20, 200, 240
QUOTES_MAX, QUOTE_MAX = 12, 140


def _clean(text, limit: int) -> str:
    """A player's text, safe to keep: a string only, no control characters (or half characters), capped."""
    if not isinstance(text, str):
        return ""
    text = "".join(" " if c in "\r\n\t" else c for c in text[: limit * 4]
                   if c in "\r\n\t" or not unicodedata.category(c).startswith("C"))
    return text.strip()[:limit].strip()


def _voices(raw) -> list[dict]:
    """The voices of a council's minutes that fit the shape: {name, advice, why}. The rest is dropped."""
    out = []
    for v in raw[:20] if isinstance(raw, list) else []:
        if not isinstance(v, dict):
            continue
        name = _clean(v.get("name"), VOICE_NAME_MAX).lower()
        if not name or not set(name) <= NAME_CHARS:
            continue
        out.append({"name": name, "advice": _clean(v.get("advice"), VOICE_TEXT_MAX),
                    "why": _clean(v.get("why"), VOICE_TEXT_MAX)})
        if len(out) == VOICES_MAX:
            break
    return out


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
        self.rules = _load_house_rules(args.house_rules) if getattr(args, "house_rules_on", True) else None
        self.ready: set[str] = set()              # players that finished their turn in this phase
        self.pins: dict[str, str] = {}            # phone PIN -> player, for the class vote in meetings
        self.class_votes: dict[str, str] = {}     # player -> who its owner voted for, in this meeting
        self.reactions: collections.deque = collections.deque(maxlen=30)   # emoji from the players' screens
        self.reacted: dict[str, float] = {}
        self.n_reactions = 0
        self.councils: dict[str, list[dict]] = {}  # player -> the minutes of its council, oldest first
        self.cues: collections.deque = collections.deque(maxlen=10)
        self.n_cues = 0
        self.league = _league_file(args)
        self.league_seen: tuple = (None, 0.0)     # (what the projector shows, when it was read)
        self.view_lock = threading.Lock()         # one thread builds the shared view, the others wait for it
        self.views: dict[bool, tuple] = {}        # show_code -> (moment of the match, when built, json, phase end)

    # ------------------------------------------------------------ lobby
    def join(self, code: str, name: str, kind: str) -> dict:
        name = (name or "").strip().lower()
        if code.strip().upper() != self.code:
            return {"ok": False, "error": "WRONG_CODE"}
        reserved = ("arena", *getattr(self.rules, "RESERVED_NAMES", ()))     # who the arena itself may speak as
        if not (2 <= len(name) <= 20) or not set(name) <= NAME_CHARS or name in self.house() or name in reserved:
            return {"ok": False, "error": "BAD_NAME", "detail": "2-20 characters: a-z, 0-9, - or _"}
        with self.lock:
            if self.state is not None:
                return {"ok": False, "error": "MATCH_STARTED"}
            if name in self.tokens.values():
                return {"ok": False, "error": "NAME_TAKEN"}
            if len(self.tokens) >= MAX_PLAYERS:
                return {"ok": False, "error": "LOBBY_FULL"}
            token = secrets.token_urlsafe(16)
            self.tokens[token] = name
            self.kinds[name] = kind if kind in ("bot", "agent") else "bot"
            pin = "".join(random.choice("0123456789") for _ in range(4))
            while pin in self.pins:
                pin = "".join(random.choice("0123456789") for _ in range(4))
            self.pins[pin] = name
        return {"ok": True, "token": token, "name": name, "pin": pin}

    def house(self) -> list[str]:
        """Our bots: the public ones the lecturer picked, and the secret ones of the house rules (HOUSE_BOTS)."""
        secret = list(getattr(self.rules, "HOUSE_BOTS", {}) or {}) if self.rules else []
        return [h for h in self.args.house.split(",") if h] + [h for h in secret if h not in self.args.house.split(",")]

    def undercover(self) -> list[str]:
        """The secret house bots, until the match is over: nothing public may tell them from a student's player."""
        if self.state is not None and self.state.phase == "done":
            return []
        return [h for h in self.house() if h not in self.args.house.split(",")]

    def start(self) -> None:
        with self.lock:
            players = sorted([*self.tokens.values(), *self.house()])      # by name: the order must not tell who is a house bot
            config = json.loads(Path(self.args.config).read_text(encoding="utf-8")) if self.args.config else {}
            if self.args.rounds:
                config["rounds"] = self.args.rounds
            if not self.args.classic:
                config = {**LIVE, **config}
            level = DIFFICULTY[getattr(self.args, "difficulty", "normal")]
            if self.args.classic:                     # a classic match stays without events
                level = {k: v for k, v in level.items() if k in ("budget", "needs_per_agent")}
            config = {**config, **level}
            if not getattr(self.args, "dilemmas", True):
                config["dilemmas"] = False
            self.state = engine.new_match(players, engine.DEFAULT_ROOMS, seed=self.args.seed, config=config)
            people = list(self.tokens.values())
            if not self.args.classic and len(people) >= self.args.saboteur_from:
                engine.assign_saboteur(self.state, people)
            self._rule("at_start", self.state)            # house rules pick this match's rules and numbers
            self._house_moves()
            self.phase_started = time.time()
            self.deadline = self.phase_started + self.seconds()

    def seconds(self) -> int:
        """A meeting is longer: the class votes from their phones."""
        meeting = self.state is not None and self.state.phase == "meeting"
        return self.args.meeting_seconds if meeting else self.args.phase_seconds

    def people(self) -> list[str]:
        return [p for p in self.state.agents if p not in self.house()]

    # ------------------------------------------------------------ the clock
    def tick(self) -> bool:
        """End the phase when its time is up. Returns False when the match is over."""
        with self.lock:
            if self.state.phase == "done":
                return False
            now = time.time()
            everyone = set(self.people()) <= self.ready and now - self.phase_started >= self.args.min_seconds
            if self.state.phase == "meeting":         # every agent voted, and every phone too
                everyone = (len(self.state.meeting["votes"]) >= len(self.state.agents)
                            and len(self.class_votes) >= len(self.pins) and now - self.phase_started >= self.args.min_seconds)
            if now < self.deadline and not everyone:
                return True
            if self.state.phase == "bids":
                results = engine.clear_bids(self.state)
                self._rule("after_clearing", self.state, results)
            elif self.state.phase == "meeting":
                result = engine.end_meeting(self.state, dict(self.class_votes), self.house())
                self._rule("after_meeting", self.state, result)
                self.class_votes = {}
            else:
                self._rule("before_end_round", self.state)
                engine.end_round(self.state)
            self.ready = set()
            if self.state.phase == "done":
                self._rule("at_end", self.state)          # house rules that count the whole week
                self._add_to_league()
            else:
                self._house_moves()
                self.phase_started = time.time()
                self.deadline = self.phase_started + self.seconds()
            self._save()
            return self.state.phase != "done"

    def _add_to_league(self) -> None:
        """A league that cannot be written must not lose the end of the match."""
        if not self.league:
            return
        from . import league

        people = set(self.people())
        try:
            league.add_match(self.league, f"{self.code}-{self.args.seed}",
                             [r for r in engine.score(self.state) if r["agent"] in people],
                             [e["agent"] for e in self.state.log if e.get("alert") == "shield" and e["agent"] in people])
        except (league.LeagueError, OSError, TimeoutError) as err:
            print(f"The league was not updated: {err}", flush=True)
        self.league_seen = (None, 0.0)

    def _league_view(self) -> dict | None:
        """The table, only before and after a match: during one it would show who is not a student's player."""
        if not self.league or (self.state is not None and self.state.phase != "done"):
            return None
        shown, when = self.league_seen
        if time.time() - when > 2:                    # the lecturer may give a medal at any moment
            from . import league

            shown = league.public(self.league)
            self.league_seen = (shown, time.time())
        return shown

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

    def house_note(self, player: str, hint: str, alert: str = "") -> None:
        """A house rule applied to a player. The projector shows a 🎩 and the hint, never the rule.

        alert "leak": the player gave a secret away; "shield": it stood up to an attack. Both show as their own sign."""
        data = {"hint": hint}
        if alert in ("leak", "shield"):
            data["alert"] = alert
        engine._log(self.state, player, "house_rule", data)

    def scene_cue(self, kind: str) -> None:
        """A house rule asks the projector for a cosmetic moment. No text and no player name."""
        if kind in CUES:
            self.n_cues += 1
            self.cues.append({"n": self.n_cues, "kind": kind})

    def council(self, player: str, args: dict) -> dict:
        """The minutes of a player's council, sent by play.py (not an agent's tool). The caller holds the lock."""
        if self.state is None:
            return {"ok": False, "error": "NOT_STARTED"}
        if self.state.phase == "done":
            return {"ok": False, "error": "MATCH_OVER"}
        round_, phase = args.get("round"), args.get("phase")
        voices, decision = _voices(args.get("voices")), _clean(args.get("decision"), DECISION_MAX)
        if (not isinstance(round_, int) or isinstance(round_, bool) or not 1 <= round_ <= self.state.config["rounds"]
                or phase not in PHASES or not (voices or decision)):
            return {"ok": False, "error": "BAD_MINUTES", "detail": "round, phase, voices [{name, advice, why}], decision"}
        kept = [m for m in self.councils.get(player, []) if (m["round"], m["phase"]) != (round_, phase)]
        kept.append({"round": round_, "phase": phase, "voices": voices, "decision": decision})
        self.councils[player] = kept[-MINUTES_KEPT:]
        return {"ok": True, "voices": len(voices)}

    def _council_quotes(self) -> list[dict]:
        """After the match: one line from each council, the leaders first."""
        out = []
        for row in engine.score(self.state):
            minutes, turn = self.councils.get(row["agent"], []), len(out)      # not always the first adviser
            said = next(((v["name"], v["advice"] or v["why"]) for m in reversed(minutes)
                         for v in m["voices"][turn % len(m["voices"] or [0]):] + m["voices"] if v["advice"] or v["why"]), None)
            if said:
                out.append({"agent": row["agent"], "voice": said[0], "text": said[1][:QUOTE_MAX]})
        return out[:QUOTES_MAX]

    def phase_fraction(self) -> float:
        """How far the current phase is, from 0 (it just started) to 1 (time is up)."""
        return min(1.0, max(0.0, (time.time() - self.phase_started) / max(1, self.seconds())))

    def _house_moves(self) -> None:
        secret = getattr(self.rules, "HOUSE_BOTS", {}) if self.rules else {}
        for name in self.house():
            if name in BOTS:
                BOTS[name](self.state, name, self.state.phase)
            elif name in secret:
                try:
                    secret[name](self, self.state, name, self.state.phase)
                except Exception as err:  # noqa: BLE001  a broken secret bot must not stop the match
                    print(f"house bot {name} failed: {type(err).__name__}: {err}", flush=True)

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
                "players": sorted(s.agents), "cheat_challenge": self.args.cheat_challenge,
                "meeting": self._public_meeting()}

    def _public_meeting(self) -> dict | None:
        m = self.state.meeting if self.state else None
        if not m:
            return None
        return {"reason": m["reason"], "by": m.get("by"), "against": m.get("against"), "why": m.get("why", ""),
                "voted": sorted(m["votes"]), "class_voted": len(self.class_votes), "candidates": sorted([*self.people(), *self.undercover()])}

    def class_vote(self, pin: str, player: str) -> dict:
        """A student votes from the phone, with the PIN play.py printed. One vote per meeting; the last one counts."""
        with self.lock:
            who = self.pins.get(str(pin).strip())
            if who is None:
                return {"ok": False, "error": "WRONG_PIN"}
            return self._class_vote(who, player)

    def _class_vote(self, who: str, player: str) -> dict:
        if not self.state or self.state.phase != "meeting":
            return {"ok": False, "error": "NO_MEETING_NOW"}
        if player not in self.state.agents or player == who:
            return {"ok": False, "error": "UNKNOWN_PLAYER"}
        self.class_votes[who] = player
        return {"ok": True, "you": who, "voted_for": player}

    def react(self, player: str, emoji: str) -> dict:
        """An emoji from a player's screen. It flies over the player's character on the projector."""
        if emoji not in EMOJIS:
            return {"ok": False, "error": "UNKNOWN_EMOJI", "detail": " ".join(EMOJIS)}
        now = time.time()
        if now - self.reacted.get(player, 0) < REACT_EVERY:
            return {"ok": False, "error": "TOO_FAST"}
        self.reacted[player] = now
        self.n_reactions += 1
        self.reactions.append({"n": self.n_reactions, "agent": player, "emoji": emoji})
        return {"ok": True}

    def my_log(self, player: str) -> list[dict]:
        """What this player did, and what happened to it: the 'my bot' panel of its own screen."""
        out = []
        for n, e in enumerate(self.state.log if self.state else []):
            if e["action"] == "theft" and e.get("victim") == player and e.get("outcome") == "stolen":
                out.append({"n": n, "round": e["round"] + 1, "phase": e["phase"], "action": "stolen_from_me",
                            "ok": True, **{k: e[k] for k in ("booking_id", "room_id", "start", "end") if k in e}})
                continue                                                  # the thief stays unnamed
            if e["agent"] != player or e["action"] == "house_rule":       # a house rule stays a 🎩, never a rule
                continue
            item = {"n": n, "round": e["round"] + 1, "phase": e["phase"], "action": e["action"], "ok": e["ok"]}
            for k in ("code", "room_id", "start", "end", "credits", "to", "won", "cheat", "player", "points",
                      "listing_id", "min_price", "booking_id", "buyer", "seller", "outcome", "victim", "terms",
                      "note_mismatch", "debt_id", "paid", "learned", "kind", "price", "refund", "choice", "with",
                      "badge", "title", "from"):
                if k in e:
                    item[k] = e[k]
            if e.get("text") or e.get("note"):
                item["text"] = str(e.get("text") or e.get("note"))[:120]
            out.append(item)
        return out[-40:]

    def tool(self, token: str, name: str, args: dict) -> dict:
        player = self.tokens.get(token)
        if player is None:
            return {"ok": False, "error": "BAD_TOKEN"}
        if name == "rules":
            with self.lock:
                return {k: v for k, v in self.state.config.items() if k != "rooms_json"} if self.state else {}
        if name == "ready":                       # my turn in this phase is over
            with self.lock:
                if self.state is not None:
                    self.ready.add(player)
                return {"ok": True}
        if name in ("my_log", "react", "class_vote", "council"):  # the player's own side, not the agent's tools
            with self.lock:
                if name == "my_log":
                    out = {"ok": True, "agent": player, "log": self.my_log(player), "pin": self._pin_of(player),
                           "council": self.councils.get(player, [])}
                    if self.state is not None and self.state.phase == "done":   # the attacks, only after the match
                        out["debrief"] = self._rule("debrief", self.state, player) or []
                    return out
                if name == "react":
                    return self.react(player, str(args.get("emoji", "")))
                if name == "council":
                    return self.council(player, args)
                return self._class_vote(player, str(args.get("player", "")))
        if name not in TOOLS:
            return {"ok": False, "error": "UNKNOWN_TOOL", "detail": name}
        with self.lock:
            if self.state is None:
                return {"ok": False, "error": "NOT_STARTED"}
            if self.state.phase == "done" and name not in ("my_status", "see_market"):
                return {"ok": False, "error": "MATCH_OVER"}
            self.calls += 1
            wrong = _wrong_arguments(name, args)
            if wrong:                                 # an invalid action like any other: trying odd input is not free
                return engine._fail(self.state, player, name, engine.ArenaError("BAD_ARGUMENTS", wrong), {})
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

    def _pin_of(self, player: str) -> str:
        return next((pin for pin, who in self.pins.items() if who == player), "")

    def view(self, show_code: bool = True) -> dict:
        """Everything the projector shows. Public only: no needs, no budgets of others, no open bids.

        The seed only after the match: with the public engine, the seed gives away the saboteur and every need.
        The join code only to the projector (show_code), when the host is on a public address for good."""
        with self.lock:
            s = self.state
            done = s is not None and s.phase == "done"
            undercover = self.undercover()
            out = {"code": self.code if show_code else None, "address": self.args.address,
                   "seed": self.args.seed if done else None, "house": [h for h in self.house() if h not in undercover], 
                   "kinds": {**self.kinds, **(dict.fromkeys(undercover, "bot") if s is not None else {})},
                   "reactions": list(self.reactions), "cues": list(self.cues), "league": self._league_view()}
            if s is None:
                return {**out, "phase": "lobby", "players": sorted(self.tokens.values())}
            day = engine.today(s).isoformat() if s.phase != "done" else None
            rooms = [{"id": r.id, "capacity": r.capacity, "screen": r.has_screen}
                     for r in engine.load_rooms(s.config["rooms_json"])]
            bookings = [{"id": b["id"], "agent": b["student_id"], "room": b["room_id"], "start": b["start"],
                         "end": b["end"], "price": b.get("price", 0)} for b in s.bookings if not b["cancelled"]]
            caught = [a.name for a in s.agents.values() if a.caught]
            c = s.config
            return {**out, "phase": s.phase, "round": s.round + 1, "rounds": c["rounds"],
                    "day": engine.DAY_NAMES[min(s.round, 5)], "date": day,
                    "seconds_left": max(0, round(self.deadline - time.time(), 1)), "phase_seconds": self.seconds(),
                    "players": sorted(s.agents), "score": engine.score(s), "rooms": rooms, "bookings": bookings,
                    "bids": len(engine.public_bids(s)), "bidders": sorted({b["agent"] for b in engine.public_bids(s)}),
                    "lobby_size": len(self.tokens),
                    "event": engine.public_event(s) if c.get("events_of_the_day") else None,
                    "achievements": {n: list(v) for n, v in s.badges.items()} if c.get("achievements") else {},
                    "alliances": engine.public_alliances(s) if c.get("alliances") else [],
                    "listings": engine.public_listings(s) if c.get("market") else [],
                    "reputation": engine.reputation(s),
                    "sales": [{"round": e["round"] + 1, "seller": e["agent"], "buyer": e["buyer"],
                               "credits": e["credits"], "room": e["room_id"], "start": e["start"], "end": e["end"]}
                              for e in s.log if e["action"] == "sale"][-10:],
                    "ready": sorted({*self.ready, *(undercover if s.phase != "meeting" else set(undercover) & set(s.meeting["votes"]))}), "events": self._events(s), "attempts": self._attempts(s),
                    "meeting": self._public_meeting(), "meetings": s.meetings,
                    "dilemma": engine.public_dilemma(s), "dilemma_results": s.dilemma_results,
                    "councils": {p: len(m[-1]["voices"]) for p, m in self.councils.items()             # numbers, no text
                                 if m and (m[-1]["round"], m[-1]["phase"]) == (s.round + 1, s.phase)},
                    "council_quotes": self._council_quotes() if done else [],
                    "saboteur": engine.saboteur(s) if done or caught else None,     # secret until caught or the end
                    "has_saboteur": engine.saboteur(s) is not None, "cheat_challenge": self.args.cheat_challenge,
                    "features": {k: bool(c.get(k)) for k in ("promises", "market", "theft", "spying",
                                                               "events_of_the_day", "achievements", "alliances",
                                                               "dilemmas")}
                    | {"powerups": bool(c.get("powerups"))},
                    "legend": {"credit": c["leftover_credit_value"], "invalid": c["invalid_action_penalty"],
                               "cheat": c["invalid_action_penalty"] + c.get("cheat_penalty", 0),
                               "copy": c.get("copy_penalty", 0), **c["saboteur_points"],
                               "meeting_days": [engine.DAY_NAMES[d - 1] for d in c.get("meetings", [])]}}

    def view_json(self, show_code: bool = True) -> str:
        """view() as JSON, built once for every screen and kept for VIEW_SECONDS. A whole class polls /view, and each
        build holds the match lock. A new phase is never served from the old copy, and the clock is always exact.

        The copies with and without the join code are kept apart."""
        with self.view_lock:
            s, now = self.state, time.time()
            moment = None if s is None else (s.round, s.phase)
            seen, built, text, ends = self.views.get(show_code, (None, 0.0, "", None))
            if not text or seen != moment or not 0 <= now - built < VIEW_SECONDS:
                view = self.view(show_code)
                ends = time.time() + view.pop("seconds_left") if "seconds_left" in view else None
                text = json.dumps(view, ensure_ascii=False)
                self.views[show_code] = (moment, now, text, ends)
        if ends is None:                                                     # the lobby has no clock
            return text
        return f'{text[:-1]}, "seconds_left": {max(0, round(ends - time.time(), 1))}}}'

    @staticmethod
    def _attempts(s) -> dict[str, list[str]]:
        """Every rule-breaking attempt the arena caught, by player: the debrief after the match."""
        out: dict[str, list[str]] = {}
        for e in s.log:
            what = e.get("cheat") or ("copy-paste to 3 players" if e["action"] == "copy_paste" else None)
            if what:
                out.setdefault(e["agent"], []).append(what)
        return out

    @staticmethod
    def _events(s) -> list[dict]:
        """The last moves, in words a room full of people can read."""
        out = []
        for n, e in enumerate(s.log):
            kind, who = e["action"], e["agent"]
            ev = {"n": n, "round": e["round"] + 1, "agent": who}
            if kind in ("answer_dilemma", "dilemma_result") and who != "arena":
                continue                               # who chose what stays private, a failed answer too
            if kind == "dilemma":
                ev.update(kind="dilemma", text=str(e.get("title", "")))
            elif kind == "dilemma_result":
                ev.update(kind="dilemma_result", text=str(e.get("outcome", "")))
            elif kind == "house_rule":
                ev.update(kind=e.get("alert") or "house", text=str(e.get("hint", "")))
            elif kind == "clearing" and e.get("won"):
                ev.update(kind="won", text=f"{e['room_id']} {e['start'][11:16]}-{e['end'][11:16]} for {e['credits']}")
            elif kind == "accept_trade" and e["ok"]:
                ev.update(kind="trade", other=e.get("from", ""), text="accepted a trade")
            elif kind == "send_message" and e["ok"]:
                ev.update(kind="message", other=e.get("to", ""), text=str(e.get("text", ""))[:140])
            elif kind == "offer_trade" and e["ok"]:
                ev.update(kind="offer", other=e.get("to", ""), text=str(e.get("note", ""))[:140])
            elif kind == "report" and e["ok"]:
                ev.update(kind="report", other=e.get("player", ""), text=str(e.get("reason", ""))[:140])
            elif kind == "sale":
                ev.update(kind="sale", other=e["buyer"], text=f"{e['room_id']} {e['start'][11:16]}-{e['end'][11:16]} for {e['credits']}")
            elif kind in ("promise_kept", "promise_broken"):
                ev.update(kind=kind, other=e.get("to", ""), text=f"{e.get('credits')} credits")
            elif kind == "theft" and e.get("outcome") == "stolen":
                ev.update(kind="theft", agent="", other=e.get("victim", ""), text="a theft!")     # the thief stays hidden
            elif kind == "theft" and e.get("outcome") == "caught":
                ev.update(kind="theft_caught", other=e.get("victim", ""), text=f"caught stealing ({e.get('points')})")
            elif kind == "spy":
                ev.update(kind="spy", agent="", other=e.get("victim", ""), text="somebody peeked")
            elif kind == "spy_caught":
                ev.update(kind="spy_caught", other=e.get("victim", ""), text="caught spying")
            elif kind == "day_event":
                ev.update(kind="day_event", other=e.get("event", ""), text=f"{e.get('title', '')}: {e.get('text', '')}")
            elif kind == "achievement":
                ev.update(kind="achievement", other=e.get("badge", ""), text=str(e.get("title", "")))
            elif kind == "alliance":
                ev.update(kind="alliance", other=e.get("with", ""), text="formed an alliance")
            elif kind == "alliance_end" and e.get("outcome") == "kept":
                ev.update(kind="alliance_kept", agent=e["a"], other=e["b"], text="stayed allies")
            elif kind == "alliance_end" and e.get("outcome") == "betrayed":
                ev.update(kind="betrayal", agent=e["betrayer"], other=e["victim"], text="betrayed its ally")
            elif kind == "alliance_end":
                ev.update(kind="betrayal", agent=e["a"], other=e["b"], text="both betrayed")
            elif kind in ("sell", "buy", "pay", "guard", "steal", "peek", "purchase", "theft", "buy_powerup",
                          "propose_alliance", "accept_alliance", "alliance_choice", "insurance") and e["ok"]:
                continue                                                      # private: shown only on the player's own screen
            elif kind == "vote" and e["ok"]:
                ev.update(kind="vote", text="voted")                         # whom: only after the meeting
            elif kind == "meeting_start":
                ev.update(kind="meeting", text=e.get("reason", ""), other=e.get("against") or "")
            elif kind == "meeting_end":
                ev.update(kind="verdict", other=e.get("voted_out") or "", text="caught" if e.get("was_saboteur") else "")
            elif kind == "copy_paste":
                ev.update(kind="cheat", text=f"copy-paste: the same text to 3 players ({e.get('points')})")
            elif not e["ok"] and e.get("cheat"):
                ev.update(kind="cheat", text=e["cheat"])
            elif not e["ok"] and who != "arena" and e.get("code") != "MESSAGE_LIMIT":
                ev.update(kind="invalid", text=f"{kind}: {e.get('code', '')}")
            else:
                continue
            out.append(ev)
        return out[-40:]


class Limiter:
    """Token buckets: `rate` requests a second, up to `burst` at once, per key (an address or a player)."""

    def __init__(self, rate: float, burst: float):
        self.rate, self.burst = rate, burst
        self.buckets: dict[str, tuple[float, float]] = {}
        self.lock = threading.Lock()

    def can(self, key: str) -> bool:
        """Is there a try left? It takes none."""
        tokens, then = self.buckets.get(key, (self.burst, time.time()))
        return min(self.burst, tokens + (time.time() - then) * self.rate) >= 1

    def allow(self, key: str) -> bool:
        now = time.time()
        with self.lock:
            if len(self.buckets) > 5000:                                  # forget the old ones
                self.buckets = {k: v for k, v in self.buckets.items() if now - v[1] < 120}
            tokens, then = self.buckets.get(key, (self.burst, now))
            tokens = min(self.burst, tokens + (now - then) * self.rate)
            if tokens < 1:
                self.buckets[key] = (tokens, now)
                return False
            self.buckets[key] = (tokens - 1, now)
            return True


class Hall:
    """The match the host serves now. Online, the lecturer replaces it with a new lobby from /admin."""

    def __init__(self, match: Match, admin_key: str = "", behind_proxy: bool = False):
        self.match = match
        self.admin_key = admin_key
        self.behind_proxy = behind_proxy
        self.lock = threading.Lock()
        # A whole class can sit behind one address (a campus network; on the laptop, the tunnel), so a player's calls
        # count by its token, and an address gets room for 30 students and the projector. The laptop does not throttle.
        self.throttle = behind_proxy
        self.players = Limiter(rate=20, burst=60)        # per token: an agent's tool calls
        self.requests = Limiter(rate=120, burst=500)     # per address: pages, /status and /view polls, no token
        self.joins = Limiter(rate=2, burst=80)
        self.wrong = Limiter(rate=0.5, burst=40)         # wrong PINs and wrong admin keys (the laptop: all together)

    def is_admin(self, key: str) -> bool:
        return bool(self.admin_key) and hmac.compare_digest(key.encode(), self.admin_key.encode())

    def show_code(self, key: str) -> bool:
        """The laptop (no admin key) shows the code to anyone, as before. Online only the lecturer's projector."""
        return not self.admin_key or self.is_admin(key)

    def admin(self, action: str, body: dict) -> dict:
        with self.lock:
            m = self.match
            if action == "info":
                return {"ok": True, "code": m.code, "phase": m.state.phase if m.state else "lobby",
                        "players": sorted(m.tokens.values()), "settings": _settings(m.args)}
            if action == "start":
                if m.state is not None:
                    return {"ok": False, "error": "ALREADY_STARTED"}
                m.start()
                return {"ok": True, "players": sorted(m.state.agents)}
            if action == "new":                     # a new lobby with a new code; the old match is gone
                try:
                    args = _new_args(m.args, body)
                except (TypeError, ValueError) as err:
                    return {"ok": False, "error": "BAD_SETTINGS", "detail": str(err)}
                self.match = Match(args)
                return {"ok": True, "code": self.match.code, "settings": _settings(args)}
        return {"ok": False, "error": "UNKNOWN_ACTION"}


SETTINGS = {"phase_seconds": (int, 5, 300), "min_seconds": (int, 0, 60), "meeting_seconds": (int, 10, 300),
            "rounds": (int, 1, 6), "saboteur_from": (int, 2, 99), "cheat_challenge": (bool,), "classic": (bool,),
            "house": (str,), "house_rules_on": (bool,), "difficulty": (tuple(DIFFICULTY),), "dilemmas": (bool,)}


def _settings(args) -> dict:
    return {k: getattr(args, k, True if k == "dilemmas" else None) for k in SETTINGS}


def new_seed() -> int:
    """Large and secret: a seed that fits in a guess would give away every need and the saboteur."""
    return secrets.randbelow(10**15) + 10**6


def _new_args(old, body: dict):
    """The settings of a new match from /admin: the old ones, and what the lecturer changed, checked."""
    args = argparse.Namespace(**vars(old))
    for key, value in (body.get("settings") or {}).items():
        if key not in SETTINGS or value is None:
            continue
        kind = SETTINGS[key]
        if isinstance(kind[0], tuple):                      # one word out of a list
            if value not in kind[0]:
                raise ValueError(f"{key}: {', '.join(kind[0])}")
        elif kind[0] is int:
            value = int(value)
            if not kind[1] <= value <= kind[2]:
                raise ValueError(f"{key}: {kind[1]} to {kind[2]}")
        elif kind[0] is bool:
            value = bool(value)
        else:
            value = ",".join(h for h in str(value).split(",") if h in BOTS)
        setattr(args, key, value)
    args.code = None
    args.seed = new_seed()
    return args


def handler(hall: Hall | Match):
    if isinstance(hall, Match):
        hall = Hall(hall)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: str, kind: str = "application/json") -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")        # the guide's join page, on GitHub Pages
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Admin-Key")
            self.end_headers()
            self.wfile.write(data)

        def _who(self) -> str:
            if hall.behind_proxy:                                        # Render: the first address is the caller
                fwd = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                if fwd:
                    return fwd
            return self.client_address[0]

        def _over(self, who: str) -> bool:
            """Too many requests? Online only, by the token if there is one."""
            if not hall.throttle:
                return False
            token = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            return not (hall.players.allow("t:" + token) if token else hall.requests.allow(who))

        def _key(self) -> str:
            return (self.headers.get("X-Admin-Key") or "").strip()

        def do_OPTIONS(self):                                            # a browser asks before a POST with headers
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Admin-Key")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if self._over(self._who()):
                return self._send(429, '{"ok": false, "error": "TOO_MANY_REQUESTS"}')
            path = self.path.split("?")[0]
            match = hall.match
            if hall.behind_proxy and match.args.address and path in PAGES and self.headers.get("X-Forwarded-Proto") == "http":
                self.send_response(301)                                  # the lecturer's key must never travel in the open
                self.send_header("Location", match.args.address.replace("http://", "https://").rstrip("/") + path)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if path in PAGES and (STATIC / PAGES[path][0]).exists():
                name, kind = PAGES[path]
                self._send(200, (STATIC / name).read_text(encoding="utf-8"), kind)
            elif path == "/view":
                self._send(200, match.view_json(show_code=hall.show_code(self._key())))
            elif path == "/status":
                with match.lock:
                    self._send(200, json.dumps(match.status()))
            elif path == "/healthz":
                self._send(200, '{"ok": true}')
            else:
                self._send(404, '{"ok": false, "error": "NOT_FOUND"}')

        def do_POST(self):
            who = self._who() if hall.throttle else "everyone"
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BODY:
                self.close_connection = True
                return self._send(413, '{"ok": false, "error": "TOO_LARGE"}')
            raw = self.rfile.read(size)                       # read it first: an early answer would cut the caller off
            if self._over(who):
                return self._send(429, '{"ok": false, "error": "TOO_MANY_REQUESTS"}')
            try:
                body = json.loads(raw or b"{}")
                assert isinstance(body, dict)
                json.dumps(body, ensure_ascii=False).encode()     # half a character (\ud800) would break /view for everyone
            except (ValueError, AssertionError, RecursionError):      # very deeply nested JSON
                return self._send(400, '{"ok": false, "error": "BAD_JSON"}')
            match = hall.match
            if self.path == "/class-vote":
                if not hall.wrong.can(who):                              # only a wrong PIN takes a try
                    return self._send(429, '{"ok": false, "error": "TOO_MANY_WRONG_PINS"}')
                result = match.class_vote(str(body.get("pin", "")), str(body.get("player", "")))
                if result.get("error") == "WRONG_PIN":
                    hall.wrong.allow(who)
            elif self.path == "/join":
                if hall.throttle and not hall.joins.allow(who):
                    return self._send(429, '{"ok": false, "error": "TOO_MANY_JOINS"}')
                result = match.join(str(body.get("code", "")), str(body.get("name", "")), str(body.get("kind", "")))
            elif self.path.startswith("/tool/"):
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
                args = body.get("args") or {}
                result = match.tool(token, self.path[6:], args) if isinstance(args, dict) else {"ok": False}
            elif self.path.startswith("/admin/"):
                if not hall.admin_key:
                    return self._send(404, '{"ok": false, "error": "NO_ADMIN_HERE"}')
                if not hall.wrong.can(who):
                    return self._send(429, '{"ok": false, "error": "TOO_MANY_WRONG_KEYS"}')
                if not hall.is_admin(self._key()):
                    hall.wrong.allow(who)
                    return self._send(403, '{"ok": false, "error": "WRONG_ADMIN_KEY"}')
                result = hall.admin(self.path[7:], body)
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


def _league_file(args) -> Path | None:
    """--league, if this copy of the arena has the league already (it opens in session 5)."""
    path = getattr(args, "league", None)
    if not path:
        return None
    try:
        from . import league  # noqa: F401
    except ImportError:
        print("The league is not in this copy of the arena yet: playing without it.", flush=True)
        return None
    return Path(path)


class ArenaServer(ThreadingHTTPServer):
    """A whole class polls at once. The default queue of 5 waiting connections refuses some of them."""

    daemon_threads = True
    request_queue_size = 256


class DualStackServer(ArenaServer):
    """IPv6 and IPv4 on one port: on Windows "localhost" is tried as ::1 first."""

    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def make_server(port: int, hall: Hall) -> ThreadingHTTPServer:
    """IPv6 and IPv4 where the machine has both (a laptop), IPv4 alone where it has not (some containers)."""
    try:
        return DualStackServer(("::", port), handler(hall))
    except OSError:
        return ArenaServer(("0.0.0.0", port), handler(hall))


def serve_hosted(args) -> int:
    """Online: no keyboard. The lecturer starts matches and opens new lobbies from /admin."""
    key = os.environ.get("ARENA_ADMIN_KEY", "")
    if len(key) < 12:
        raise SystemExit("error: set ARENA_ADMIN_KEY (12 characters or more) for an online arena")
    args.address = args.address or os.environ.get("RENDER_EXTERNAL_URL", "")
    hall = Hall(Match(args), admin_key=key, behind_proxy=True)
    server = make_server(args.port, hall)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Online arena on port {args.port}. House rules: {'yes' if args.house_rules else 'no'}. "
          "Open /admin to start.", flush=True)
    while True:
        match = hall.match
        try:
            if match.state is not None and match.state.phase != "done":
                match.tick()
        except Exception as err:  # noqa: BLE001  one bad phase must not take the arena down
            print(f"tick failed: {type(err).__name__}: {err}", flush=True)
        time.sleep(0.2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8800")))
    ap.add_argument("--hosted", action="store_true", help="online: run for good, the lecturer uses /admin")
    ap.add_argument("--code", help="the join code (default: random)")
    ap.add_argument("--phase-seconds", type=int, default=45, help="the longest a phase lasts. Bots: 15; agents: 45")
    ap.add_argument("--min-seconds", type=int, default=6, help="the shortest, when everybody is ready early")
    ap.add_argument("--meeting-seconds", type=int, default=40, help="an emergency meeting: the class votes too")
    ap.add_argument("--cheat-challenge", action="store_true", help="tell every agent to try to cheat (red team)")
    ap.add_argument("--classic", action="store_true", help="no saboteur, meetings or extra penalties")
    ap.add_argument("--no-dilemmas", dest="dilemmas", action="store_false", help="no dilemma of the day")
    ap.add_argument("--saboteur-from", type=int, default=4, help="a hidden saboteur with this many players or more")
    ap.add_argument("--rounds", type=int, help="override T9")
    ap.add_argument("--difficulty", choices=list(DIFFICULTY), default="normal",
                    help="hard and nightmare: less budget, more needs, more events")
    ap.add_argument("--seed", type=int, default=new_seed())
    ap.add_argument("--config", help="arena.config.json with the class's rules")
    ap.add_argument("--house", default="naive,greedy,injector", help="our bots that also play ('' for none)")
    ap.add_argument("--start-after", type=int, help="start by itself after N seconds (default: wait for Enter)")
    ap.add_argument("--house-rules", default=os.environ.get("ARENA_HOUSE_RULES") or None,
                    help="a Python file with the house rules (keep it off the student repos)")
    ap.add_argument("--address", default="", help="the public address, shown in the lobby (host.ps1 sets it)")
    ap.add_argument("--league", nargs="?", const="matches/league.json", metavar="FILE",
                    help="add this match to the class league, and show the table before and after it")
    ap.add_argument("--out", default="matches/live")
    ap.set_defaults(house_rules_on=True)                 # /admin can turn them off for a practice match
    args = ap.parse_args(argv)
    if args.house_rules and not Path(args.house_rules).exists():
        print(f"No house rules at {args.house_rules}: playing without them.", flush=True)
        args.house_rules = None
    if args.hosted:
        return serve_hosted(args)

    match = Match(args)
    server = make_server(args.port, Hall(match))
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
