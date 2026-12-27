"""Step 3: would your tests notice if the bot broke? The check breaks it in six ways and runs your tests."""

import os
import subprocess
import sys

from . import check
from .faults import FAULTS


def _pytest(folder, fault: str = "") -> tuple[int, str]:
    env = {**os.environ, "ARENA_FAULT": fault, "PYTHONUTF8": "1"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_bot.py"], cwd=folder,
                       env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return r.returncode, (r.stdout.strip() or r.stderr.strip()).splitlines()[-1]


def run(folder, seeds):
    if not (folder / "test_bot.py").exists():
        yield "Your tests pass on your bot", False, f"no {folder / 'test_bot.py'}"
        return
    code, last = _pytest(folder)
    yield "Your tests pass on your bot", code == 0, last
    if code == 0:
        missed = [name for name in FAULTS if _pytest(folder, name)[0] != 1]     # 1: a test failed
        yield (f"Your tests notice all {len(FAULTS)} faults", not missed,
               "not noticed: " + ", ".join(missed) if missed else "every fault made a test fail")
    ok, detail = check.decisions(folder, 3)
    yield "DECISIONS.md: step 3 is answered in your own words", ok, detail
