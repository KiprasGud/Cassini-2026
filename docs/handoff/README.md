# Hand-off notes

The only channel between work packages. Each WP keeps exactly one file here, `WPxx.md`, updated with every
PR. WP00 reads these in each merge window. Copy this template:

```markdown
# WPxx — <name> — hand-off (updated YYYY-MM-DD HH:MM)

## Status
M1: done | partial | blocked   M2: …   M3: …

## What I built
- Files: …
- How to run: `python -m blackout.<module>` → produces `data/processed/…`
- Acceptance test output: (paste, short)

## How WP00 wires it in (exact code)
```python
# in run_pipeline.py, after X:
from blackout import <module>
value = <module>.<function>(seg) or old_value
```

## Provenance
Layer name(s) and status I register with note(): …

## Limits / honesty
What is approximate, simulated or untested.

## Requests to other WPs (through WP00)
- WPyy: … (why)
```
