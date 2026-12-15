#!/usr/bin/env python3
"""Summarize a repository's Git history for a day-one refactor.

Prints a Markdown digest: commits classified by intent, per-file churn,
files that were added and later deleted, and renames.

Usage: history_digest.py [repo] [--max-commits N] [--top N]
"""

import argparse
import re
import subprocess
import sys
from collections import Counter, defaultdict

INTENTS = [
    ("revert", re.compile(r"\b(revert|rollback|roll back|undo|back out)\b", re.I)),
    ("fix", re.compile(r"\b(fix(es|ed|ing)?|bug|hotfix|patch|crash|broken|regression|oops|typo|actually|really|again|workaround|hack)\b", re.I)),
    ("rework", re.compile(r"\b(refactor|rework|rewrite|cleanup|clean up|simplif\w+|restructure|rename|move|migrate|replace|switch to)\b", re.I)),
    ("wip", re.compile(r"\b(wip|tmp|temp|try|trying|attempt|experiment|debug|test commit|checkpoint)\b", re.I)),
]

FIELD = "\x1f"
RECORD = "\x1e"


def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True, text=True, errors="replace",
    )
    if result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def classify(subject):
    for intent, pattern in INTENTS:
        if pattern.search(subject):
            return intent
    return "other"


def read_commits(repo, max_commits):
    """Return commits oldest first, each with its per-file line counts and status changes."""
    log_format = f"{RECORD}%h{FIELD}%ad{FIELD}%s"
    limit = [f"-n{max_commits}"] if max_commits else []
    numstat = git(repo, "log", "--no-merges", "--date=short", f"--format={log_format}",
                  "--numstat", "--no-renames", *limit)
    status = git(repo, "log", "--no-merges", f"--format={RECORD}%h",
                 "--name-status", "-M", *limit)

    changes = {}
    for block in status.split(RECORD)[1:]:
        lines = block.strip("\n").split("\n")
        changes[lines[0]] = [line.split("\t") for line in lines[1:] if line]

    commits = []
    for block in numstat.split(RECORD)[1:]:
        lines = block.strip("\n").split("\n")
        sha, date, subject = lines[0].split(FIELD, 2)
        files = []
        for line in lines[1:]:
            parts = line.split("\t")
            if len(parts) == 3:
                added, deleted, path = parts
                files.append((path, int(added) if added.isdigit() else 0,
                              int(deleted) if deleted.isdigit() else 0))
        commits.append({
            "sha": sha, "date": date, "subject": subject,
            "intent": classify(subject), "files": files,
            "changes": changes.get(sha, []),
        })
    commits.reverse()
    return commits


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("repo", nargs="?", default=".")
    parser.add_argument("--max-commits", type=int, default=0,
                        help="only read the most recent N commits (default: all)")
    parser.add_argument("--top", type=int, default=25,
                        help="rows in the churn table (default: 25)")
    args = parser.parse_args()

    commits = read_commits(args.repo, args.max_commits)
    if not commits:
        sys.exit("no commits found")

    tracked = set(git(args.repo, "ls-files").splitlines())
    touched = Counter()
    fixed = Counter()
    added = Counter()
    deleted = Counter()
    for commit in commits:
        for path, plus, minus in commit["files"]:
            touched[path] += 1
            added[path] += plus
            deleted[path] += minus
            if commit["intent"] in ("fix", "revert"):
                fixed[path] += 1

    born = {}
    removed = []
    renames = []
    for commit in commits:
        for change in commit["changes"]:
            code = change[0]
            if code == "A":
                born.setdefault(change[1], commit)
            elif code == "D":
                removed.append((change[1], born.get(change[1]), commit))
            elif code.startswith("R"):
                renames.append((change[1], change[2], commit))

    intents = Counter(commit["intent"] for commit in commits)
    out = []
    out.append("# History digest")
    out.append("")
    out.append(f"{len(commits)} commits, {commits[0]['date']} to {commits[-1]['date']}. "
               + ", ".join(f"{count} {intent}" for intent, count in intents.most_common()) + ".")
    out.append("")
    out.append("Intent is guessed from the commit subject. Read the diff (`git show <sha>`) "
               "of anything marked fix, revert or rework before trusting it.")

    out.append("")
    out.append("## Commits, oldest first")
    out.append("")
    out.append("| sha | date | intent | files | subject |")
    out.append("|---|---|---|---|---|")
    for commit in commits:
        subject = commit["subject"].replace("|", "\\|")
        out.append(f"| {commit['sha']} | {commit['date']} | {commit['intent']} "
                   f"| {len(commit['files'])} | {subject} |")

    out.append("")
    out.append("## Churn by file")
    out.append("")
    out.append("Files still in the tree, most reworked first. A file with many fix commits, "
               "or with far more lines written than it now holds, was found by trial and error.")
    out.append("")
    out.append("| file | commits | fix/revert | lines added | lines deleted |")
    out.append("|---|---|---|---|---|")
    live = [path for path in touched if path in tracked]
    live.sort(key=lambda path: (fixed[path], touched[path], deleted[path]), reverse=True)
    for path in live[:args.top]:
        out.append(f"| {path} | {touched[path]} | {fixed[path]} | {added[path]} | {deleted[path]} |")

    if removed:
        out.append("")
        out.append("## Added, then deleted")
        out.append("")
        out.append("Abandoned approaches. Look for leftovers that still refer to them.")
        out.append("")
        for path, first, last in removed:
            origin = f"added {first['sha']}" if first else "added before the range read"
            out.append(f"- `{path}`: {origin}, deleted {last['sha']} ({last['subject']})")

    if renames:
        out.append("")
        out.append("## Renames")
        out.append("")
        for old, new, commit in renames:
            out.append(f"- `{old}` -> `{new}` in {commit['sha']} ({commit['subject']})")

    print("\n".join(out))


if __name__ == "__main__":
    main()
