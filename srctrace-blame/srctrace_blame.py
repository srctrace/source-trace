#!/usr/bin/env python3
import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys
from typing import Dict, List, Optional, Tuple


def git(args: List[str], cwd: Optional[str] = None) -> str:
    proc = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git command failed: {' '.join(args)}")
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
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from exc


def to_rel_repo_path(path: str, repo_root: str) -> str:
    abs_path = os.path.abspath(path)
    abs_top = os.path.abspath(repo_root)
    if abs_path.startswith(abs_top + os.sep):
        rel = os.path.relpath(abs_path, abs_top)
        return rel.replace("\\", "/")
    if os.path.isabs(path):
        return path.replace("\\", "/")
    return path.replace("\\", "/")


def check_not_binary(path: str) -> None:
    with open(path, "rb") as fh:
        sample = fh.read(8192)
    if b"\x00" in sample:
        raise RuntimeError(f"binary files are not supported: {path}")


def parse_line_selector(item) -> List[int]:
    if isinstance(item, int):
        return [item]
    if isinstance(item, str):
        if "-" in item:
            a, b = item.split("-", 1)
            start = int(a)
            end = int(b)
            if end < start:
                start, end = end, start
            return list(range(start, end + 1))
        return [int(item)]
    return []


def parse_note_for_file(note_text: str, rel_file: str) -> Optional[List[dict]]:
    try:
        payload = json.loads(note_text)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    files = payload.get("f")
    if not isinstance(files, dict):
        return None
    segments = files.get(rel_file)
    if not isinstance(segments, list):
        return None
    return segments


def source_for_orig_line(segments: List[dict], orig_line: int) -> str:
    claimed = set()
    residual_source = None

    for seg in segments:
        source = seg.get("s", "unknown")
        lines = seg.get("l", [])
        if not isinstance(lines, list):
            continue
        if not lines and residual_source is None:
            residual_source = source
            continue
        local = set()
        for item in lines:
            local.update(parse_line_selector(item))
        if orig_line in local:
            return source
        claimed.update(local)

    if residual_source is not None and orig_line not in claimed:
        return residual_source
    return "unknown"


def parse_blame_porcelain(file_path: str, cwd: Optional[str] = None) -> List[dict]:
    out = git(["blame", "--porcelain", "--", file_path], cwd=cwd)
    lines = out.splitlines()
    entries: List[dict] = []

    commit_meta: Dict[str, Dict[str, object]] = {}

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line:
            i += 1
            continue

        parts = line.split()
        if len(parts) < 3:
            i += 1
            continue

        try:
            commit = parts[0].lstrip("^")
            orig_line = int(parts[1])
            final_line = int(parts[2])
            group_len = int(parts[3]) if len(parts) >= 4 else 1
        except ValueError:
            i += 1
            continue

        cached = commit_meta.get(commit, {})
        current = {
            "commit": commit,
            "orig_line": orig_line,
            "final_line": final_line,
            "author": cached.get("author", "unknown"),
            "author_time": int(cached.get("author_time", 0)),
        }

        i += 1
        while i < len(lines):
            meta = lines[i]
            if not meta:
                i += 1
                continue
            if meta.startswith("	"):
                break
            if meta.startswith("author "):
                current["author"] = meta[len("author "):]
            elif meta.startswith("author-time "):
                try:
                    current["author_time"] = int(meta[len("author-time "):])
                except ValueError:
                    current["author_time"] = 0
            i += 1

        commit_meta[commit] = {
            "author": current["author"],
            "author_time": current["author_time"],
        }

        consumed = 0
        while i < len(lines) and consumed < group_len and lines[i].startswith("	"):
            item = dict(current)
            item["code"] = lines[i][1:]
            entries.append(item)
            current["orig_line"] += 1
            current["final_line"] += 1
            consumed += 1
            i += 1

    return entries


