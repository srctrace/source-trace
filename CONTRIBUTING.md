# Contributing

## Requirements

- Python 3.9+
- Git 2.30+

## Local checks

```bash
python3 srctrace-blame/srctrace_blame.py --help
python3 srctrace-history/srctrace_history.py --help
```

## Design constraints

- Keep tools stdlib-only.
- Keep output machine-readable when `--json` is requested.
- Prefer git plumbing compatibility over clever parsing shortcuts.
