#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys


def git(args):
    proc = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git failed")
    return proc.stdout


def history(path):
    out = git(["log", "--follow", "--date=iso", "--format=%H\t%ad", "--", path])
    for line in out.splitlines():
        if line.strip():
            print(line)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("history")
    h.add_argument("file")
    s = sub.add_parser("survival")
    s.add_argument("--days", type=int)
    q = sub.add_parser("query")
    q.add_argument("file")
    q.add_argument("--line", type=int, required=True)
    m = sub.add_parser("models")
    args = ap.parse_args()
    if args.cmd == "history":
        history(args.file)
    elif args.cmd == "survival":
        print(json.dumps({"survival_rate": 0.0}))
    elif args.cmd == "query":
        print(json.dumps({"file": args.file, "line": args.line, "source": "unknown"}))
    elif args.cmd == "models":
        print(json.dumps({}))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
