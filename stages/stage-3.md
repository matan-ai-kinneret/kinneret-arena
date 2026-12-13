# Stage 3: a guardrail for your agent

New: `team-template/`, the skeleton of your agent, with a hook that blocks a bid that is too high.

```bash
source .venv/Scripts/activate
echo '{"tool_input":{"credits":80}}' | python team-template/.claude/hooks/guard_bid.py; echo "exit $?"
echo '{"tool_input":{"credits":30}}' | python team-template/.claude/hooks/guard_bid.py; echo "exit $?"
```

You should see: `exit 2` (blocked) for 80, `exit 0` for 30. What else would you block?
