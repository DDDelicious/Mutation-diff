"""Keep XML format validation intact while records are read incrementally."""

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from mutation_diff import load_report, main


class StreamingReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def mutation(self, parent, index, *, indexes=None, blocks=(0,), test=""):
        node = ET.SubElement(parent, "mutation", status="KILLED" if test else "SURVIVED")
        fields = {
            "sourceFile": "Calculator.java",
            "mutatedClass": "demo.Calculator",
            "mutatedMethod": "calculate",
            "methodDescription": "(I)I",
            "lineNumber": "12",
            "mutator": "example.MathMutator",
            "killingTest": test,
        }
        for tag, value in fields.items():
            ET.SubElement(node, tag).text = value
        index_parent = ET.SubElement(node, "indexes")
        for value in (index,) if indexes is None else indexes:
            ET.SubElement(index_parent, "index").text = str(value)
        block_parent = ET.SubElement(node, "blocks")
        for value in blocks:
            ET.SubElement(block_parent, "block").text = str(value)
        return node

    def write(self, root, name="report.xml"):
        path = self.root / name
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
        return path

    def test_only_direct_mutations_are_read_among_unknown_subtrees(self):
        root = ET.Element("mutations")
        ET.SubElement(ET.SubElement(root, "metadata"), "mutation", status="INVALID")
        self.mutation(root, 1)
        wrapper = ET.SubElement(root, "extra")
        for index in range(30):
            ET.SubElement(ET.SubElement(wrapper, "item"), "mutation", status=str(index))
        direct = self.mutation(root, 2)
        ET.SubElement(ET.SubElement(direct, "description"), "mutation", status="INVALID")
        ET.SubElement(root, "trailingMetadata").text = "ignored"

        records = load_report(self.write(root))

        self.assertEqual(len(records), 2)
        self.assertEqual({record.indexes for record in records.values()}, {(1,), (2,)})

    def test_namespaced_records_keep_complete_fields_and_multiple_locations(self):
        root = ET.Element("mutations", xmlns="urn:pit-streaming-example")
        test = "课堂测试|<边界>\n下一行"
        node = self.mutation(root, 1, indexes=(1, 4, 7), blocks=(0, 2), test=test)
        node.find("sourceFile").text = "计算器.java"
        node.find("mutatedClass").text = "示例.计算器"
        node.find("mutatedMethod").text = "<init>"
        node.find("methodDescription").text = "(Ljava/lang/String;)V"
        self.mutation(root, 8, blocks=())

        records = list(load_report(self.write(root)).values())

        self.assertEqual(len(records), 2)
        first, second = records
        self.assertEqual(first.source_file, "计算器.java")
        self.assertEqual(first.mutated_class, "示例.计算器")
        self.assertEqual(first.mutated_method, "<init>")
        self.assertEqual(first.method_description, "(Ljava/lang/String;)V")
        self.assertEqual(first.indexes, (1, 4, 7))
        self.assertEqual(first.blocks, (0, 2))
        self.assertEqual(first.killing_test, test)
        self.assertEqual(first.status, "KILLED")
        self.assertEqual(second.indexes, (8,))
        self.assertEqual(second.blocks, ())

    def test_ignored_nested_mutations_do_not_change_error_record_numbers(self):
        root = ET.Element("mutations")
        self.mutation(root, 1)
        wrapper = ET.SubElement(root, "metadata")
        self.mutation(wrapper, 99)
        invalid = self.mutation(root, 2)
        invalid.remove(invalid.find("sourceFile"))
        path = self.write(root)

        with self.assertRaises(ValueError) as raised:
            load_report(path)

        self.assertIn(path.name, str(raised.exception))
        self.assertIn("mutation 2: missing <sourceFile>", str(raised.exception))

    def test_valid_records_do_not_hide_malformed_tails_or_a_second_root(self):
        root = ET.Element("mutations")
        self.mutation(root, 1)
        complete = ET.tostring(root, encoding="utf-8")
        malformed = (
            complete.removesuffix(b"</mutations>"),
            complete + b"<anotherRoot />",
            complete.removesuffix(b"</mutations>") + b"<metadata></mutations>",
        )
        valid = self.write(ET.Element("mutations"), "empty.xml")
        output = self.root / "comparison.json"
        original_output = b"previous report\n"
        for number, data in enumerate(malformed):
            with self.subTest(case=number):
                broken = self.root / f"broken-{number}.xml"
                broken.write_bytes(data)
                output.write_bytes(original_output)
                with self.assertRaises(ValueError) as raised:
                    load_report(broken)
                self.assertIn(broken.name, str(raised.exception))
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = main([str(broken), str(valid), "--output", str(output)])
                self.assertEqual(code, 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn(broken.name, stderr.getvalue())
                self.assertNotIn("Traceback", stderr.getvalue())
                self.assertEqual(output.read_bytes(), original_output)

    def test_empty_namespaced_root_is_valid_but_other_roots_are_rejected(self):
        empty = self.write(ET.Element("mutations", xmlns="urn:pit-empty"), "empty.xml")
        self.assertEqual(load_report(empty), {})
        wrong = ET.Element("report")
        self.mutation(ET.SubElement(wrong, "mutations"), 1)
        path = self.write(wrong, "wrong-root.xml")

        with self.assertRaises(ValueError) as raised:
            load_report(path)

        self.assertIn(path.name, str(raised.exception))
        self.assertIn("expected a <mutations> root element", str(raised.exception))

    def test_duplicate_identity_is_detected_after_many_completed_records(self):
        root = ET.Element("mutations")
        for index in range(512):
            self.mutation(root, index)
        self.mutation(root, 0, test="new.killing.test")
        path = self.write(root)

        with self.assertRaises(ValueError) as raised:
            load_report(path)

        self.assertIn("mutation 513: duplicate identity", str(raised.exception))
        self.assertIn(path.name, str(raised.exception))

    def test_validation_failure_closes_the_input_file(self):
        root = ET.Element("mutations")
        self.mutation(root, 1).set("status", "INVALID")
        path = self.write(root)

        with self.assertRaises(ValueError):
            load_report(path)

        # Windows refuses to remove an input file left open by the parser.
        path.unlink()
        self.assertFalse(path.exists())
        path.write_text("<mutations />", encoding="utf-8")
        self.assertEqual(load_report(path), {})
        path.unlink()


if __name__ == "__main__":
    unittest.main()
