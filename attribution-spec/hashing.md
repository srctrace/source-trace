# Commit-Keyed Lookup

SourceTrace attribution is keyed by commit SHA (not blob SHA).

Implications:

- The same file can have different attribution payloads in different commits.
- `git blame` can be used to map current lines to introducing commits.
- Attribution lookup is: `line -> introducing commit -> git note payload`.

Useful commands:

```bash
git notes --ref=srctrace/attribution show <commit-sha>
git notes --ref=srctrace/attribution list
```
