---
name: day-one-refactor
description: Refactor a repository so it reads as if it had been designed with full knowledge from the first commit. Mines the Git history for everything the project learned the hard way (fixes, reverts, reworks, abandoned approaches), then rewrites the code so that knowledge is built into the design and the scars of getting there are gone - stacked patches, compat shims, `_v2`/`_new`/`legacy` names, dead code, comments that narrate old bugs. Runs as three summarizing rounds, three working rounds and one review round. Use this whenever the user wants to clean up a repo that grew by trial and error, remove iteration traces or patch-on-patch code, make a codebase look deliberately designed, "refactor as if we knew from day one", polish a repo before open-sourcing, handing it over or showing it to reviewers, or pay down the mess left by a long debugging or vibe-coding session, even if they never say "refactor".
---

# Day-one refactor

A repository that was debugged into existence carries two things from its history: **knowledge** (every fix encodes a requirement someone discovered) and **scars** (the awkward shape the code took while discovering it). This skill keeps all of the knowledge and removes all of the scars, so the result reads like the work of someone who understood the problem before writing the first line.

The two must not be confused. Removing a scar never means removing the fix behind it. A guard added after a crash stays as behaviour; what goes is the bolted-on look: the special case stacked on a special case, the comment retelling the incident, the function called `parse_v2`.

The work runs in seven rounds: three of summarizing, three of working, one of review. Do them in order and finish each before starting the next, because each round feeds the one after it. Tell the user in a line or two when a round ends and what it found; do not stop to ask for approval between rounds unless something below says to.

## Before starting

- Confirm the target is a Git repository with history (`git log`). With no history, say so and offer to work from the code alone (skip round 1, and lean on round 2).
- Check `git status`. If there is uncommitted work, tell the user and work around it rather than stashing or discarding it.
- Find out how the project proves it works: test command, build, type check, linter. Run it now and record the result as the **baseline**. Failures that exist before you touch anything are not yours to hide; note them and keep them from getting worse.
- Keep your notes (digest, ledger, plan) outside the repository, in a temp or scratch directory. A `REFACTOR_PLAN.md` left in the tree is itself an iteration trace.

## Summarizing

### Round 1 - What the history learned

Read the history to recover what the project knows now that it did not know at the start.

Run the bundled digest first; it is much faster than paging through `git log`:

```bash
python3 <skill-dir>/scripts/history_digest.py <repo> > <notes-dir>/history.md
```

It lists commits classified by intent (fix, revert, rework, wip), the files with the most churn and the most fix commits, files that were added and later deleted, and renames. Then read the actual diffs of the commits that matter (`git show <sha>`): fixes, reverts, anything that reworked an earlier commit. Commit subjects are often vague or wrong; the diff is the truth.

Produce the **lesson ledger**: one entry per thing learned.

| Lesson | Evidence | Where it lives now | How it is protected |
|---|---|---|---|
| Empty input must return `[]`, not raise | `a1b2c3d` fix crash on empty file | `parser.py: if not text: return []` | `test_empty_input` |

The last column matters most. A lesson with no test is one you can silently lose during the rewrite, so note it; round 4 starts by closing those gaps.

Also note the dead ends: approaches that were tried and abandoned. Their leftovers are prime scar material.

### Round 2 - Where the scars are

Now read the code as it stands and catalogue everything that shows it was arrived at rather than designed. The scanner gives leads:

```bash
python3 <skill-dir>/scripts/scan_traces.py <repo> > <notes-dir>/traces.md
```

It only matches text patterns, so treat its output as a place to start reading and not as the list. Most serious scars have no keyword. Read the high-churn files from round 1 in full. Look for:

- **Structure**: modules whose boundaries follow the order things were built in rather than the problem; a `utils`/`helpers`/`misc` file that accreted; two implementations of one idea; a file that exists only because an old one was too risky to touch; abstractions with a single caller, left from a plan that changed.
- **Logic**: a general path followed by a growing list of special cases; conditions re-checked at several layers because nobody trusted the layer below; flags and parameters that only ever take one value; data converted to one shape and then converted back; retries, sleeps and broad `except`/`catch` blocks added to make a symptom go away; compat shims for callers that no longer exist; unreachable branches.
- **Surface**: names with `new`, `old`, `v2`, `fixed`, `tmp`, `real`, `legacy`, `final`; names that describe what a thing used to do; comments that tell a story ("previously", "no longer", "fixes #12", "turns out"); commented-out code; stale TODOs; tests named after bugs (`test_issue_41`, `test_regression_crash`); README or docs sections that describe a past state; config keys nobody reads; inconsistent conventions between old and new files.

Tie each scar back to the ledger where you can: knowing which lesson produced a scar tells you what the clean version has to keep.

### Round 3 - The day-one design

With the lessons and the scars in hand, write down the design a person would have chosen on day one if they had known everything in the ledger. Keep it short and concrete:

