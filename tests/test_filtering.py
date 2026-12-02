"""Filtering keeps both sides of an identity and reports the selected scope."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import unittest

from mutation_diff import Mutation, compare_reports, load_report, main, render_json, render_markdown


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def mutation(index, class_name="demo.Calculator", status="SURVIVED"):
    return Mutation(
        source_file=class_name.rsplit(".", 1)[-1] + ".java",
        mutated_class=class_name,
        mutated_method="calculate",
        method_description="(I)I",
        line_number=10,
        mutator="example.MathMutator",
        indexes=(index,),
        blocks=(0,),
        status=status,
    )


def report(*records):
    return {record.key: record for record in records}


class FilteringTests(unittest.TestCase):
    def test_class_patterns_are_case_sensitive_and_multiple_patterns_form_a_union(self):
        before = report(
            mutation(1, "demo.Calculator"),
            mutation(2, "demo.Service"),
            mutation(3, "other.Helper"),
            mutation(4, "Demo.Calculator"),
        )
        after = {key: replace(record, status="KILLED") for key, record in before.items()}
        original_before, original_after = before.copy(), after.copy()

        comparison = compare_reports(
            before, after, class_patterns=("demo.*", "other.Helper", "demo.Calculator"),
        )

        self.assertEqual({record.mutated_class for record in comparison.before.values()}, {
            "demo.Calculator", "demo.Service", "other.Helper",
        })
        self.assertEqual(len(comparison.newly_killed), 3)
        self.assertFalse(comparison.added)
        self.assertFalse(comparison.removed)
        self.assertEqual(before, original_before)
        self.assertEqual(after, original_after)

    def test_a_status_match_on_either_side_preserves_the_original_transition(self):
        before = report(
            mutation(1, status="SURVIVED"),
            mutation(2, status="KILLED"),
            mutation(3, status="NO_COVERAGE"),
        )
        after = report(
            mutation(1, status="KILLED"),
            mutation(2, status="SURVIVED"),
            mutation(3, status="TIMED_OUT"),
        )

        comparison = compare_reports(before, after, statuses=("KILLED",))

        self.assertEqual(len(comparison.before), 2)
        self.assertEqual(len(comparison.after), 2)
        self.assertEqual(len(comparison.newly_killed), 1)
        self.assertEqual(len(comparison.regressed), 1)
        self.assertFalse(comparison.added)
        self.assertFalse(comparison.removed)
        self.assertEqual(comparison.newly_killed[0][0].status, "SURVIVED")
        self.assertEqual(comparison.regressed[0][1].status, "SURVIVED")

    def test_class_and_status_filters_intersect_while_status_choices_form_a_union(self):
        before = report(
            mutation(1, status="SURVIVED"),
            mutation(2, status="NO_COVERAGE"),
            mutation(3, status="TIMED_OUT"),
            mutation(4, "other.Calculator", status="KILLED"),
        )
        after = report(
            mutation(1, status="KILLED"),
            mutation(2, status="TIMED_OUT"),
            mutation(3, status="TIMED_OUT"),
            mutation(4, "other.Calculator", status="SURVIVED"),
        )

        comparison = compare_reports(
            before, after, class_patterns=("demo.*",), statuses=("KILLED", "NO_COVERAGE", "KILLED"),
        )
        exported = json.loads(render_json(comparison))

        self.assertEqual(exported["totals"]["before"]["total"], 2)
        self.assertEqual(exported["totals"]["after"]["total"], 2)
        self.assertEqual(exported["totals"]["before"]["statuses"]["SURVIVED"], 1)
        self.assertEqual(exported["totals"]["before"]["statuses"]["NO_COVERAGE"], 1)
        self.assertEqual(len(exported["changes"]["newly_killed"]), 1)
        self.assertEqual(len(exported["changes"]["other_changes"]), 1)
        self.assertFalse(exported["changes"]["regressed"])

    def test_genuinely_added_and_removed_records_remain_separate_after_filtering(self):
        before = report(mutation(1, status="KILLED"), mutation(2, status="NO_COVERAGE"))
        after = report(mutation(3, status="KILLED"), mutation(4))

        comparison = compare_reports(before, after, statuses=("KILLED",))

        self.assertEqual([record.indexes for record in comparison.added], [(3,)])
        self.assertEqual([record.indexes for record in comparison.removed], [(1,)])
        self.assertFalse(comparison.newly_killed)
        self.assertFalse(comparison.regressed)

    def test_empty_selection_is_a_valid_report_with_explicit_filter_metadata(self):
        records = report(mutation(1))

        comparison = compare_reports(
            records, records, class_patterns=("missing.*",), statuses=("SURVIVED",),
        )
        exported = json.loads(render_json(comparison))

        self.assertEqual(exported["filters"], {
            "class_patterns": ["missing.*"], "statuses": ["SURVIVED"],
        })
        self.assertEqual(exported["totals"]["before"]["total"], 0)
        self.assertEqual(exported["totals"]["after"]["total"], 0)
        self.assertTrue(all(not values for values in exported["changes"].values()))
        markdown = render_markdown(comparison)
        self.assertIn("filter", markdown.lower())
        self.assertIn("missing.*", markdown)

    def test_no_filters_preserve_the_previous_examples_in_both_formats(self):
        before = load_report(EXAMPLES / "before.xml")
        after = load_report(EXAMPLES / "after.xml")

        comparison = compare_reports(before, after)
        exported = json.loads(render_json(comparison))

        self.assertNotIn("filters", exported)
        self.assertEqual(exported, json.loads((EXAMPLES / "comparison.json").read_text(encoding="utf-8")))
        self.assertEqual(
            render_markdown(comparison).strip(),
            (EXAMPLES / "comparison.md").read_text(encoding="utf-8").strip(),
        )

    def test_public_api_rejects_unknown_or_noncanonical_status_filters(self):
        records = report(mutation(1))
        for status in ("UNKNOWN", "killed"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                compare_reports(records, records, statuses=(status,))

    def test_cli_accepts_repeated_filters_and_normalizes_status_case(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = main([
                str(EXAMPLES / "before.xml"), str(EXAMPLES / "after.xml"),
                "--class", "demo.*", "--class", "other.*",
                "--status", "killed", "--status", "no_coverage", "--format", "json",
            ])

        self.assertEqual(result, 0)
        self.assertEqual(stderr.getvalue(), "")
        exported = json.loads(stdout.getvalue())
        self.assertEqual(exported["filters"], {
            "class_patterns": ["demo.*", "other.*"], "statuses": ["KILLED", "NO_COVERAGE"],
        })
        self.assertEqual(exported["totals"]["before"]["total"], 2)
        self.assertEqual(exported["totals"]["after"]["total"], 2)
        self.assertEqual(len(exported["changes"]["newly_killed"]), 1)


if __name__ == "__main__":
    unittest.main()
