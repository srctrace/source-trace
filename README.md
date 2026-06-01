# source-trace

Small, practical tools for reading SourceTrace attribution data from Git Notes.

## Repository layout

- `attribution-spec/` - format documentation and examples
- `srctrace-blame/` - line-level AI attribution viewer
- `srctrace-history/` - history and survival analytics CLI

## Quickstart

```bash
python3 srctrace-blame/srctrace_blame.py --help
python3 srctrace-history/srctrace_history.py --help
```

Default notes ref used by both tools:

```text
refs/notes/srctrace/attribution
```

## Notes format (summary)

Each commit note stores JSON like:

```json
{
  "v": 1,
  "f": {
    "path/to/file.py": [
      {"s": "agent|cursor(claude-3-7-sonnet-20250219)", "l": [1, "5-9"]},
      {"s": "operator", "l": []}
    ]
  }
}
```

See `attribution-spec/` for full details.

## Local notes cache

The SourceTrace VS Code extension stores notes in its `globalStorage`
directory as plain files (one per commit hash) rather than in
`refs/notes/srctrace/attribution`. Both tools support reading from this
cache via `--local-notes-dir`:

```bash
python3 srctrace-blame/srctrace_blame.py --local-notes-dir /path/to/cache file.py
python3 srctrace-history/srctrace_history.py --local-notes-dir /path/to/cache history file.py
```

The cache path on macOS is typically:

```text
~/Library/Application Support/Code/User/globalStorage/srctrace.source-trace/git-notes/<repo-hash>/
```

The tool checks the local cache first and falls back to git notes automatically.
