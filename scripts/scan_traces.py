#!/usr/bin/env python3
"""List text patterns in a repository that often mark iteration traces.

Scans tracked files for names and comments that tend to be left behind by
trial-and-error development. The hits are leads for reading, not a verdict:
many scars match no pattern, and some hits are legitimate.

Usage: scan_traces.py [repo]
"""

import argparse
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

NAME_WORDS = r"new|old|v\d+|fixed|fix|tmp|temp|legacy|final|real|orig|original|backup|bak|copy|deprecated|hack|wip|draft"

CHECKS = [
    ("Names that carry a version or a past",
     re.compile(rf"\b(?:[A-Za-z]\w*?_(?:{NAME_WORDS})\d*|(?:{NAME_WORDS})_[A-Za-z]\w*"
                r"|[a-z]\w*(?:New|Old|V\d+|Fixed|Tmp|Temp|Legacy|Final|Real|Orig|Backup|Copy)\d*)\b")),
    ("Comments that tell a story",
     re.compile(r"(?:#|//|/\*|\*|--|<!--).*\b(?:previously|no longer|used to|turns out|"
                r"for now|temporar\w+|workaround|work around|hack|kludge|band-?aid|"
                r"quick fix|hotfix|fix(?:ed)?:|fix again|just in case|not used|kept? (?:so|for|but)|not sure why|somehow|for some reason|don'?t (?:touch|remove|change)|"
                r"backwards? compat\w*|legacy|deprecated|"
                r"fix(?:es|ed)?\s+(?:for\s+)?#?\d+|issue\s+#?\d+|bug\s+#?\d+|see\s+#\d+)\b", re.I)),
    ("Markers left open",
     re.compile(r"\b(?:TODO|FIXME|XXX|HACK|WTF)\b")),
    ("Commented-out code",
     re.compile(r"^\s*(?:#|//)\s*(?:(?:def|class|function|const|let|var|import|from|return|if|for|while)\b.*"
                r"|[\w.\[\]]+\s*(?:=|\+=)\s*\S.*|[\w.]+\(.*\)\s*;?)\s*$")),
    ("Debugging left in",
     re.compile(r"(?:\bdebugger;|pdb\.set_trace|breakpoint\(\)|dbg!|\bprint\(\s*[\"'](?:here|debug|xxx|\*+|-+|=+))", re.I)),
    ("Symptoms silenced",
     re.compile(r"(?:except\s*:\s*$|except\s+Exception\s*:\s*(?:pass)?\s*$|catch\s*\(\s*\w*\s*\)\s*\{\s*\}|"
                r"\bsleep\(\s*[\d.]+\s*\)|@ts-ignore|eslint-disable|# ?type: ?ignore|# ?noqa)")),
]

FILE_NAME = re.compile(rf"(?:^|[._\-/])(?:{NAME_WORDS})\d*(?:[._\-]|$)|\.(?:orig|bak|rej)$|~$", re.I)
SKIP_SUFFIXES = {".lock", ".min.js", ".map", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".ico",
                 ".pdf", ".woff", ".woff2", ".ttf", ".zip", ".gz", ".bin"}
SKIP_NAMES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "Cargo.lock", "go.sum", "uv.lock"}
MAX_BYTES = 1_000_000


def tracked_files(repo):
    result = subprocess.run(["git", "-C", repo, "ls-files"], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"git ls-files failed: {result.stderr.strip()}")
    return result.stdout.splitlines()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("repo", nargs="?", default=".")
    args = parser.parse_args()

    root = Path(args.repo)
    files = tracked_files(args.repo)
    hits = defaultdict(list)
    odd_names = [path for path in files if FILE_NAME.search(path)]

    for path in files:
        file = root / path
        if file.name in SKIP_NAMES or any(path.endswith(suffix) for suffix in SKIP_SUFFIXES):
            continue
        if not file.is_file() or file.stat().st_size > MAX_BYTES:
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for title, pattern in CHECKS:
                if pattern.search(line):
                    hits[title].append(f"{path}:{number}: {line.strip()[:160]}")

    total = sum(len(lines) for lines in hits.values()) + len(odd_names)
    print("# Trace scan")
    print()
    print(f"{total} leads in {len(files)} tracked files. These are places to start reading. "
          "Structural and logic scars rarely match a pattern, so an empty section proves nothing.")

    if odd_names:
        print()
        print(f"## File names that carry a version or a past ({len(odd_names)})")
        print()
        for path in odd_names:
            print(f"- {path}")

    for title, _ in CHECKS:
        if hits[title]:
            print()
            print(f"## {title} ({len(hits[title])})")
            print()
            for line in hits[title]:
                print(f"- `{line}`")


if __name__ == "__main__":
    main()
