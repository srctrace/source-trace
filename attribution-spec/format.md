# Format

## Location

- Notes ref: `refs/notes/srctrace/attribution`
- Attachment target: commit SHA

## Schema

```json
{
  "v": 1,
  "f": {
    "src/auth/login.ts": [
      {
        "s": "agent|cursor(claude-3-7-sonnet-20250219)",
        "l": [1, "5-12", 47]
      },
      {
        "s": "operator",
        "l": ["48-89"]
      }
    ],
    "src/auth/utils.ts": [
      {
        "s": "agent|copilot(gpt-4o)",
        "l": []
      }
    ]
  }
}
```

## Field reference

- `v` - schema version, currently `1`
- `f` - map of `file_path -> attribution segments`
- `s` - source string
- `l` - line selectors:
  - integer for a single line
  - `"start-end"` for an inclusive range
  - `[]` means residual ownership for lines not claimed by earlier explicit segments

## Segment precedence

For one file's segment list:

1. Explicit segments (`l` non-empty) claim their lines first.
2. The first segment with `l: []` claims all remaining lines.
3. Additional residual segments SHOULD be avoided.

## Source string conventions

- AI source: `agent|<tool>(<model>)`
- Human source: `operator`

## FAQ

### Can one file have multiple tools in one commit?
Yes. Add one segment per source and list exact line ownership.

### What if a segment has empty `l`?
It is residual ownership for unclaimed lines.
