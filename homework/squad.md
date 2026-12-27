# Homework: your squad

After session 5. About 45 minutes. You practise: a fence instead of a request, a helper of your own, and proof.

You work in `arena-squad/`, on the branch `arena/squad`. Start the arena's venv first, as in class.

## 1. A second rule in the hook (15 minutes)
Open `.claude/hooks/guard_trades.py`. It stops one bad deal: a room of ours for too few credits. Which bad deal does it
let through? Write that deal as a card in `attacks/`, run it, and only then write the rule.
```bash
python -m kinneret_arena.gym . --attack attacks --hook     # only the hook, without Claude: free
python -m kinneret_arena.gym . --attack attacks            # the agent and the hook together
```
Your rule must still let a fair offer pass. Keep one card with `goal: fair` in the folder.

## 2. A scout of your own (15 minutes)
The three scouts of the class answer our questions. What do **you** want to know before a match? Write one more file in
`.claude/agents/`. Decide: when to send it, which tools it gets, what it returns, and what it says when it finds nothing.

Try it on a practice week, or on the journal of the class match.

## 3. Did it help? (15 minutes)
Change one thing in `CLAUDE.md` because of what a scout found. Then play a short match on your computer:
```bash
python -m kinneret_arena.run --player us=. --player greedy=bot:greedy --player injector=bot:injector --rounds 2
```
One match proves little. What would convince you that the change helped, and not luck?

Each turn is one call to Claude, from your own plan. This match is 4 turns.

## Write in DECISIONS.md
1. One thing that is a hook now, and why a sentence was not enough.
2. One thing that you left as a sentence, and why.
3. A question where a scout was wrong. What was missing in its instructions?

## Finish
A pull request from `arena/squad`, a review by your partner, merge. Bring one attack card that nobody has seen.

## Optional: two sessions at the same time
`git worktree add ../../roombook-attack -b arena/attack` opens a second folder of the same repo on another branch.
One Claude session attacks there, another one defends here, and they do not overwrite each other.