def parse_agent_source(source: str) -> Tuple[str, str]:
    if source.startswith("agent|"):
        rest = source[len("agent|"):]
        if "(" in rest and rest.endswith(")"):
            tool = rest.split("(", 1)[0]
            model = rest.rsplit("(", 1)[1][:-1]
            return tool, model
        return rest, ""
    if source == "operator":
        return "operator", ""
    return source, ""


def colorize(text: str, source: str, enabled: bool) -> str:
    if not enabled:
        return text
    tool, _ = parse_agent_source(source)
    colors = {
        "cursor": "34",
        "copilot": "32",
        "codex": "36",
        "claude": "35",
        "operator": "90",
        "unknown": "31",
    }
    code = colors.get(tool, "37")
    return f"\033[{code}m{text}\033[0m"


def format_date_from_unix(ts: int) -> str:
    try:
        return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).date().isoformat()
    except (ValueError, OSError, OverflowError):
        return "1970-01-01"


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Show SourceTrace AI blame information")
    parser.add_argument("file", help="Path to file")
    parser.add_argument("--format", choices=["text", "json", "csv"], default="text")
    parser.add_argument("--since", type=parse_iso_date, help="Filter by author date (ISO)")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI color")
    parser.add_argument("--ref", default="srctrace/attribution", help="Git notes ref")
    parser.add_argument("--local-notes-dir", help="Directory of local note files (one file per full commit hash)")
    args = parser.parse_args()

    try:
        check_not_binary(args.file)
        repo_root = find_repo_root(args.file)
        rel_file = to_rel_repo_path(args.file, repo_root)
        blame = parse_blame_porcelain(rel_file, repo_root)

        note_cache: Dict[str, Optional[List[dict]]] = {}
        rows = []
        for line in blame:
            commit = line["commit"]
            if commit not in note_cache:
                ok, note_out = git_ok(["notes", f"--ref={args.ref}", "show", commit], cwd=repo_root)
                note_text: Optional[str] = note_out if ok else None
                if note_text is None:
                    if args.local_notes_dir:
                        note_text = _read_local_note(args.local_notes_dir, commit)
                    else:
                        note_text = _find_note_in_vscode(commit)
                note_cache[commit] = parse_note_for_file(note_text, rel_file) if note_text else None

            segments = note_cache[commit]
            source = source_for_orig_line(segments, line["orig_line"]) if segments else "unknown"

            author_dt = dt.datetime.fromtimestamp(line["author_time"], tz=dt.timezone.utc)
            if args.since and author_dt < args.since:
                continue

            tool, model = parse_agent_source(source)
            rows.append(
                {
                    "final_line": line["final_line"],
                    "orig_line": line["orig_line"],
                    "commit": commit,
                    "author": line["author"],
                    "date": format_date_from_unix(line["author_time"]),
                    "source": source,
                    "tool": tool,
                    "model": model,
                    "code": line["code"],
                }
            )

        if args.format == "json":
            print(json.dumps(rows, indent=2))
            return 0

        if args.format == "csv":
            writer = csv.DictWriter(
                sys.stdout,
                fieldnames=[
                    "final_line",
                    "orig_line",
                    "commit",
                    "author",
                    "date",
                    "source",
                    "tool",
                    "model",
                    "code",
                ],
            )
            writer.writeheader()
            writer.writerows(rows)
            return 0

        enable_color = sys.stdout.isatty() and not args.no_color
        label_width = max((len(f"[{row['source']}]") for row in rows), default=0)
        author_width = max((len(row["author"]) for row in rows), default=0)

        for row in rows:
            short = row["commit"][:8]
            label_plain = f"[{row['source']}]".ljust(label_width)
            label = colorize(label_plain, row["source"], enable_color)
            author = row["author"].ljust(author_width)
            prefix = f"{label} {short} ({author} {row['date']} {row['final_line']:>4})"
            print(f"{prefix} {row['code']}")

        return 0
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
