"""Regression checks against reports produced by the runnable Java/PIT example."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import unittest

from mutation_diff import compare_reports, load_report, main, render_json, render_markdown


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "java-pit"
RECORDED = PROJECT / "recorded"
SOURCE = PROJECT / "src" / "main" / "java" / "demo" / "ShippingCalculator.java"


class RealPitReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = load_report(RECORDED / "before.xml")
        cls.after = load_report(RECORDED / "after.xml")
        cls.comparison = compare_reports(cls.before, cls.after)

    def test_real_xml_preserves_method_descriptor_and_bytecode_locations(self):
        self.assertEqual(len(self.before), 6)
        self.assertEqual(len(self.after), 6)
        self.assertEqual({record.method_description for record in self.before.values()}, {"(IZ)I"})
        boundaries = [record for record in self.before.values()
                      if record.mutator.endswith(".ConditionalsBoundaryMutator")]
        self.assertEqual({(record.indexes, record.blocks) for record in boundaries}, {
            ((4,), (0,)), ((17,), (3,)),
        })
        self.assertTrue(all(record.killing_test.startswith("demo.ShippingCalculatorTest.[engine:")
                            for record in self.after.values()))

    def test_added_boundary_tests_kill_matching_identities_without_inventing_new_ones(self):
        self.assertEqual(self.before.keys(), self.after.keys())
        self.assertEqual(Counter(record.status for record in self.before.values()), {
            "KILLED": 4, "SURVIVED": 2,
        })
        self.assertEqual(Counter(record.status for record in self.after.values()), {"KILLED": 6})
        self.assertEqual(len(self.comparison.newly_killed), 2)
        source_lines = SOURCE.read_text(encoding="utf-8").splitlines()
        changed_conditions = set()
        for old, new in self.comparison.newly_killed:
            self.assertEqual(old.key, new.key)
            self.assertTrue(old.mutator.endswith(".ConditionalsBoundaryMutator"))
            self.assertEqual((old.status, new.status), ("SURVIVED", "KILLED"))
            changed_conditions.add(source_lines[old.line_number - 1].strip())
        self.assertEqual(changed_conditions, {
            "if (subtotalCents < 0) {", "if (subtotalCents >= 10000) {",
        })
        for category in ("regressed", "still_survived", "other_changes", "added", "removed"):
            with self.subTest(category=category):
                self.assertFalse(getattr(self.comparison, category))

    def test_json_cli_gate_and_killed_filter_preserve_both_sides(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = main([
                str(RECORDED / "before.xml"), str(RECORDED / "after.xml"),
                "--format", "json", "--status", "killed", "--fail-on-regression",
            ])

        self.assertEqual(result, 0)
        self.assertEqual(stderr.getvalue(), "")
        exported = json.loads(stdout.getvalue())
        self.assertEqual(exported["totals"]["before"]["total"], 6)
        self.assertEqual(exported["totals"]["before"]["statuses"]["SURVIVED"], 2)
        self.assertEqual(exported["totals"]["after"]["total"], 6)
        self.assertEqual(len(exported["changes"]["newly_killed"]), 2)
        self.assertFalse(exported["changes"]["added"])
        self.assertFalse(exported["changes"]["removed"])

    def test_unknown_class_yields_an_empty_successful_report(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = main([
                str(RECORDED / "before.xml"), str(RECORDED / "after.xml"),
                "--class", "missing.*", "--format", "json", "--fail-on-regression",
            ])

        self.assertEqual(result, 0)
        self.assertEqual(stderr.getvalue(), "")
        exported = json.loads(stdout.getvalue())
        self.assertEqual(exported["totals"]["before"]["total"], 0)
        self.assertEqual(exported["totals"]["after"]["total"], 0)
        self.assertTrue(all(not records for records in exported["changes"].values()))

    def test_recorded_outputs_agree_with_the_real_xml_comparison(self):
        expected_json = json.loads((RECORDED / "comparison.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(render_json(self.comparison)), expected_json)
        self.assertEqual(
            render_markdown(self.comparison).strip(),
            (RECORDED / "comparison.md").read_text(encoding="utf-8").strip(),
        )

    def test_manifest_binds_recorded_reports_to_the_shared_production_source(self):
        manifest = json.loads((RECORDED / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["production_source_sha256"],
                         hashlib.sha256(SOURCE.read_bytes()).hexdigest())
        self.assertRegex(manifest["production_class_sha256"], r"\A[0-9a-f]{64}\Z")
        for side, count in (("before", 1), ("after", 7)):
            with self.subTest(side=side):
                report_bytes = (RECORDED / f"{side}.xml").read_bytes()
                self.assertEqual(manifest["runs"][side]["report_sha256"],
                                 hashlib.sha256(report_bytes).hexdigest())
                self.assertEqual(manifest["runs"][side]["tests"], count)
                self.assertEqual(manifest["runs"][side]["total"], 6)


if __name__ == "__main__":
    unittest.main()
