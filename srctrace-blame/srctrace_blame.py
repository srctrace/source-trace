#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys


def git(args):
    proc = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git failed")
    return proc.stdout


def parse_blame(path):
    out = git(["blame", "--porcelain", "--", path])
    rows = []
    i = 0
    lines = out.splitlines()
    cur = None
    while i < len(lines):
        line = lines[i]
        if line.startswith("\t") and cur is not None:
            rows.append({"commit": cur["commit"], "orig_line": cur["orig"], "final_line": cur["final"], "code": line[1:]})
            cur["orig"] += 1
            cur["final"] += 1
            i += 1
            continue
        parts = line.split()
        if len(parts) >= 3:
            try:
                cur = {"commit": parts[0], "orig": int(parts[1]), "final": int(parts[2])}
            except ValueError:
                cur = None
        i += 1
    return rows


def check_not_binary(path):
    with open(path, "rb") as fh:
        if b"\x00" in fh.read(8192):
            raise RuntimeError("binary files are not supported")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--format", choices=["text", "json", "csv"], default="json")
    ap.add_argument("--since")
    args = ap.parse_args()
    check_not_binary(args.file)
    print(json.dumps(parse_blame(args.file), indent=2))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)

# color output added later in the series
