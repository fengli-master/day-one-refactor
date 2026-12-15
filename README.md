# day-one-refactor

An agent skill that refactors a repository so it reads as if it had been designed with full knowledge from the first commit.

A codebase that was debugged into shape carries two things from its history: knowledge (every fix encodes a requirement someone discovered) and scars (stacked patches, `_v2` names, compat shims, dead code, comments that retell old bugs). The skill keeps the knowledge and removes the scars.

## How it works

Seven rounds, in order:

| Round | Kind | What happens |
|---|---|---|
| 1 | Summarize | Read the Git history and build a ledger of every lesson a past fix encodes |
| 2 | Summarize | Catalogue the scars in the code as it stands |
| 3 | Summarize | Write down the design a day-one author would have chosen |
| 4 | Work | Structure: tests for unprotected lessons, then layout, merges, deletions |
| 5 | Work | Logic: replace accumulated patches with the direct implementation |
| 6 | Work | Surface: names, comments, tests, README, one convention |
| 7 | Review | Cold read of the result, ledger check, verification, diff read |

Behaviour is preserved throughout. The skill changes the working tree only; it does not rewrite or squash commit history unless you ask for that explicitly.

## Install

```bash
npx skills add fengli-master/day-one-refactor
```

## Use

Ask your agent for it in your own words, for example:

> Go through the git history and refactor this repo as if I had known exactly what to do from day one.

## Contents

- `SKILL.md`: the instructions
- `scripts/history_digest.py`: summarizes Git history (commit intent, churn per file, abandoned files, renames)
- `scripts/scan_traces.py`: lists text patterns that often mark iteration traces
- `evals/`: two test cases, each of which builds a small repository with a trial-and-error history

Both scripts need Python 3 and Git, and nothing else.

## Licence

MIT. See `LICENSE`.
