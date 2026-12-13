#!/usr/bin/env sh
# Run a Python hook with whichever Python actually works here:
# python3 on macOS/Linux, python on Windows (where "python3" can be a Store stub that does nothing).
for py in python3 python; do
  if "$py" -c "import sys" >/dev/null 2>&1; then
    exec "$py" "$@"
  fi
done
echo "Hook could not run: no working Python found. Install Python or fix PATH." >&2
exit 2
