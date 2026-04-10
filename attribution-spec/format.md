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

1. Explicit segments (`l` non-empty) claim their lines first, in order.
2. The first segment with `l: []` is the residual owner — it claims all
   lines not already claimed by an explicit segment.
3. Only one residual segment per file is meaningful; additional `l: []`
   segments SHOULD NOT appear and MUST be ignored by readers.

## Source string conventions

- AI source: `agent|<tool>(<model>)` — model may be omitted: `agent|<tool>`
- Human source: `operator`

## FAQ

### Can one file have multiple tools in one commit?
Yes. Add one segment per source and list exact line ownership.

### What if a segment has empty `l`?
It is residual ownership for unclaimed lines.

### What if the model is not known at write time?
Use `agent|<tool>` without the parenthesised model suffix. Readers must
handle both forms.
