# srctrace-blame

Line-level attribution viewer for SourceTrace notes.

## Usage

```bash
python3 srctrace_blame.py path/to/file.py
python3 srctrace_blame.py path/to/file.py --format json
python3 srctrace_blame.py path/to/file.py --format csv --since 2026-01-16
```

## Flags

- `--format {text,json,csv}`
- `--since <ISO date>`
- `--no-color`
- `--ref <notes-ref>` (default: `srctrace/attribution`)
