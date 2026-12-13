# Contributing

Thanks for helping. The easiest and most valuable contribution right now: **run it on a real machine and report what
happened** (`gpuhop report` prints the measured values — attach them; they contain no secret).

* Tests: `python -m unittest discover -s tests -b` (offline, a few seconds, no account needed).
* Code style: standard library only (plus `vastai`), Python 3.9+, user-facing messages in English with a French
  translation through `_("English", "Français")`.
* Anything that could cost money or touch secrets needs a test that proves the guard-rail (see `tests/test_core.py`).
* New profiles: pin a commit, give the sha256, say the licence in the description, and say whether you measured it.
* Do not add telemetry, analytics or update checks. Ever.
