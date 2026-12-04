"""Keep original reports intact when an output path aliases an input."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from mutation_diff import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class OutputSafetyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.before = self.root / "before.xml"
        self.after = self.root / "after.xml"
        for target in (self.before, self.after):
            target.write_bytes((EXAMPLES / target.name).read_bytes())
        self.originals = {path: path.read_bytes() for path in (self.before, self.after)}

    def run_cli(self, output, *, before=None, after=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main([
                str(self.before if before is None else before),
                str(self.after if after is None else after),
                "--format", "json", "--output", str(output),
            ])
        return code, stdout.getvalue(), stderr.getvalue()

    def assert_rejected_without_writes(self, output, **inputs):
        previous_output = output.read_bytes()
        code, stdout, stderr = self.run_cli(output, **inputs)
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("--output must not overwrite input report:", stderr)
        for path, data in self.originals.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertEqual(output.read_bytes(), previous_output)

    def symlink(self, target, link):
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"file symlinks are unavailable: {error}")

    def test_output_cannot_replace_either_input(self):
        for source in (self.before, self.after):
            with self.subTest(source=source.name):
                self.assert_rejected_without_writes(source)

    def test_parent_directory_alias_still_protects_the_input(self):
        nested = self.root / "nested"
        nested.mkdir()
        output = nested / ".." / self.before.name
        self.assert_rejected_without_writes(output)
        self.assertEqual(list(nested.iterdir()), [])

    def test_output_symlink_cannot_replace_either_input(self):
        for source in (self.before, self.after):
            with self.subTest(source=source.name):
                output = self.root / f"output-{source.stem}.json"
                self.symlink(source, output)
                self.assert_rejected_without_writes(output)
                self.assertTrue(output.is_symlink())

    def test_input_symlink_also_protects_the_underlying_file(self):
        alias = self.root / "before-alias.xml"
        self.symlink(self.before, alias)
        self.assert_rejected_without_writes(self.before, before=alias)
        self.assertTrue(alias.is_symlink())

    def test_output_hardlink_cannot_replace_either_input(self):
        for source in (self.before, self.after):
            with self.subTest(source=source.name):
                output = self.root / f"hardlink-{source.stem}.json"
                try:
                    os.link(source, output)
                except (OSError, NotImplementedError) as error:
                    self.skipTest(f"hard links are unavailable: {error}")
                self.assert_rejected_without_writes(output)
                self.assertTrue(output.samefile(source))

    def test_symlink_loops_return_an_input_error_without_writing_reports(self):
        first, second = self.root / "loop-a.xml", self.root / "loop-b.xml"
        self.symlink(second, first)
        self.symlink(first, second)
        existing_output = self.root / "comparison.json"
        existing_output.write_bytes(b"previous report\n")
        cases = (
            (first, {}),
            (existing_output, {"before": first}),
            (existing_output, {"after": first}),
        )
        for output, inputs in cases:
            with self.subTest(output=output.name, inputs=tuple(inputs)):
                code, stdout, stderr = self.run_cli(output, **inputs)
                self.assertEqual(code, 2)
                self.assertEqual(stdout, "")
                self.assertTrue(stderr.startswith("error:"))
                self.assertIn(str(first), stderr)
                self.assertNotIn("Traceback", stderr)
                for path, data in self.originals.items():
                    self.assertEqual(path.read_bytes(), data)
                self.assertEqual(existing_output.read_bytes(), b"previous report\n")
        self.assertTrue(first.is_symlink())
        self.assertTrue(second.is_symlink())

    def test_same_report_can_be_compared_with_itself_using_a_separate_output(self):
        output = self.root / "comparison.json"
        code, stdout, stderr = self.run_cli(output, after=self.before)
        self.assertEqual(code, 0)
        self.assertIn("Report written to", stdout)
        self.assertEqual(stderr, "")
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["totals"]["before"], result["totals"]["after"])
        for name in ("newly_killed", "regressed", "other_changes", "added", "removed"):
            self.assertEqual(result["changes"][name], [])
        for path, data in self.originals.items():
            self.assertEqual(path.read_bytes(), data)

    def test_existing_output_can_be_replaced_when_it_is_not_an_input(self):
        output = self.root / "comparison.json"
        output.write_bytes(b"previous report\n")
        code, stdout, stderr = self.run_cli(output)
        self.assertEqual(code, 0)
        self.assertIn("Report written to", stdout)
        self.assertEqual(stderr, "")
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(len(result["changes"]["newly_killed"]), 1)
        for path, data in self.originals.items():
            self.assertEqual(path.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
