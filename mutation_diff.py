"""Compare two PIT XML reports made from the same source and PIT configuration."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from fnmatch import fnmatchcase
import json
from pathlib import Path
import sys
from typing import BinaryIO, Iterator, TypeAlias
import xml.etree.ElementTree as ET


__version__ = "0.1.1"

STATUSES = (
    "KILLED", "SURVIVED", "NO_COVERAGE", "TIMED_OUT", "NON_VIABLE",
    "MEMORY_ERROR", "RUN_ERROR", "STARTED", "NOT_STARTED", "EQUIVALENT",
)
MutationKey: TypeAlias = tuple[str, str, str, str, int, str, tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Mutation:
    source_file: str
    mutated_class: str
    mutated_method: str
    method_description: str
    line_number: int
    mutator: str
    indexes: tuple[int, ...]
    blocks: tuple[int, ...]
    status: str
    killing_test: str = ""

    @property
    def key(self) -> MutationKey:
        return (
            self.source_file, self.mutated_class, self.mutated_method,
            self.method_description, self.line_number, self.mutator,
            self.indexes, self.blocks,
        )


Report: TypeAlias = dict[MutationKey, Mutation]
Change: TypeAlias = tuple[Mutation, Mutation]


@dataclass(frozen=True)
class Comparison:
    before: Report
    after: Report
    newly_killed: tuple[Change, ...]
    regressed: tuple[Change, ...]
    still_survived: tuple[Change, ...]
    other_changes: tuple[Change, ...]
    added: tuple[Mutation, ...]
    removed: tuple[Mutation, ...]
    class_patterns: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()


def _iter_mutation_elements(stream: BinaryIO) -> Iterator[ET.Element]:
    """Yield complete root-level records, releasing parsed XML as we go."""
    stack: list[ET.Element] = []
    for event, element in ET.iterparse(stream, events=("start", "end")):
        if event == "start":
            element.tag = element.tag.rsplit("}", 1)[-1]
            stack.append(element)
            if len(stack) == 1 and element.tag != "mutations":
                raise ValueError("expected a <mutations> root element")
            continue

        direct_mutation = len(stack) == 2 and element.tag == "mutation"
        if direct_mutation:
            yield element
        # Fields must remain intact until their entire direct mutation is read.
        # Other subtrees are ignored by the format and can be released sooner.
        inside_mutation = len(stack) >= 2 and stack[1].tag == "mutation"
        if direct_mutation or not inside_mutation:
            if len(stack) > 1:
                stack[-2].remove(element)
            element.clear()
        stack.pop()


def load_report(path: str | Path) -> Report:
    """Load a PIT report; reject malformed records and duplicate identities."""
    path = Path(path)
    try:
        report: Report = {}
        with path.open("rb") as stream:
            for number, element in enumerate(_iter_mutation_elements(stream), start=1):
                def required(name: str) -> str:
                    value = (element.findtext(name) or "").strip()
                    if not value:
                        raise ValueError(f"mutation {number}: missing <{name}>")
                    return value

                status = element.get("status", "").strip()
                if status not in STATUSES:
                    raise ValueError(f"mutation {number}: unknown status {status!r}")
                index_values = element.findall("indexes/index")
                if not index_values:
                    index_values = element.findall("index")
                if not index_values:
                    raise ValueError(f"mutation {number}: missing mutation index")
                try:
                    indexes = tuple(int(value.text or "") for value in index_values)
                    blocks = tuple(int(value.text or "") for value in element.findall("blocks/block"))
                    line_number = int(required("lineNumber"))
                except ValueError as error:
                    raise ValueError(f"mutation {number}: invalid line number, index or block: {error}") from error
                mutation = Mutation(
                    source_file=required("sourceFile"),
                    mutated_class=required("mutatedClass"),
                    mutated_method=required("mutatedMethod"),
                    method_description=required("methodDescription"),
                    line_number=line_number,
                    mutator=required("mutator"),
                    indexes=indexes,
                    blocks=blocks,
                    status=status,
                    killing_test=(element.findtext("killingTest") or "").strip(),
                )
                if mutation.key in report:
                    raise ValueError(f"mutation {number}: duplicate identity at {mutation.mutated_class}:{line_number}")
                report[mutation.key] = mutation
        return report
    except (ET.ParseError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error


def compare_reports(
    before: Report, after: Report, *,
    class_patterns: tuple[str, ...] = (), statuses: tuple[str, ...] = (),
) -> Comparison:
    """Select whole identities, then compare their before/after states."""
    class_patterns = tuple(dict.fromkeys(class_patterns))
    statuses = tuple(dict.fromkeys(statuses))
    if any(not isinstance(pattern, str) or not pattern.strip() for pattern in class_patterns):
        raise ValueError("class patterns must not be blank")
    unknown = [status for status in statuses if status not in STATUSES]
    if unknown:
        raise ValueError(f"unknown status filter: {unknown[0]!r}")
    if class_patterns or statuses:
        selected = set()
        for key in before.keys() | after.keys():
            record = after.get(key) or before[key]
            if class_patterns and not any(fnmatchcase(record.mutated_class, pattern)
                                          for pattern in class_patterns):
                continue
            if statuses and not any(record is not None and record.status in statuses
                                    for record in (before.get(key), after.get(key))):
                continue
            selected.add(key)
        # Retain both sides of a selected identity: filtering each report by
        # status independently would turn real transitions into added/removed.
        before = {key: before[key] for key in sorted(selected & before.keys())}
        after = {key: after[key] for key in sorted(selected & after.keys())}
    newly_killed, regressed, still_survived, other_changes = [], [], [], []
    for key in sorted(before.keys() & after.keys()):
        old, new = before[key], after[key]
        pair = (old, new)
        if old.status != "KILLED" and new.status == "KILLED":
            newly_killed.append(pair)
        elif old.status == "KILLED" and new.status != "KILLED":
            regressed.append(pair)
        elif old.status == new.status == "SURVIVED":
            still_survived.append(pair)
        elif old.status != new.status:
            other_changes.append(pair)
    return Comparison(
        before=before, after=after,
        newly_killed=tuple(newly_killed), regressed=tuple(regressed),
        still_survived=tuple(still_survived), other_changes=tuple(other_changes),
        added=tuple(after[key] for key in sorted(after.keys() - before.keys())),
        removed=tuple(before[key] for key in sorted(before.keys() - after.keys())),
        class_patterns=class_patterns, statuses=statuses,
    )


def _cell(value: object) -> str:
    """Escape report data for Markdown tables, including HTML-like names."""
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("|", "&#124;")
            .replace("\r\n", " ").replace("\r", " ").replace("\n", " "))


def render_markdown(comparison: Comparison) -> str:
    """Build a deterministic Markdown report without inventing a mutation score."""
    old_counts = Counter(m.status for m in comparison.before.values())
    new_counts = Counter(m.status for m in comparison.after.values())
    lines = [
        "# PIT mutation comparison", "",
        "Compare reports from the same source, PIT version and mutation configuration.",
        "Added and removed identities are listed separately; they are not proof of better or worse tests.", "",
    ]
    if comparison.class_patterns or comparison.statuses:
        lines.extend([
            "## Filter scope", "",
            "Totals and changes below cover only the selected identities.",
        ])
        if comparison.class_patterns:
            patterns = ", ".join(_cell(pattern).replace("`", "&#96;")
                                 for pattern in comparison.class_patterns)
            lines.append(f"- Class patterns (case-sensitive glob, OR): {patterns}")
        if comparison.statuses:
            lines.append("- Statuses (match either report, OR): " + ", ".join(comparison.statuses))
        lines.extend(["Both sides of each selected identity are retained.", ""])
    lines.extend(["## Status totals", "", "| Status | Before | After |", "| --- | ---: | ---: |"])
    for status in STATUSES:
        if old_counts[status] or new_counts[status]:
            lines.append(f"| {status} | {old_counts[status]} | {new_counts[status]} |")
    lines.extend([f"| TOTAL | {len(comparison.before)} | {len(comparison.after)} |", ""])

    sections = (
        ("Newly killed (matching identities)", comparison.newly_killed),
        ("Changed from KILLED to another status", comparison.regressed),
        ("Still SURVIVED", comparison.still_survived),
        ("Other status changes", comparison.other_changes),
        ("Added identities", tuple((None, m) for m in comparison.added)),
        ("Removed identities", tuple((m, None) for m in comparison.removed)),
    )
    for title, pairs in sections:
        lines.extend([f"## {title} ({len(pairs)})", ""])
        if not pairs:
            lines.extend(["None.", ""])
            continue
        lines.extend([
            "| Location | Method | Mutator | Indexes / blocks | Before | After | Killing test (after) |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ])
        for old, new in pairs:
            mutation = new if new is not None else old
            fields = (
                f"{mutation.mutated_class} ({mutation.source_file}:{mutation.line_number})",
                mutation.mutated_method + mutation.method_description,
                mutation.mutator,
                f"{','.join(map(str, mutation.indexes))} / {','.join(map(str, mutation.blocks)) or '-'}",
                old.status if old else "-", new.status if new else "-",
                new.killing_test if new else "-",
            )
            lines.append("| " + " | ".join(_cell(field) for field in fields) + " |")
        lines.append("")
    return "\n".join(lines)


def render_json(comparison: Comparison) -> str:
    """Serialize comparison data for scripts without Markdown escaping."""
    def totals(report: Report) -> dict:
        counts = Counter(mutation.status for mutation in report.values())
        return {
            "total": len(report),
            "statuses": {status: counts[status] for status in STATUSES},
        }

    def pairs(changes: tuple[Change, ...]) -> list[dict]:
        return [{"before": asdict(old), "after": asdict(new)} for old, new in changes]

    result = {
        "schema_version": 1,
        "totals": {
            "before": totals(comparison.before),
            "after": totals(comparison.after),
        },
        "changes": {
            "newly_killed": pairs(comparison.newly_killed),
            "regressed": pairs(comparison.regressed),
            "still_survived": pairs(comparison.still_survived),
            "other_changes": pairs(comparison.other_changes),
            "added": [asdict(mutation) for mutation in comparison.added],
            "removed": [asdict(mutation) for mutation in comparison.removed],
        },
    }
    if comparison.class_patterns or comparison.statuses:
        result["filters"] = {
            "class_patterns": list(comparison.class_patterns),
            "statuses": list(comparison.statuses),
        }
    return json.dumps(result, ensure_ascii=False, indent=2)


def _check_output_path(output: Path | None, before: Path, after: Path) -> None:
    """Reject output paths that would replace either original XML report."""
    if output is None:
        return
    try:
        resolved_output = output.resolve()
        resolved_sources = tuple((source, source.resolve()) for source in (before, after))
    except RuntimeError as error:
        # Python 3.10-3.12 raise RuntimeError for symlink loops in resolve();
        # report this path error consistently with ordinary filesystem errors.
        raise ValueError(f"cannot resolve report path: {error}") from error
    for source, resolved_source in resolved_sources:
        if (resolved_output == resolved_source
                or (output.exists() and source.exists() and output.samefile(source))):
            raise ValueError(f"--output must not overwrite input report: {source}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mutation-diff", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("before", type=Path, help="PIT XML report before changing tests")
    parser.add_argument("after", type=Path, help="PIT XML report after changing tests")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown",
                        help="report format (default: markdown)")
    parser.add_argument("--class", dest="class_patterns", action="append", default=[],
                        metavar="PATTERN", help="include class glob; repeat to match any pattern")
    parser.add_argument("--status", action="append", default=[], type=str.upper, choices=STATUSES,
                        help="include identities with this status in either report; repeatable")
    parser.add_argument("--fail-on-regression", action="store_true",
                        help="exit 1 if selected matching identities change from KILLED to another status")
    parser.add_argument("--output", type=Path, help="write the UTF-8 report to this file")
    args = parser.parse_args(argv)
    try:
        _check_output_path(args.output, args.before, args.after)
        comparison = compare_reports(
            load_report(args.before), load_report(args.after),
            class_patterns=tuple(args.class_patterns), statuses=tuple(args.status),
        )
        report_text = render_json(comparison) if args.format == "json" else render_markdown(comparison)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(report_text, encoding="utf-8")
            print(f"Report written to {args.output}")
        else:
            print(report_text)
        return 1 if args.fail_on_regression and comparison.regressed else 0
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
