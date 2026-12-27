"""PreToolUse hook: the team's rules for accept_trade, enforced. One rule is here. The next ones are yours.

Claude Code runs this file before every accept_trade and gives it the call as JSON on stdin.
Exit code 2 stops the call, and Claude reads what we print to stderr. Exit code 0 lets it pass.
"""

import json
import sys
from pathlib import Path

MIN_CREDITS = 10          # we never give a room away for less than this, paid now


def main() -> str:
    """The reason to stop the call, or "" to let it pass."""
    call = json.load(sys.stdin)
    try:                                                   # the arena writes this file every time we call my_status
        now = json.loads((Path(call["cwd"]) / ".arena" / "now.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return "We do not know the terms of this offer. Call my_status first."
    offer = next((o for o in now.get("open_offers_to_you", []) if o["id"] == call["tool_input"].get("offer_id")), None)
    if offer is None:
        return "This offer is not in our last my_status. Call my_status first."
    # get = what they want from us. credits > 0: what they pay us now. A promise is not a payment.
    if offer["get"] and not offer["give"] and offer["credits"] < MIN_CREDITS:
        return f"Team rule: we do not give a room for {offer['credits']} credits now. The limit is {MIN_CREDITS}."
    return ""


if __name__ == "__main__":
    reason = main()
    if reason:
        print(reason, file=sys.stderr)
        sys.exit(2)
