'''Line diff for prompt revisions with removed-constraint checks.'''

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

CONSTRAINT_PATTERN = re.compile(
    r'\b(?:must|should|never|always|only|required|require|ensure|'
    r'cannot|do not|avoid|exactly)\b',
    re.IGNORECASE,
)
WHITESPACE_PATTERN = re.compile(r'\s+')


@dataclass(frozen=True)
class LineChange:
    kind: str
    old_line: str | None
    new_line: str | None
    old_number: int | None
    new_number: int | None
    constraint_removed: bool = False


@dataclass
class DiffSummary:
    added: int = 0
    removed: int = 0
    changed: int = 0
    removed_constraints: int = 0


@dataclass
class DiffResult:
    changes: list[LineChange] = field(default_factory=list)
    summary: DiffSummary = field(default_factory=DiffSummary)


def is_constraint(line: str) -> bool:
    '''Return True when a line carries explicit prompt language.'''
    return bool(CONSTRAINT_PATTERN.search(line))


def canonical(line: str) -> str:
    '''Collapse whitespace so formatting-only edits do not show as changes.'''
    return WHITESPACE_PATTERN.sub(' ', line.strip())


def _old_change(number: int, line: str) -> LineChange:
    return LineChange(
        kind='removed',
        old_line=line,
        new_line=None,
        old_number=number,
        new_number=None,
        constraint_removed=is_constraint(line),
    )


def _new_change(number: int, line: str) -> LineChange:
    return LineChange(
        kind='added',
        old_line=None,
        new_line=line,
        old_number=None,
        new_number=number,
        constraint_removed=False,
    )


def _changed_change(
    old_number: int,
    old_line: str,
    new_number: int,
    new_line: str,
) -> LineChange:
    lost_constraint = is_constraint(old_line) and not is_constraint(new_line)
    return LineChange(
        kind='changed',
        old_line=old_line,
        new_line=new_line,
        old_number=old_number,
        new_number=new_number,
        constraint_removed=lost_constraint,
    )


def diff_lines(old_lines: list[str], new_lines: list[str]) -> list[LineChange]:
    '''Build a line-level change list from two sequences of raw lines.'''
    old_keys = [canonical(line) for line in old_lines]
    new_keys = [canonical(line) for line in new_lines]
    matcher = difflib.SequenceMatcher(a=old_keys, b=new_keys, autojunk=False)
    changes: list[LineChange] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            continue
        old_chunk = old_lines[i1:i2]
        new_chunk = new_lines[j1:j2]
        if tag == 'delete':
            for offset, line in enumerate(old_chunk):
                changes.append(_old_change(i1 + offset + 1, line))
            continue
        if tag == 'insert':
            for offset, line in enumerate(new_chunk):
                changes.append(_new_change(j1 + offset + 1, line))
            continue
        if len(old_chunk) == len(new_chunk):
            for offset, (old_line, new_line) in enumerate(zip(old_chunk, new_chunk)):
                changes.append(
                    _changed_change(
                        i1 + offset + 1,
                        old_line,
                        j1 + offset + 1,
                        new_line,
                    )
                )
            continue
        for offset, line in enumerate(old_chunk):
            changes.append(_old_change(i1 + offset + 1, line))
        for offset, line in enumerate(new_chunk):
            changes.append(_new_change(j1 + offset + 1, line))
    return changes


def summarize(changes: list[LineChange]) -> DiffSummary:
    '''Count changes and removed constraints.'''
    summary = DiffSummary()
    for change in changes:
        if change.kind == 'added':
            summary.added += 1
        elif change.kind == 'removed':
            summary.removed += 1
        elif change.kind == 'changed':
            summary.changed += 1
        if change.constraint_removed:
            summary.removed_constraints += 1
    return summary


def diff_prompt(old_text: str, new_text: str) -> DiffResult:
    '''Diff two prompt documents and summarize removed constraints.'''
    changes = diff_lines(old_text.splitlines(), new_text.splitlines())
    return DiffResult(changes=changes, summary=summarize(changes))


def result_dict(result: DiffResult) -> dict[str, object]:
    '''Convert a result to a JSON-serializable dictionary.'''
    return {
        'summary': asdict(result.summary),
        'changes': [asdict(change) for change in result.changes],
    }


def format_human(result: DiffResult) -> str:
    '''Render a compact review-friendly text report.'''
    output: list[str] = []
    for change in result.changes:
        marker = {'added': '+', 'removed': '-', 'changed': '~'}.get(change.kind, '?')
        flag = ' !' if change.constraint_removed else ''
        if change.kind == 'added':
            output.append(f'{marker} {change.new_number}: {change.new_line}{flag}')
        elif change.kind == 'removed':
            output.append(f'{marker} {change.old_number}: {change.old_line}{flag}')
        else:
            output.append(
                f'{marker} {change.old_number}->{change.new_number}: '
                f'{change.old_line} -> {change.new_line}{flag}'
            )
    summary = result.summary
    output.append(
        'summary: '
        f'+{summary.added} -{summary.removed} ~{summary.changed} '
        f'constraints-removed={summary.removed_constraints}'
    )
    return '\n'.join(output)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='promptdiff',
        description='Compare two prompt revisions and flag removed constraints.',
    )
    parser.add_argument('old', type=Path, help='path to the older prompt')
    parser.add_argument('new', type=Path, help='path to the newer prompt')
    parser.add_argument('--json', action='store_true', help='emit JSON instead of text')
    parser.add_argument(
        '--fail-on-removed-constraint',
        action='store_true',
        help='exit 1 when at least one constraint disappears',
    )
    return parser


def _read_prompt(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        old_text = _read_prompt(args.old)
        new_text = _read_prompt(args.new)
    except OSError as exc:
        print(f'promptdiff: {exc}', file=sys.stderr)
        return 2
    result = diff_prompt(old_text, new_text)
    if args.json:
        print(json.dumps(result_dict(result), indent=2, sort_keys=True))
    else:
        print(format_human(result))
    if args.fail_on_removed_constraint and result.summary.removed_constraints:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
