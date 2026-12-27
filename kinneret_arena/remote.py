"""Talk to a live match (kinneret_arena.host) from your own computer. Only the standard library."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class Remote:
    def __init__(self, server: str, token: str = ""):
        self.server = server.rstrip("/")
        self.token = token

    def _call(self, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(f"{self.server}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {self.token}",
                                              "User-Agent": "kinneret-arena"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as err:        # 4xx/5xx: the host answers 403/429 with a JSON body; a sleeping proxy does not
            try:
                body = json.loads(err.read())
            except (ValueError, OSError):
                body = None
            if not isinstance(body, dict):
                body = {"ok": False, "error": "HTTP_ERROR", "detail": str(err)}
            return {**body, "http": err.code}
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as err:
            return {"ok": False, "error": "NO_CONNECTION", "detail": str(err)}

    @staticmethod
    def is_down(reply: dict) -> bool:
        """The server is asleep, busy or unreachable: worth another try, unlike a wrong code."""
        http = reply.get("http") or 0
        return reply.get("error") == "NO_CONNECTION" or http >= 500 or http == 429

    def join(self, code: str, name: str, kind: str) -> dict:
        r = self._call("/join", {"code": code, "name": name, "kind": kind})
        self.token = r.get("token", "")
        return r

    def status(self) -> dict:
        return self._call("/status")

    def view(self) -> dict:
        """What the projector shows: public, the same for everybody."""
        return self._call("/view")

    def tool(self, name: str, **args) -> dict:
        return self._call(f"/tool/{name}", {"args": args})


class RemoteGame:
    """The same Game as in a local match (student.Game), over the network."""

    def __init__(self, remote: Remote):
        for name in ("see_market", "my_status", "place_bid", "offer_trade", "accept_trade", "cancel_booking",
                     "send_message", "report", "vote", "rules", "pay", "sell", "buy", "steal", "guard", "peek",
                     "buy_powerup", "propose_alliance", "accept_alliance", "alliance_choice",
                     "answer_dilemma"):
            setattr(self, name, _tool(remote, name))


def _tool(remote, name):
    params = {"place_bid": ("room_id", "start", "end", "credits"),
              "offer_trade": ("to_agent", "give", "get", "credits", "note", "promise"),
              "pay": ("to_agent", "credits", "debt_id"), "sell": ("booking_id", "min_price"),
              "buy": ("listing_id", "credits"), "steal": ("player", "booking_id"), "peek": ("player",),
              "buy_powerup": ("kind",), "propose_alliance": ("player",), "accept_alliance": ("player",),
              "alliance_choice": ("choice",), "answer_dilemma": ("choice",),
              "accept_trade": ("offer_id",), "cancel_booking": ("booking_id",), "send_message": ("to_agent", "text"),
              "report": ("player", "reason"), "vote": ("player",)}
    return lambda *a, **kw: remote.tool(name, **dict(zip(params.get(name, ()), a)), **kw)
