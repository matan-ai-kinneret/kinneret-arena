# Stage 2: can you trust the result?

New: `tests/`, one conformance test per core rule.

```bash
source .venv/Scripts/activate
python -m pytest -q
```

You should see: every test passes. Pick one test and find the rule it checks in `rules/core-rules.md`.
What do these tests **not** check?
