# Homework: your own arena bot

One bot, built from session to session. `git pull` adds one step after each session. Every step improves the
bot you already have, so do them in order. Open the page with the highest number that you have not finished.

- **It is yours.** There is no single solution, and nobody will give you one. Two good bots look different.
- **It is free.** The bot is a Python file. A match makes no model calls.
- **You work in your own roombook repo**, in a folder called `arena-bot/`. Nothing in `kinneret-arena` changes.
- **TypeScript pairs too:** the arena is written in Python, so the bot is also Python. `labs/read-python.md` in
  kinneret-guide helps you read it.

## Claude is your partner here, not your replacement

`arena-bot/CLAUDE.md` tells Claude to ask you before it writes, and to stop when a check fails. Read it: nothing
in it is hidden.

Can you delete it and let Claude solve a step in one prompt? Yes. We tried: sometimes the bot
even passes the check. It never found all the hidden tasks, and you are left with nothing that you can explain. In the next session you open `DECISIONS.md`, explain one decision without Claude, and
change one rule of your bot while we watch. That part is why this homework exists.

When a check fails, find out **why** before you ask for a fix.

## The code you get has bugs

Real ones, like in any code you will ever take over. Nothing crashes. The bot just loses, and you find out why. We do
not say how many there are.

## Every step has three hidden tasks

The step page is not the whole job. A good bot has to handle three more things that the page does **not** name, and
the check does not test them. This is how real work looks: the customer tells you most of it.

- All the clues are in front of you: in `rules/`, in the comments of `bot.py`, in what the game answers, and in the
  match log.
- Write your guesses in `DECISIONS.md`, and make your bot ready for them.
- The check of the hidden tasks opens one session later. We run it together in class.

`Step 1 is done.` from the check means that you did what was written. It does not mean that you are ready.

## When are you done?

Each step has a check. It tells you what went wrong and which match to play again. It does not tell you how to fix it.

```bash
python -m kinneret_arena.check 1 ~/kinneret/roombook-py/arena-bot
```
