"""Behavior checks for comparing PIT reports. Run with unittest discovery."""

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from mutation_diff import compare_reports, load_report, main, render_markdown


class MutationDiffTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def report(self, name, records, *, legacy=False, namespace=False):
        """Write small, realistic fixtures without sharing production parsing code."""
        root = ET.Element("mutations")
        if namespace:
            root.set("xmlns", "urn:pit-example")
        for record in records:
            status = record.get("status", "SURVIVED")
            mutation = ET.SubElement(root, "mutation", status=status)
            fields = {
                "sourceFile": "Calculator.java",
                "mutatedClass": "example.Calculator",
                "mutatedMethod": "add",
                "methodDescription": "(II)I",
                "lineNumber": "12",
                "mutator": "org.pitest.mutationtest.engine.gregor.mutators.MathMutator",
                "killingTest": record.get("test", ""),
            }
            for tag, value in fields.items():
                ET.SubElement(mutation, tag).text = value
            index_parent = mutation if legacy else ET.SubElement(mutation, "indexes")
            ET.SubElement(index_parent, "index").text = str(record.get("index", 1))
            blocks = ET.SubElement(mutation, "blocks")
            ET.SubElement(blocks, "block").text = "0"
        path = self.root / name
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
        return path

    def test_status_and_killing_test_do_not_change_identity(self):
        before = load_report(self.report("before.xml", [{"status": "SURVIVED"}]))
        after = load_report(self.report("after.xml", [{"status": "KILLED", "test": "CalculatorTest.add"}]))

        comparison = compare_reports(before, after)

        self.assertEqual(before.keys(), after.keys())
        self.assertEqual(len(comparison.newly_killed), 1)
        self.assertFalse(comparison.added)
        self.assertFalse(comparison.removed)

    def test_two_mutations_on_one_line_remain_distinct(self):
        path = self.report("two.xml", [{"index": 3}, {"index": 4}])

        report = load_report(path)

        self.assertEqual(len(report), 2)
        self.assertEqual({mutation.indexes for mutation in report.values()}, {(3,), (4,)})

    def test_added_killed_mutation_is_not_a_newly_killed_match(self):
        before = load_report(self.report("before.xml", [{"index": 1}]))
        after = load_report(self.report("after.xml", [
            {"index": 1}, {"index": 2, "status": "KILLED"},
        ]))

        comparison = compare_reports(before, after)

        self.assertFalse(comparison.newly_killed)
        self.assertEqual(len(comparison.added), 1)
        self.assertEqual(comparison.added[0].status, "KILLED")

    def test_regression_other_change_and_removal_are_separate(self):
        before = load_report(self.report("before.xml", [
            {"index": 1, "status": "KILLED"},
            {"index": 2, "status": "NO_COVERAGE"},
            {"index": 3},
        ]))
        after = load_report(self.report("after.xml", [
            {"index": 1, "status": "SURVIVED"},
            {"index": 2, "status": "TIMED_OUT"},
        ]))

        comparison = compare_reports(before, after)

        self.assertEqual(len(comparison.regressed), 1)
        self.assertEqual(len(comparison.other_changes), 1)
        self.assertEqual(len(comparison.removed), 1)
        self.assertFalse(comparison.still_survived)
        self.assertFalse(comparison.newly_killed)

    def test_same_report_has_no_changes_and_retains_survivors(self):
        report = load_report(self.report("same.xml", [
            {"index": 1, "status": "KILLED"}, {"index": 2},
        ]))

        comparison = compare_reports(report, report)

        self.assertEqual(len(comparison.still_survived), 1)
        for changes in (comparison.newly_killed, comparison.regressed,
                        comparison.other_changes, comparison.added, comparison.removed):
            self.assertFalse(changes)

    def test_malformed_xml_error_identifies_input_file(self):
        path = self.root / "broken.xml"
        path.write_text("<mutations><mutation>", encoding="utf-8")

        with self.assertRaises(ValueError) as raised:
            load_report(path)

        self.assertIn(path.name, str(raised.exception))

    def test_duplicate_identity_is_rejected_instead_of_overwritten(self):
        path = self.report("duplicate.xml", [
            {"index": 1}, {"index": 1, "status": "KILLED", "test": "new.test"},
        ])

        with self.assertRaises(ValueError) as raised:
            load_report(path)

        self.assertIn(path.name, str(raised.exception))

    def test_namespaced_and_legacy_index_reports_match(self):
        before = load_report(self.report("legacy.xml", [{"index": 7}], legacy=True))
        after = load_report(self.report("namespace.xml", [
            {"index": 7, "status": "KILLED"},
        ], namespace=True))

        comparison = compare_reports(before, after)

        self.assertEqual(len(comparison.newly_killed), 1)
        self.assertFalse(comparison.added)

    def test_cli_creates_parent_directories_for_output(self):
        before = self.report("before.xml", [{"status": "SURVIVED"}])
        after = self.report("after.xml", [{"status": "KILLED"}])
        output = self.root / "nested" / "reports" / "comparison.md"
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = main([str(before), str(after), "--output", str(output)])

        self.assertEqual(result, 0)
        self.assertTrue(output.is_file())
        self.assertIn("KILLED", output.read_text(encoding="utf-8"))

    def test_cli_invalid_input_returns_two_without_traceback(self):
        invalid = self.root / "invalid.xml"
        invalid.write_text("<mutations>", encoding="utf-8")
        valid = self.report("valid.xml", [])
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            result = main([str(invalid), str(valid)])

        self.assertEqual(result, 2)
        self.assertIn(invalid.name, stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_markdown_escapes_table_and_html_characters(self):
        before = load_report(self.report("before.xml", [{"status": "SURVIVED"}]))
        after = load_report(self.report("after.xml", [{
            "status": "KILLED", "test": "suite|<bad>\nnext",
        }]))

        markdown = render_markdown(compare_reports(before, after))

        self.assertNotIn("suite|<bad>", markdown)
        self.assertNotIn("<bad>", markdown)
        self.assertIn("next", markdown)
        self.assertIn("&lt;bad&gt;", markdown)

    def test_empty_reports_are_valid(self):
        report = load_report(self.report("empty.xml", []))

        comparison = compare_reports(report, report)

        self.assertEqual(report, {})
        self.assertFalse(comparison.added)
        self.assertFalse(comparison.removed)
        self.assertIsInstance(render_markdown(comparison), str)


if __name__ == "__main__":
    unittest.main()
