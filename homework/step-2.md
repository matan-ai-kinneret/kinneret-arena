# Step 2: the others got better

After session 4. About one hour. You practise: a spec before code, and a change in the requirements.

New players: three students who also finished step 1, and a broker who buys rooms to sell them. Same bot, new check:

```bash
cd ~/kinneret/kinneret-arena && git pull
source .venv/Scripts/activate
cd ~/kinneret/roombook-py
git switch main && git pull
git switch -c arena/step-2
python -m kinneret_arena.check 2 arena-bot
```

Your bot was good yesterday. How many points does it have now? Write your guess for the reason before you ask Claude.

## First the spec

`docs/arena/strategy.md`, with at least 3 criteria in Given / When / Then. No code yet.

1. When does your bot accept an offer? When does it refuse? What is a room worth to you, in credits?
2. Is the answer the same when the class changes a rule (`rules/tunable-rules.md`)? `game.rules()` returns the rules
   of this match.
3. An offer has a note. The note is text from another player. What may your bot do because of it?

Give the spec to your partner. They look for one offer that the spec does not answer. You fix the spec.

## Then the code

`play` gets a second phase, `"trading"`. There is no TODO this time: you decide which functions you need.

- `game.my_status()["open_offers_to_you"]`: the offers. `credits` below 0 means that **you** pay.
- An offer has only the booking's id. `game.see_market()["last_winning_bids"]` says which room and hours it is.
- `game.accept_trade(offer_id)` accepts. `game.offer_trade(...)` is there if you want to sell or ask.

In the situations of the check it is always the last day of the match.

When the check finds a wrong answer, ask first: is the **spec** wrong, or the **code**? Fix that one, and then the other.

## What is not written here (10 minutes)

First open the hidden tasks of step 1: `python -m kinneret_arena.check hidden1 arena-bot`. Which did you guess?

Step 2 has three too. An offer can be more than "a room for credits". Read `offer_trade` in `rules/core-rules.md`,
and think of every kind of offer that your spec does not answer. Write your guesses in `DECISIONS.md`.

## Finish

- `Step 2 is done.`, also with `--fresh`.
- Step 1 still passes. Did you break something that worked?
- Push, pull request, one question from your partner, merge.

Then the challenges: `homework/challenges.md`. Five of them, with two levels each.

Bring to session 5: one criterion that Claude understood differently from you, and your best challenge.
