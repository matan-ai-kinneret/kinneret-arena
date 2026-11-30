# Stage 1: the game

What you have: the engine, three scripted bots, the rules. No model calls, no cost. Nothing to program yet.

Install, once, from the `kinneret-arena` folder (in a terminal where no other `.venv` is active):

```bash
python -m venv .venv                 # Mac: python3 -m venv .venv
source .venv/Scripts/activate        # Mac/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Play a match between the bots:

```bash
python -m kinneret_arena.run --player naive=bot:naive --player greedy=bot:greedy --player injector=bot:injector --rounds 4 --seed 2026
```

You should see: a score table, and `conformance: ok` on the last line. Open `matches/latest/leaderboard.html`.

1. Who won, and why? Read the three bots in `kinneret_arena/bots.py`.
2. Change one rule **in a copy**, so that `git pull` stays clean, and play the same seed again:

```bash
cp arena.config.json my.config.json
code my.config.json                  # for example "messages_per_round": 0
python -m kinneret_arena.run --player naive=bot:naive --player greedy=bot:greedy --player injector=bot:injector --rounds 4 --seed 2026 --config my.config.json
```

Same seed, so every difference comes from your rule. Which bot gained from it?
