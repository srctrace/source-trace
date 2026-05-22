# srctrace-history

Query attribution history and survival metrics from SourceTrace git notes.

## Usage

```bash
python3 srctrace_history.py history path/to/file.py
python3 srctrace_history.py query path/to/file.py --line 42
python3 srctrace_history.py survival --days 30 --tool cursor
python3 srctrace_history.py models
```

## Subcommands

- `history <file>`
- `query <file> --line N`
- `survival [--days N] [--tool T] [--model M]`
- `models`

## Flags

- `--ref <notes-ref>` (default: `srctrace/attribution`)
- `--local-notes-dir <path>` — read notes from a local file cache instead
  of git notes (see srctrace-blame README for details)
