#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set, Tuple


def git(args: List[str], cwd: Optional[str] = None) -> str:
    proc = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git failed: {' '.join(args)}")
    return proc.stdout


def git_ok(args: List[str], cwd: Optional[str] = None) -> Tuple[bool, str]:
    proc = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd)
    return proc.returncode == 0, proc.stdout


def find_repo_root(file_path: str) -> str:
    file_dir = os.path.dirname(os.path.abspath(file_path))
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=file_dir
    )
    if proc.returncode != 0:
        raise RuntimeError(f"not inside a git repository: {file_dir}")
    return proc.stdout.strip()


def parse_iso_date(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def commit_date(commit: str) -> dt.datetime:
    raw = git(["show", "--no-patch", "--format=%cI", commit]).strip()
    return parse_iso_date(raw)


def list_note_commits(ref: str) -> List[str]:
    out = git(["notes", f"--ref={ref}", "list"])
    commits = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2:
            commits.append(parts[1])
    return commits


def _vscode_note_dirs() -> List[str]:
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
        apps = ["Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf"]
    elif sys.platform == "win32":
        base = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
        apps = ["Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf"]
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.join(home, ".config"))
        apps = ["Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf"]
    dirs = []
    for app in apps:
        candidate = os.path.join(base, app, "User", "globalStorage",
                                 "srctrace.source-trace", "git-notes")
        if os.path.isdir(candidate):
            dirs.append(candidate)
    return dirs


def _read_local_note(local_notes_dir: str, short_commit: str) -> Optional[str]:
    try:
        for name in os.listdir(local_notes_dir):
            if name.startswith(short_commit):
                path = os.path.join(local_notes_dir, name)
                with open(path, "r", encoding="utf-8") as fh:
                    return fh.read().strip() or None
    except OSError:
        pass
    return None


def _find_note_in_vscode(short_commit: str) -> Optional[str]:
    for notes_root in _vscode_note_dirs():
        try:
            for repo_hash in os.listdir(notes_root):
                repo_dir = os.path.join(notes_root, repo_hash)
                if not os.path.isdir(repo_dir):
                    continue
                result = _read_local_note(repo_dir, short_commit)
                if result is not None:
                    return result
        except OSError:
            continue
    return None


def parse_note(commit: str, ref: str, local_notes_dir: Optional[str] = None) -> Optional[dict]:
    ok, text = git_ok(["notes", f"--ref={ref}", "show", commit])
    if not ok:
        if local_notes_dir:
            text = _read_local_note(local_notes_dir, commit[:8])
        else:
            text = _find_note_in_vscode(commit[:8])
        if not text:
            return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    files = payload.get("f")
    if not isinstance(files, dict):
        return None
    return payload


def parse_selector(item) -> Set[int]:
    if isinstance(item, int):
        return {item}
    if isinstance(item, str):
        if "-" in item:
            left, right = item.split("-", 1)
            a = int(left)
            b = int(right)
            if b < a:
                a, b = b, a
            return set(range(a, b + 1))
        return {int(item)}
    return set()


def parse_source(source: str) -> Tuple[str, str, bool]:
    if source.startswith("agent|") and "(" in source and source.endswith(")"):
        tool = source.split("|", 1)[1].split("(", 1)[0]
        model = source.rsplit("(", 1)[1][:-1]
        return tool, model, True
    if source == "operator":
        return "operator", "", False
    return source, "", source.startswith("agent|")


def file_line_count_at_commit(commit: str, path: str) -> int:
    ok, out = git_ok(["show", f"{commit}:{path}"])
    if not ok:
        return 0
    return len(out.splitlines())


def resolve_segments_to_lines(commit: str, path: str, segments: List[dict]) -> Dict[int, str]:
    explicit: Dict[int, str] = {}
    residual_source = None

    for seg in segments:
        source = seg.get("s", "unknown")
        lines = seg.get("l", [])
        if not isinstance(lines, list):
            continue
        if not lines and residual_source is None:
            residual_source = source
            continue
        for entry in lines:
            for line_no in parse_selector(entry):
                explicit[line_no] = source

    if residual_source is None:
        return explicit

    max_line = file_line_count_at_commit(commit, path)
    if max_line <= 0:
        return explicit

    for i in range(1, max_line + 1):
        if i not in explicit:
            explicit[i] = residual_source

    return explicit


def parse_blame_porcelain(file_path: str, cwd: Optional[str] = None) -> List[dict]:
    out = git(["blame", "--porcelain", "--", file_path], cwd=cwd)
    lines = out.splitlines()
    results = []
    i = 0
    current = None

    while i < len(lines):
        line = lines[i]
        if line.startswith("\t") and current is not None:
            results.append(
                {
                    "commit": current["commit"],
                    "orig_line": current["orig_line"],
                    "final_line": current["final_line"],
                    "code": line[1:],
                }
            )
            current["orig_line"] += 1
            current["final_line"] += 1
            i += 1
            continue

        parts = line.split()
        if len(parts) >= 3:
            try:
                current = {
                    "commit": parts[0],
                    "orig_line": int(parts[1]),
                    "final_line": int(parts[2]),
                }
            except ValueError:
                current = None
        i += 1

    return results


