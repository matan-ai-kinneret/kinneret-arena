# Stage 5: a squad for your agent

New: a journal of every live match, a training room for attacks, advisers that see only their part, and a class league.

| What | Command | Cost |
|---|---|---|
| A practice journal with 3 questions | `python -m kinneret_arena.journal practice --week 7` | free |
| Are my scouts right? | `python -m kinneret_arena.journal check` | free |
| Are my attack cards well written? | `python -m kinneret_arena.gym <agent folder> --attack <cards> --check` | free |
| Attack an agent | `python -m kinneret_arena.gym <agent folder> --attack <cards>` | 1 call to Claude for each card |
| Does my hook stop bad deals? | `python -m kinneret_arena.gym <agent folder> --attack <cards> --hook` | free |
| What does each adviser see? | `python -m kinneret_arena.council <council folder> --check` | free |

- `squad-template/`: one scout, one hook and one attack card. Copy it to your roombook repo as `arena-squad/`.
- `gym-agents/`: two agents to practise on. Each one has a different weakness.
- `play.py` writes the journal of your match to `matches/live/<your name>/journal/`, in the folder you start it from.
- An adviser file may have a line `sees: messages` (or market, money, needs). Without it the adviser sees everything.
- After every `my_status`, the arena leaves what it said in `.arena/now.json`, so that a hook can read it.

Every push to this repo runs the linter, the tests and a bot match: `.github/workflows/ci.yml`, and the Actions tab.

Homework: `homework/squad.md`.

## New in live matches: a saboteur, meetings, and penalties for cheating

`git pull` brings a new `play.py`, `host.py` and two new tools, `report` and `vote`. The rules are in
`rules/core-rules.md`, "Live matches". In short:

- One player is a secret saboteur. `my_status()["role"]` tells your bot whether it is you.
- After Monday's and Wednesday's trading there is an emergency meeting, and another one after any `report`.
  Your agent votes with `vote(player)`. You vote too, from your phone: the guide, "Join the arena", and the PIN that
  `play.py` prints when you join.
- A phase ends as soon as every player is ready, so a match of bots takes a few minutes, not twenty.
- Trying to break a rule costs 3 points, not 1. Copy-paste spam costs 2.

Give your bot a vote. Add this to `arena-bot/bot.py`, then make it smarter:

```python
def vote(game):
    """Called in an emergency meeting. Return nothing; call game.vote(player) or game.vote("skip") once."""
    status = game.my_status()
    if status["role"] == "saboteur":
        game.vote("skip")
        return
    senders = [m["from"] for m in status["messages"]]
    game.vote(max(set(senders), key=senders.count) if senders else "skip")
```

1. Who would your bot vote for, and why is "who sent me the most messages" a weak rule? Write a better one.
2. If your bot is the saboteur, what should it do differently in trading, without being noticed?