- The purpose of the project in a sentence or two, and the concepts it is really about.
- The target layout: which modules exist, what each owns, how data flows through them.
- For every lesson, where it lives in that design as a natural property instead of a patch. "Empty input returns `[]`" should fall out of how the parser is written, not sit in a guard at the top.
- One naming and style convention for the whole repo, taken from the best existing code rather than invented.
- What gets deleted outright.
- The work plan for rounds 4-6, ordered so the tests can run after each step.

Stay inside what the project already does. This is not the moment for new features, a new framework, or a different language idiom than the repo uses. The test of the design is that every part of it is justified by something in the ledger or by the existing behaviour; if you cannot say what a new abstraction is for, the day-one author would not have written it either.

**Stop and ask the user before continuing if the design would change anything outsiders depend on**: a public API, a CLI flag, a file format, a database schema, a config key in use. Everything internal is yours to reshape. Otherwise give the user the three summaries in brief and go on.

## Working

Run the checks after every round, and after any risky step inside one. Behaviour that the baseline had, the result has. If a check breaks, fix the cause before moving on; do not weaken or delete a test to get back to green.

"Behaviour" includes what the program does with bad input: the exit code, the message, a silent fallback to a default. Those are easy to change by accident, most often by swapping hand-written argument or input handling for a library that validates differently. When the user-facing surface is a command line or an API, record its output on a spread of valid and invalid inputs before round 4 and compare again after each round. If an old behaviour looks like a mistake (a bad flag value silently ignored, a stack trace instead of a message), keep it and list it in the report for the user to decide; fixing it is a behaviour change, not a refactor.

### Round 4 - Structure

Start by writing tests for any ledger lesson that has none, against the *current* code, so the rewrite is held to them. Then reshape the repository into the round 3 layout: move and merge modules, split the ones doing two jobs, delete dead code, dead files, unused dependencies and unread config. Use `git mv` for moves so history stays followable. Do not polish the insides yet; get the pieces into the right places.

### Round 5 - Logic

Inside each module, replace accumulated patches with the direct implementation. The usual move is to find the general rule that a pile of special cases was approximating and write that rule: a normalization step at the boundary instead of checks scattered downstream, a data structure that cannot hold the bad state instead of guards against it, one code path instead of two that differ by a flag. Remove defensive checks that the new shape makes impossible, and keep the ones that guard real outside input. Go back to the ledger for each module you finish and confirm every lesson is still honoured.

### Round 6 - Surface

Make it read as one voice. Rename things for what they are. Rewrite comments so they state a present-tense fact about the design ("offsets are 1-based because the file format is") instead of a story about how it was found, and delete comments that only repeat the code. Rename tests for the behaviour they pin down (`test_issue_41` becomes `test_empty_input_returns_no_rows`). Bring README, docs, examples and config in line with the code as it is now. Apply the single convention everywhere.

Some things look like traces and are not; leave them alone:

- **Records written for users**: `CHANGELOG`, release notes, migration guides, deprecation notices for interfaces people still call. They are part of the product.
- **Attribution and legal text**: licence headers, author and copyright lines, third-party notices.
- **Comments that explain a non-obvious constraint**. Keep the constraint, drop the anecdote.
- **Workarounds for a live external problem** (a bug in a dependency, a platform quirk). Keep them, and say plainly what they work around.

## Round 7 - Review

Review with fresh eyes, because by now you know the history too well to see what still shows.

1. **Cold read.** If you can start a subagent, give it only the final working tree, no history and no notes, and ask: "Which parts of this code look like they were patched, reworked or left over, and why?" Without subagents, reread every changed file top to bottom yourself, asking that question. Fix what it finds.
2. **Ledger check.** Walk the ledger row by row and point at the code and the test that carry each lesson. Any lesson you cannot find is a regression: restore it.
3. **Verification.** Run the full baseline checks again and compare with the baseline. Rerun `scan_traces.py` and account for every remaining hit (most should be the legitimate cases above).
4. **Diff read.** Read `git diff` against the starting commit once, looking for accidental behaviour changes, dropped error handling and anything unrelated that slipped in.

Then report to the user:

- what the repository looked like and what it looks like now (layout before and after, in a few lines);
- the ledger, with each lesson and where it now lives;
- check results before and after, stated exactly, including anything that was already failing;
- what you deliberately left alone and why;
- anything that needs the user's decision.

## Git itself

By default this skill changes the working tree only, and leaves the result uncommitted for the user to look at. Commit when the user asks, with messages that describe the change.

The commit history is a separate matter. Rewriting or squashing it destroys other people's references and cannot be undone once pushed, so do it only when the user asks for that explicitly. When they do: make a backup branch or tag first, build the new history on a new branch, tell them exactly what will be replaced, and never force-push without a direct yes.
