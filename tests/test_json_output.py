"""JSON export behavior and compatibility with the existing Markdown CLI."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from mutation_diff import (
    STATUSES, Mutation, compare_reports, load_report, main,
    render_json, render_markdown,
)


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CHANGE_NAMES = {
    "newly_killed", "regressed", "still_survived", "other_changes",
    "added", "removed",
}


def mutation(index, status="SURVIVED", *, killing_test="", indexes=None, blocks=(0,)):
    return Mutation(
        source_file="Calculator.java",
        mutated_class="demo.Calculator",
        mutated_method="add",
        method_description="(II)I",
        line_number=12,
        mutator="example.MathMutator",
        indexes=indexes if indexes is not None else (index,),
        blocks=blocks,
        status=status,
        killing_test=killing_test,
    )


def report(*records):
    return {record.key: record for record in records}


class JsonOutputTests(unittest.TestCase):
    def test_totals_and_each_change_category_keep_their_meaning(self):
        before = report(
            mutation(1), mutation(2, "KILLED"), mutation(3),
            mutation(4, "NO_COVERAGE"), mutation(5),
        )
        after = report(
            mutation(1, "KILLED"), mutation(2), mutation(3),
            mutation(4, "TIMED_OUT"), mutation(6, "KILLED"),
        )

        exported = json.loads(render_json(compare_reports(before, after)))

        self.assertEqual(exported["schema_version"], 1)
        self.assertEqual(set(exported["changes"]), CHANGE_NAMES)
        self.assertEqual(exported["totals"]["before"]["total"], 5)
        self.assertEqual(exported["totals"]["after"]["total"], 5)
        self.assertEqual(exported["totals"]["before"]["statuses"], {
            status: {"KILLED": 1, "SURVIVED": 3, "NO_COVERAGE": 1}.get(status, 0)
            for status in STATUSES
        })
        self.assertEqual(exported["totals"]["after"]["statuses"], {
            status: {"KILLED": 2, "SURVIVED": 2, "TIMED_OUT": 1}.get(status, 0)
            for status in STATUSES
        })
        for category, index, old_status, new_status in (
            ("newly_killed", 1, "SURVIVED", "KILLED"),
            ("regressed", 2, "KILLED", "SURVIVED"),
            ("still_survived", 3, "SURVIVED", "SURVIVED"),
            ("other_changes", 4, "NO_COVERAGE", "TIMED_OUT"),
        ):
            with self.subTest(category=category):
                self.assertEqual(len(exported["changes"][category]), 1)
                pair = exported["changes"][category][0]
                self.assertEqual(pair["before"]["indexes"], [index])
                self.assertEqual(pair["after"]["indexes"], [index])
                self.assertEqual(pair["before"]["status"], old_status)
                self.assertEqual(pair["after"]["status"], new_status)
        self.assertEqual(exported["changes"]["added"][0]["indexes"], [6])
        self.assertEqual(exported["changes"]["removed"][0]["indexes"], [5])
        # An added KILLED record must remain outside the matching newly-killed pair.
        self.assertEqual(len(exported["changes"]["newly_killed"]), 1)

    def test_text_round_trips_without_markdown_escaping_and_tuples_become_arrays(self):
        text = "边界|<case>\nnext"
        before = report(mutation(3, indexes=(3, 7), blocks=(1, 4)))
        after = report(mutation(
            3, "KILLED", killing_test=text, indexes=(3, 7), blocks=(1, 4),
        ))

        raw = render_json(compare_reports(before, after))
        record = json.loads(raw)["changes"]["newly_killed"][0]["after"]

        self.assertEqual(record["killing_test"], text)
        self.assertIn("边界", raw)
        self.assertNotIn("&lt;", raw)
        self.assertEqual(record["indexes"], [3, 7])
        self.assertEqual(record["blocks"], [1, 4])
        self.assertEqual(record["line_number"], 12)
        self.assertEqual(record["method_description"], "(II)I")
        self.assertEqual(record["source_file"], "Calculator.java")

    def test_output_is_deterministic_when_input_record_order_changes(self):
        before_records = [mutation(7), mutation(1), mutation(4)]
        after_records = [mutation(index, "KILLED") for index in (4, 7, 1)]

        first = render_json(compare_reports(report(*before_records), report(*after_records)))
        second = render_json(compare_reports(
            report(*reversed(before_records)), report(*reversed(after_records)),
        ))

        self.assertEqual(first, second)
        pairs = json.loads(first)["changes"]["newly_killed"]
        self.assertEqual([pair["after"]["indexes"] for pair in pairs], [[1], [4], [7]])

    def test_empty_reports_produce_zero_counts_and_empty_change_lists(self):
        exported = json.loads(render_json(compare_reports({}, {})))

        for side in ("before", "after"):
            self.assertEqual(exported["totals"][side]["total"], 0)
            self.assertEqual(exported["totals"][side]["statuses"], dict.fromkeys(STATUSES, 0))
        self.assertEqual(exported["changes"], dict.fromkeys(CHANGE_NAMES, []))

    def test_cli_stdout_is_parseable_json_and_default_stays_markdown(self):
        before, after = EXAMPLES / "before.xml", EXAMPLES / "after.xml"
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = main([str(before), str(after), "--format", "json"])

        self.assertEqual(result, 0)
        self.assertEqual(stderr.getvalue(), "")
        exported = json.loads(stdout.getvalue())
        self.assertEqual(exported["totals"]["before"]["total"], 3)
        self.assertEqual(exported["totals"]["after"]["total"], 3)
        self.assertEqual(len(exported["changes"]["newly_killed"]), 1)

        stdout = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
            result = main([str(before), str(after)])
        expected = render_markdown(compare_reports(load_report(before), load_report(after)))
        self.assertEqual(result, 0)
        self.assertEqual(stdout.getvalue(), expected + "\n")

    def test_cli_writes_utf8_nested_output_and_bad_input_preserves_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = EXAMPLES / "before.xml"
            after = root / "after.xml"
            fixture = ET.parse(EXAMPLES / "after.xml")
            fixture.getroot().find("mutation/killingTest").text = "边界测试|<case>"
            fixture.write(after, encoding="utf-8", xml_declaration=True)
            output = root / "nested" / "reports" / "comparison.json"
            args = [str(before), str(after), "--format", "json", "--output", str(output)]
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = main(args)

            self.assertEqual(result, 0)
            previous = output.read_bytes()
            exported = json.loads(previous.decode("utf-8"))
            self.assertEqual(
                exported["changes"]["newly_killed"][0]["after"]["killing_test"],
                "边界测试|<case>",
            )
            self.assertIn("边界测试".encode("utf-8"), previous)

            after.write_text("<mutations>", encoding="utf-8")
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = main(args)
            self.assertEqual(result, 2)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn(after.name, stderr.getvalue())
            self.assertNotIn("Traceback", stderr.getvalue())
            self.assertEqual(output.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
