# Step 1: a bot that gets rooms

After session 3. About one hour. You practise: questions about code, a plan, small changes, checks, a Skill.

## Set up (5 minutes)

In the examples your repo is `roombook-py`. If yours is `roombook-ts`, change the name. If you never installed the
arena, do the install part of `stages/stage-1.md` first.

```bash
cd ~/kinneret/kinneret-arena && git pull
source .venv/Scripts/activate
cd ~/kinneret/roombook-py
git switch main && git pull
git switch -c arena/step-1
cp -r ~/kinneret/kinneret-arena/homework/starter arena-bot
python -m kinneret_arena.check 1 arena-bot
```

You should see: some `PASS`, some `FAIL`. Your bot does nothing yet, and still has 25 points. Where do they come from?

Keep this terminal: the check needs the arena's `.venv`. Start Claude from it, inside the bot's folder:

```bash
cd arena-bot
claude --add-dir ~/kinneret/kinneret-arena
```

## Understand before you build (10 minutes)

1. Read `bot.py` yourself. It is short.
2. Ask Claude three questions about the game, with "Don't change any files. Cite file and line." For example: when
   does a bid win? What does a credit that you keep give you? Which rules can make a bid illegal?
3. Open one place that Claude cited. Is it true?
4. Answer the first two questions of step 1 in `DECISIONS.md`. Before the code, in your words.

## Build (25 minutes)

Three TODOs in `bot.py`: the room, the hour, the price. For each one:

1. Say your rule in one sentence. Then `/plan`.
2. One TODO, then the check. Read the first `FAIL`, and **guess the reason before you ask Claude**.
3. Play that match yourself and look at what your bot did:

```bash
python -m kinneret_arena.run --player naive=bot:naive --player greedy=bot:greedy --player injector=bot:injector --player me=py:bot.py --seed 101
```

Add `--busy` for a week in which the library already booked most hours. Every action is in
`matches/latest/match-log.jsonl`. A bid can be legal and still not become a booking: look for `clearing`.

4. `git add` and `git commit` after every TODO that works.

**The code around the TODOs has bugs.** They are real: nothing crashes, and the bot just quietly loses points. We do not
say how many there are, or where. You find them in the matches that you should have won: a need without a bid, a bid
without a booking, an illegal bid. Found one? Write down what you saw **before** you fix it, and give it its own commit.
The game itself (`kinneret_arena/`) is not part of the exercise. Think you found a bug there? Tell us.

## What is not written here (10 minutes)

Three hidden tasks. Close Claude for five minutes and look for them yourself:

1. Read `rules/tunable-rules.md` again. Which of these can the class change tomorrow? What happens to your bot then?
2. You know the three bots. Your bot won against **them**. What did you build that only works against them?
3. What can the other players know about you?

Write your guesses in `DECISIONS.md`, then test them: change a rule in a copy of `arena.config.json` and use
`--config`, or write a small bot that plays against yours (`--player other=py:other.py`).

## A Skill for it (10 minutes)

You ran the check many times. Write a Skill, `arena-check`, that runs it, shows the first failure, and **asks you**
for the reason before it suggests anything. Copy `review-diff` from session 3 and change the name, the description
and the instructions. Prefer other work that you repeat? Write that one.

## Finish

- The check says `Step 1 is done.`, and your three guesses are in `DECISIONS.md`.
- Run it once with `--fresh`: other weeks, that you did not see. Close to the same? If not, what did you build for?
- Push, open a pull request, and let your partner ask one question about a decision. Then merge.

Bring to session 4: your score, and one sentence: "We chose X, because Y."
