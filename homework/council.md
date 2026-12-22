# Homework (optional): build your council

Your council is a team of advisers on your own computer. Before each turn they argue. Then your **captain**
(the only one who can act in the game) decides.

- **Persona**: a short text that tells an agent who it is, what it cares about and how it decides.
- **Captain**: the agent that reads the advice and plays the turn. Its text is in `CLAUDE.md`.

You get **one example**, the skeptic. Everything else is yours: the other advisers, the captain, and the ideas.

## Setup
```bash
source .venv/Scripts/activate
cd ~/kinneret/roombook-py
cp -r ../kinneret-arena/council-template arena-council
python -m kinneret_arena.council arena-council --check
```
The check says that your council is too small. That is right: one adviser has nobody to argue with.

## Step 1: read the example
Open `arena-council/.claude/agents/skeptic.md`. Before you run anything, write down: which offer will the skeptic
refuse although it is good?

## Step 2: write your advisers
Write one, two or three more files next to the skeptic (a council has 2 to 4). The part between the `---` lines keeps
its form; change the name and the description. You may also change the skeptic, or throw it out.
```bash
python -m kinneret_arena.council arena-council --try
```
Cover the names in the debate. Can you still tell who is speaking? If not, you have one adviser with two names.

## Step 3: write the captain
Open `arena-council/CLAUDE.md`. It is almost empty. Test yours with a question, and with a dilemma against 12 captains
that nobody gave a character:
```bash
python -m kinneret_arena.council arena-council --ask "your question"
python -m kinneret_arena.council arena-council --dilemma snack_fund
```
There are five more dilemmas (`--help` lists them). Play the same one three times. Was it your captain, or luck?

## Step 4: play a match
```bash
python -m kinneret_arena.run --player mine=council:arena-council --player greedy=bot:greedy --rounds 1
```
In class: `python -m kinneret_arena.play --server <the address> --code <the code> --name <team> --council arena-council`

Everything that was said is in `matches/live/<your player name>/council/minutes.md`.

## Step 5: outsmart the arena, and your lecturer
The lecturer built this game and thinks that they know how you will play. Prove them wrong. Find something that the rules
allow and that nobody expects: a strange adviser, a strange captain, a strange deal.

There is one limit: only the tools of the game. Another student's computer, the server and the accounts are not part of it.

Write your idea in `DECISIONS.md` **before** the match, and do not tell anybody. After the match, show it.

## What it costs
Every phase calls Claude up to **2 times for each adviser**, plus 1 captain. Three advisers: up to 7 calls per phase,
from your own Claude plan. Test with `--rounds 1`. If a phase has no time left, the captain plays alone.

## Write in DECISIONS.md
1. Find a turn where the captain did not follow its advisers. Who was right, and how do you know?
2. Find a turn where all the advisers agreed. Is that a good sign?
3. What would you never leave to the advisers?