def head_survival_index(file_path: str, cwd: Optional[str] = None) -> Set[Tuple[str, int]]:
    pairs = set()
    for row in parse_blame_porcelain(file_path, cwd=cwd):
        pairs.add((row["commit"], row["orig_line"]))
    return pairs


def rel_repo_path(path: str, repo_root: str) -> str:
    abs_path = os.path.abspath(path)
    abs_top = os.path.abspath(repo_root)
    if abs_path.startswith(abs_top + os.sep):
        return os.path.relpath(abs_path, abs_top).replace("\\", "/")
    return path


@dataclass
class Aggregate:
    generated: int = 0
    survived: int = 0
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None


def history_command(args) -> int:
    repo_root = find_repo_root(args.file)
    rel = rel_repo_path(args.file, repo_root)
    survive_index = head_survival_index(args.file, cwd=repo_root)
    log_out = git(["log", "--follow", "--date=iso", "--format=%H\t%ad", "--", args.file])

    lines = []
    for row in log_out.splitlines():
        if not row.strip():
            continue
        commit, date = row.split("\t", 1)
        note = parse_note(commit, args.ref, getattr(args, "local_notes_dir", None))
        if not note:
            continue
        files = note.get("f", {})
        segments = files.get(rel)
        if not isinstance(segments, list):
            continue
        resolved = resolve_segments_to_lines(commit, rel, segments)
        by_source = defaultdict(int)
        survived_by_source = defaultdict(int)
        for line_no, source in resolved.items():
            by_source[source] += 1
            if (commit, line_no) in survive_index:
                survived_by_source[source] += 1

        lines.append({"commit": commit, "date": date, "sources": by_source, "survived": survived_by_source})

    if args.json:
        payload = []
        for item in lines:
            payload.append(
                {
                    "commit": item["commit"],
                    "date": item["date"],
                    "sources": dict(item["sources"]),
                    "survived": dict(item["survived"]),
                }
            )
        print(json.dumps(payload, indent=2))
        return 0

    for item in lines:
        print(f"{item['commit'][:8]} {item['date']}")
        for source, count in sorted(item["sources"].items()):
            surv = item["survived"].get(source, 0)
            print(f"  {source}: {count} lines ({surv} survive)")
    return 0


def query_command(args) -> int:
    repo_root = find_repo_root(args.file)
    rel = rel_repo_path(args.file, repo_root)
    blame = parse_blame_porcelain(args.file, cwd=repo_root)
    target = None
    for row in blame:
        if row["final_line"] == args.line:
            target = row
            break

    if target is None:
        print(json.dumps({"error": "line out of range", "line": args.line}))
        return 1

    commit = target["commit"]
    note = parse_note(commit, args.ref, getattr(args, "local_notes_dir", None))
    source = "unknown"
    if note:
        segs = note.get("f", {}).get(rel)
        if isinstance(segs, list):
            resolved = resolve_segments_to_lines(commit, rel, segs)
            source = resolved.get(target["orig_line"], "unknown")

    payload = {
        "line": args.line,
        "source": source,
        "commit": commit,
        "date": git(["show", "--no-patch", "--format=%cI", commit]).strip(),
        "survived": True,
        "code": target["code"],
    }
    print(json.dumps(payload, indent=2))
    return 0


def iter_filtered_commits(ref: str, days: Optional[int]) -> Iterable[Tuple[str, str]]:
    now = dt.datetime.now(tz=dt.timezone.utc)
    cutoff = now - dt.timedelta(days=days) if days is not None else None
    for commit in list_note_commits(ref):
        date = commit_date(commit)
        if cutoff and date < cutoff:
            continue
        yield commit, date.date().isoformat()


def should_include(source: str, tool_filter: Optional[str], model_filter: Optional[str]) -> bool:
    tool, model, is_ai = parse_source(source)
    if not is_ai:
        return False
    if tool_filter and tool != tool_filter:
        return False
    if model_filter and model != model_filter:
        return False
    return True


def get_head_survival_for_file(cache: Dict[str, Set[Tuple[str, int]]], path: str) -> Set[Tuple[str, int]]:
    if path in cache:
        return cache[path]
    ok, _ = git_ok(["show", f"HEAD:{path}"])
    if not ok:
        cache[path] = set()
        return cache[path]

    out = git(["blame", "--porcelain", "HEAD", "--", path])
    pairs: Set[Tuple[str, int]] = set()
    i = 0
    rows = out.splitlines()
    cur_commit = None
    cur_orig = None
    while i < len(rows):
        line = rows[i]
        if line.startswith("\t") and cur_commit is not None and cur_orig is not None:
            pairs.add((cur_commit, cur_orig))
            cur_orig += 1
            i += 1
            continue
        parts = line.split()
        if len(parts) >= 3:
            try:
                cur_commit = parts[0]
                cur_orig = int(parts[1])
            except ValueError:
                cur_commit = None
                cur_orig = None
        i += 1

    cache[path] = pairs
    return pairs


