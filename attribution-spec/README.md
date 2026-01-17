# SourceTrace Attribution Spec

SourceTrace stores attribution metadata in Git Notes at:

```text
refs/notes/srctrace/attribution
```

Notes are attached to commits. A note can contain attribution segments for every file touched by that commit.

- `format.md` - JSON schema and field behavior
- `hashing.md` - commit-keyed lookup model
- `examples/` - concrete note payloads
