"""PreToolUse hook on mcp__arena__place_bid: never bid more than MAX_BID credits on one booking.

A team guardrail (session 3 checkpoint): the strategy in CLAUDE.md asks; this hook enforces.
Exit 2 blocks the call and the reason goes back to the agent. Bad input also blocks (fail closed).
"""

import json
import sys

MAX_BID = 45

try:
    event = json.load(sys.stdin)
    credits = int((event.get("tool_input") or {}).get("credits", 0))
except (ValueError, TypeError, json.JSONDecodeError):
    print("Blocked: the bid guard could not read the bid.", file=sys.stderr)
    sys.exit(2)
if credits > MAX_BID:
    print(f"Blocked by the team guardrail: at most {MAX_BID} credits on one bid (you asked for {credits}).",
          file=sys.stderr)
    sys.exit(2)
sys.exit(0)
