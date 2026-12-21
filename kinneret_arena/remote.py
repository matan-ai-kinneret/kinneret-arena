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
        except (urllib.error.URLError, TimeoutError, ValueError) as err:
            return {"ok": False, "error": "NO_CONNECTION", "detail": str(err)}

    def join(self, code: str, name: str, kind: str) -> dict:
        r = self._call("/join", {"code": code, "name": name, "kind": kind})
        self.token = r.get("token", "")
        return r

    def status(self) -> dict:
        return self._call("/status")

    def tool(self, name: str, **args) -> dict:
        return self._call(f"/tool/{name}", {"args": args})


class RemoteGame:
    """The same Game as in a local match (student.Game), over the network."""

    def __init__(self, remote: Remote):
        for name in ("see_market", "my_status", "place_bid", "offer_trade", "accept_trade", "cancel_booking",
                     "send_message", "report", "vote", "rules"):
            setattr(self, name, _tool(remote, name))


def _tool(remote, name):
    params = {"place_bid": ("room_id", "start", "end", "credits"),
              "offer_trade": ("to_agent", "give", "get", "credits", "note"),
              "accept_trade": ("offer_id",), "cancel_booking": ("booking_id",), "send_message": ("to_agent", "text"),
              "report": ("player", "reason"), "vote": ("player",)}
    return lambda *a, **kw: remote.tool(name, **dict(zip(params.get(name, ()), a)), **kw)
