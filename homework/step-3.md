# Step 3: would you notice if it broke?

After session 5. About one hour. You practise: tests that can fail, a pull request, a review.

Your bot works today. Tomorrow somebody changes it, maybe an agent. This step breaks your bot in six ways, one at a
time, and runs your tests. A fault that your tests do not notice is a fault that you would ship.

```bash
cd ~/kinneret/kinneret-arena && git pull
source .venv/Scripts/activate
cd ~/kinneret/roombook-py
git switch main && git pull
git switch -c arena/step-3
cp ~/kinneret/kinneret-arena/homework/test_bot.py arena-bot/
python -m kinneret_arena.check 3 arena-bot
```

You should see: the test passes, and the faults are not noticed. A green test is not proof.

1. Write your tests from your `strategy.md`, not from the code. One criterion, one test.
   `Scene`, in `kinneret_arena/scene.py`, builds one moment of a match.
2. Try first **without** reading `kinneret_arena/faults.py`. How many do you notice?
3. Let Claude write one test. Before you keep it, break `bot.py` by hand. Does the test fail?
4. Run `python -m kinneret_arena.check hidden2 arena-bot`: the hidden tasks of step 2.
5. Step 3 has three hidden faults. The six you know are always wrong. The hidden ones are wrong only **sometimes**.
   In which situation would your bot break, and no test of yours look there? Write your guesses in `DECISIONS.md`.
6. Open a pull request. Your partner reviews the tests: which behaviour is still not tested? Ask Claude for a review
   too, and compare. Accept at least one comment, or explain why not.

## Finish

- `Step 3 is done.`, and steps 1 and 2 still pass.
- The pull request has a review, an answer, and the output of the check. Merge.

Bring to session 6: your `strategy.md`. Your agent starts from it.