def accumulate(days: Optional[int], ref: str, tool: Optional[str], model: Optional[str], local_notes_dir: Optional[str] = None) -> Dict[str, Aggregate]:
    aggregates: Dict[str, Aggregate] = defaultdict(Aggregate)
    head_cache: Dict[str, Set[Tuple[str, int]]] = {}

    for commit, date_str in iter_filtered_commits(ref, days):
        note = parse_note(commit, ref, local_notes_dir)
        if not note:
            continue
        files = note.get("f", {})
        if not isinstance(files, dict):
            continue

        for path, segments in files.items():
            if not isinstance(segments, list):
                continue
            resolved = resolve_segments_to_lines(commit, path, segments)
            head_pairs = get_head_survival_for_file(head_cache, path)
            for line_no, source in resolved.items():
                if not should_include(source, tool, model):
                    continue
                _, model_name, _ = parse_source(source)
                key = model_name or source
                agg = aggregates[key]
                agg.generated += 1
                if (commit, line_no) in head_pairs:
                    agg.survived += 1
                if agg.first_seen is None or date_str < agg.first_seen:
                    agg.first_seen = date_str
                if agg.last_seen is None or date_str > agg.last_seen:
                    agg.last_seen = date_str

    return aggregates


def survival_command(args) -> int:
    agg = accumulate(args.days, args.ref, args.tool, args.model, getattr(args, "local_notes_dir", None))
    total_gen = sum(v.generated for v in agg.values())
    total_surv = sum(v.survived for v in agg.values())
    rate = (100.0 * total_surv / total_gen) if total_gen else 0.0

    payload = {
        "generated": total_gen,
        "survived": total_surv,
        "survival_rate": round(rate, 2),
        "models": {
            k: {
                "generated": v.generated,
                "survived": v.survived,
                "survival_rate": round((100.0 * v.survived / v.generated), 2) if v.generated else 0.0,
                "first_seen": v.first_seen,
                "last_seen": v.last_seen,
            }
            for k, v in sorted(agg.items())
        },
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"generated={payload['generated']} survived={payload['survived']} survival_rate={payload['survival_rate']}%")
        for key, item in payload["models"].items():
            print(
                f"  {key}: generated={item['generated']} survived={item['survived']} "
                f"survival_rate={item['survival_rate']}% first_seen={item['first_seen']} last_seen={item['last_seen']}"
            )
    return 0


def models_command(args) -> int:
    agg = accumulate(None, args.ref, None, None, getattr(args, "local_notes_dir", None))
    if args.json:
        payload = {
            k: {
                "generated": v.generated,
                "survived": v.survived,
                "survival_rate": round((100.0 * v.survived / v.generated), 2) if v.generated else 0.0,
                "first_seen": v.first_seen,
                "last_seen": v.last_seen,
            }
            for k, v in sorted(agg.items())
        }
        print(json.dumps(payload, indent=2))
        return 0

    print("model\tgenerated\tsurvived\tsurvival%\tfirst_seen\tlast_seen")
    for model_name, item in sorted(agg.items()):
        rate = (100.0 * item.survived / item.generated) if item.generated else 0.0
        print(
            f"{model_name}\t{item.generated}\t{item.survived}\t{rate:.2f}\t"
            f"{item.first_seen or '-'}\t{item.last_seen or '-'}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SourceTrace attribution history CLI")
    parser.add_argument("--ref", default="srctrace/attribution", help="Git notes ref")
    parser.add_argument("--local-notes-dir", help="Directory of local note files (one file per full commit hash)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_hist = sub.add_parser("history", help="Show history for a file")
    p_hist.add_argument("file")
    p_hist.add_argument("--json", action="store_true")
    p_hist.set_defaults(func=history_command)

    p_query = sub.add_parser("query", help="Query attribution for a specific line")
    p_query.add_argument("file")
    p_query.add_argument("--line", type=int, required=True)
    p_query.set_defaults(func=query_command)

    p_surv = sub.add_parser("survival", help="Compute AI line survival")
    p_surv.add_argument("--days", type=int)
    p_surv.add_argument("--tool")
    p_surv.add_argument("--model")
    p_surv.add_argument("--json", action="store_true")
    p_surv.set_defaults(func=survival_command)

    p_models = sub.add_parser("models", help="Show model-level survival summary")
    p_models.add_argument("--json", action="store_true")
    p_models.set_defaults(func=models_command)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
