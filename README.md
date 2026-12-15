# promptdiff-cli

Tiny line-level diff for prompt revisions. It highlights edits and calls out constraints that disappeared between two versions.

## Why

Prompt changes drift. A deleted must line can change output more than a reworded paragraph. This tool keeps the review focused on what changed.

## Behavior

- Reads two UTF-8 text files.
- Compares lines after collapsing internal whitespace.
- Reports added, removed, and paired changed lines.
- Marks removed lines that contain constraint words such as must, never, only, required, ensure, or do not.
- Treats a changed constraint as removed only when the new line drops the constraint wording.
- --json emits a stable object for scripts.
- --fail-on-removed-constraint exits 1 when a constraint disappears.
- Exit code 2 covers missing files, unreadable input, and bad arguments.

## Usage

```sh
python promptdiff.py old.md new.md
```

Sample:

```text
~ 3: Return JSON only. -> Return JSON when asked.
! - 4: Never invent endpoints.
summary: +0 -1 ~1 constraints-removed=1
```

Machine output:

```sh
python promptdiff.py old.md new.md --json
```

## Caveats

- Line matching is not semantic embedding; moved lines appear as remove plus add.
- Constraint detection is keyword based and intentionally conservative.
- Very large files are compared in memory.
- No configuration file; flags are the interface.

## Tests

```sh
python -m unittest discover -s tests -v
```
