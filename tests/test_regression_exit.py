"""Regression gates keep report generation separate from process success."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from mutation_diff import STATUSES, main


SCRIPT = Path(__file__).resolve().parents[1] / "mutation_diff.py"


class RegressionExitTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def report(self, filename, records):
        """Each fixture record is (class name, instruction index, status)."""
        root = ET.Element("mutations")
        for class_name, index, status in records:
            node = ET.SubElement(root, "mutation", status=status)
            fields = {
                "sourceFile": class_name.rsplit(".", 1)[-1] + ".java",
                "mutatedClass": class_name,
                "mutatedMethod": "calculate",
                "methodDescription": "()I",
                "lineNumber": "12",
                "mutator": "example.MathMutator",
                "killingTest": "",
            }
            for tag, value in fields.items():
                ET.SubElement(node, tag).text = value
            ET.SubElement(ET.SubElement(node, "indexes"), "index").text = str(index)
            ET.SubElement(ET.SubElement(node, "blocks"), "block").text = "0"
        path = self.root / filename
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
        return path

    def run_cli(self, before, after, *options):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = main([str(before), str(after), *options])
        return result, stdout.getvalue(), stderr.getvalue()

    def test_regression_only_fails_when_opted_in(self):
        before = self.report("before.xml", [("demo.Calculator", 1, "KILLED")])
        after = self.report("after.xml", [("demo.Calculator", 1, "SURVIVED")])

        default_code, default_report, default_errors = self.run_cli(before, after)
        gated_code, gated_report, gated_errors = self.run_cli(
            before, after, "--fail-on-regression",
        )

        self.assertEqual(default_code, 0)
        self.assertEqual(gated_code, 1)
        self.assertTrue(default_report.startswith("# PIT mutation comparison"))
        self.assertIn("Changed from KILLED to another status (1)", gated_report)
        self.assertEqual(default_report, gated_report)
        self.assertEqual(default_errors, "")
        self.assertEqual(gated_errors, "")

    def test_any_non_killed_after_status_counts_as_regression(self):
        before = self.report("before.xml", [("demo.Calculator", 1, "KILLED")])
        for status in STATUSES:
            if status == "KILLED":
                continue
            with self.subTest(status=status):
                after = self.report("after.xml", [("demo.Calculator", 1, status)])
                code, stdout, stderr = self.run_cli(
                    before, after, "--fail-on-regression", "--format", "json",
                )

                self.assertEqual(code, 1)
                self.assertEqual(stderr, "")
                data = json.loads(stdout)
                self.assertEqual(len(data["changes"]["regressed"]), 1)
                change = data["changes"]["regressed"][0]
                self.assertEqual(change["before"]["status"], "KILLED")
                self.assertEqual(change["after"]["status"], status)

    def test_added_removed_and_improving_records_do_not_fail(self):
        before = self.report("before.xml", [
            ("demo.Calculator", 1, "KILLED"),
            ("demo.Calculator", 2, "SURVIVED"),
            ("demo.Calculator", 3, "KILLED"),
        ])
        after = self.report("after.xml", [
            ("demo.Calculator", 2, "KILLED"),
            ("demo.Calculator", 3, "KILLED"),
            ("demo.Calculator", 4, "SURVIVED"),
        ])

        code, stdout, stderr = self.run_cli(
            before, after, "--fail-on-regression", "--format", "json",
        )

        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        changes = json.loads(stdout)["changes"]
        self.assertEqual(changes["regressed"], [])
        self.assertEqual(len(changes["newly_killed"]), 1)
        self.assertEqual(len(changes["added"]), 1)
        self.assertEqual(len(changes["removed"]), 1)

    def test_output_file_is_written_even_when_regression_fails(self):
        before = self.report("before.xml", [("demo.Calculator", 1, "KILLED")])
        after = self.report("after.xml", [("demo.Calculator", 1, "NO_COVERAGE")])
        output = self.root / "nested" / "reports" / "comparison.json"

        code, stdout, stderr = self.run_cli(
            before, after, "--fail-on-regression", "--format", "json",
            "--output", str(output),
        )

        self.assertEqual(code, 1)
        self.assertEqual(stderr, "")
        self.assertIn(str(output), stdout)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["totals"]["before"]["total"], 1)
        self.assertEqual(data["totals"]["after"]["total"], 1)
        self.assertEqual(
            data["changes"]["regressed"][0]["after"]["status"], "NO_COVERAGE",
        )

    def test_class_filter_limits_the_regression_gate(self):
        before = self.report("before.xml", [
            ("demo.Legacy", 1, "KILLED"),
            ("demo.Target", 1, "SURVIVED"),
        ])
        after = self.report("after.xml", [
            ("demo.Legacy", 1, "SURVIVED"),
            ("demo.Target", 1, "KILLED"),
        ])

        code, stdout, stderr = self.run_cli(
            before, after, "--fail-on-regression", "--format", "json",
            "--class", "demo.Target",
        )
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertEqual(json.loads(stdout)["changes"]["regressed"], [])

        code, stdout, stderr = self.run_cli(
            before, after, "--fail-on-regression", "--format", "json",
            "--class", "demo.*", "--status", "killed",
        )
        self.assertEqual(code, 1)
        self.assertEqual(stderr, "")
        changes = json.loads(stdout)["changes"]
        self.assertEqual(len(changes["regressed"]), 1)
        self.assertEqual(changes["added"], [])
        self.assertEqual(changes["removed"], [])

    def test_input_and_output_errors_are_two_without_overwriting_report(self):
        before = self.report("before.xml", [("demo.Calculator", 1, "KILLED")])
        after = self.report("after.xml", [("demo.Calculator", 1, "SURVIVED")])
        malformed = self.root / "malformed.xml"
        malformed.write_text("<mutations>", encoding="utf-8")
        output = self.root / "previous.json"
        original = b'{"previous": true}\n'
        output.write_bytes(original)

        for invalid in (malformed, self.root / "missing.xml"):
            with self.subTest(input=invalid.name):
                code, stdout, stderr = self.run_cli(
                    before, invalid, "--fail-on-regression", "--format", "json",
                    "--output", str(output),
                )
                self.assertEqual(code, 2)
                self.assertEqual(stdout, "")
                self.assertIn(invalid.name, stderr)
                self.assertNotIn("Traceback", stderr)
                self.assertEqual(output.read_bytes(), original)

        blocked = self.root / "a-file-not-a-directory"
        blocked.write_text("occupied", encoding="utf-8")
        code, stdout, stderr = self.run_cli(
            before, after, "--fail-on-regression", "--format", "json",
            "--output", str(blocked / "comparison.json"),
        )
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr)
        self.assertNotIn("Traceback", stderr)
        self.assertEqual(blocked.read_text(encoding="utf-8"), "occupied")

    def test_process_exit_code_matches_json_outcome(self):
        before = self.report("before.xml", [("demo.Calculator", 1, "KILLED")])
        after = self.report("after.xml", [("demo.Calculator", 1, "TIMED_OUT")])
        command = [sys.executable, str(SCRIPT), str(before), str(after), "--format", "json"]

        gated = subprocess.run(
            command + ["--fail-on-regression"], capture_output=True,
            text=True, encoding="utf-8", timeout=10, check=False,
        )
        default = subprocess.run(
            command, capture_output=True, text=True,
            encoding="utf-8", timeout=10, check=False,
        )

        self.assertEqual(gated.returncode, 1)
        self.assertEqual(default.returncode, 0)
        self.assertEqual(gated.stderr, "")
        self.assertEqual(default.stderr, "")
        self.assertEqual(json.loads(gated.stdout), json.loads(default.stdout))
        self.assertEqual(len(json.loads(gated.stdout)["changes"]["regressed"]), 1)


if __name__ == "__main__":
    unittest.main()
