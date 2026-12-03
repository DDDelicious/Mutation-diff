"""Generate and compare real PIT reports for the bundled Java example."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "java-pit"
SOURCE = PROJECT / "src" / "main" / "java" / "demo" / "ShippingCalculator.java"
CLASS_FILE = PROJECT / "target" / "classes" / "demo" / "ShippingCalculator.class"
CHANGE_NAMES = ("newly_killed", "regressed", "still_survived", "other_changes", "added", "removed")
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

sys.path.insert(0, str(ROOT))
from mutation_diff import STATUSES, compare_reports, load_report, render_json, render_markdown


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def executable(command: str) -> str:
    resolved = shutil.which(command)
    if not resolved:
        raise ValueError(f"executable not found: {command}")
    return resolved


def first_version_line(command: list[str]) -> str:
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=True, timeout=30)
    lines = ANSI.sub("", result.stdout + "\n" + result.stderr).splitlines()
    for line in lines:
        line = line.strip()
        if line and not line.startswith(("WARNING:", "Picked up ")):
            return line
    raise ValueError("version command did not report a version")


def pom_versions() -> dict[str, str]:
    namespace = {"m": "http://maven.apache.org/POM/4.0.0"}
    pom = ET.parse(PROJECT / "pom.xml").getroot()
    properties = pom.find("m:properties", namespace)
    values = {} if properties is None else {
        node.tag.rsplit("}", 1)[-1]: (node.text or "").strip() for node in properties
    }

    def value(node: ET.Element | None, label: str) -> str:
        text = "" if node is None else (node.text or "").strip()
        for _ in range(5):
            if text.startswith("${") and text.endswith("}"):
                text = values.get(text[2:-1], "")
            else:
                break
        if not text or "${" in text:
            raise ValueError(f"missing or unresolved POM version: {label}")
        return text

    def dependency_version(nodes: list[ET.Element], artifact: str) -> str:
        for node in nodes:
            if node.findtext("m:artifactId", namespaces=namespace) == artifact:
                return value(node.find("m:version", namespace), artifact)
        raise ValueError(f"POM does not declare {artifact}")

    plugins = pom.findall("m:build/m:plugins/m:plugin", namespace)
    dependencies = pom.findall("m:dependencies/m:dependency", namespace)
    plugin_dependencies = pom.findall("m:build/m:plugins/m:plugin/m:dependencies/m:dependency", namespace)
    return {
        "pitest": dependency_version(plugins, "pitest-maven"),
        "pitest_junit5_plugin": dependency_version(plugin_dependencies, "pitest-junit5-plugin"),
        "junit_jupiter": dependency_version(dependencies, "junit-jupiter"),
        "maven_compiler_plugin": dependency_version(plugins, "maven-compiler-plugin"),
        "maven_surefire_plugin": dependency_version(plugins, "maven-surefire-plugin"),
        "compiler_release": value(pom.find("m:properties/m:maven.compiler.release", namespace),
                                  "maven.compiler.release"),
    }


def test_count() -> int:
    files = sorted((PROJECT / "target" / "surefire-reports").glob("TEST-*.xml"))
    if not files:
        raise ValueError("Maven did not produce Surefire test results")
    total = 0
    for path in files:
        suite = ET.parse(path).getroot()
        if int(suite.get("errors", "0")) or int(suite.get("failures", "0")):
            raise ValueError("Java tests did not all pass")
        total += int(suite.get("tests", "0"))
        if int(suite.get("skipped", "0")):
            raise ValueError("Java example unexpectedly skipped tests")
    if not total:
        raise ValueError("Java example did not run any tests")
    return total


def reproduce(maven: str, output: Path) -> None:
    output = output.resolve()
    target = (PROJECT / "target").resolve()
    if output == target or target in output.parents:
        raise ValueError("output directory must be outside the Java target directory")
    source_root = (PROJECT / "src").resolve()
    if output == PROJECT.resolve() or output == source_root or source_root in output.parents:
        raise ValueError("output directory must not overwrite the Java project or its sources")
    maven = executable(maven)
    java_home = os.environ.get("JAVA_HOME")
    java = str(Path(java_home) / "bin" / ("java.exe" if os.name == "nt" else "java")) if java_home else "java"
    environment = {
        "java": first_version_line([executable(java), "--version"]),
        "maven": first_version_line([maven, "--version"]),
        **pom_versions(),
    }
    source_hash = sha256(SOURCE)
    class_hash = None
    runs = {}

    # Keep previously recorded reports untouched until both Maven runs and all
    # identity checks have succeeded. Maven alone manages its own target folder.
    with tempfile.TemporaryDirectory(prefix="mutation-diff-pit-") as directory:
        staging = Path(directory)
        for side, profile in (("before", "baseline"), ("after", "enhanced")):
            print(f"Generating {profile} PIT report...", flush=True)
            subprocess.run([
                maven, "-B", "--no-transfer-progress", f"-P{profile}", "clean", "test",
                f"org.pitest:pitest-maven:{environment['pitest']}:mutationCoverage",
            ], cwd=PROJECT, check=True, timeout=600)
            if sha256(SOURCE) != source_hash:
                raise ValueError("production Java source changed during reproduction")
            current_class_hash = sha256(CLASS_FILE)
            if class_hash is not None and current_class_hash != class_hash:
                raise ValueError("production Java bytecode differs between test profiles")
            class_hash = current_class_hash
            report_path = staging / f"{side}.xml"
            shutil.copyfile(PROJECT / "target" / "pit-reports" / "mutations.xml", report_path)
            report = load_report(report_path)
            counts = Counter(mutation.status for mutation in report.values())
            runs[side] = {
                "profile": profile,
                "tests": test_count(),
                "report_sha256": sha256(report_path),
                "total": len(report),
                "statuses": {status: counts[status] for status in STATUSES},
            }

        comparison = compare_reports(load_report(staging / "before.xml"),
                                     load_report(staging / "after.xml"))
        if comparison.added or comparison.removed:
            raise ValueError("PIT generated different mutation identities between profiles")
        if comparison.regressed:
            raise ValueError("enhanced tests unexpectedly regressed")
        if not comparison.newly_killed:
            raise ValueError("enhanced tests did not kill any additional matching mutations")

        (staging / "comparison.md").write_text(render_markdown(comparison), encoding="utf-8", newline="\n")
        (staging / "comparison.json").write_text(render_json(comparison), encoding="utf-8", newline="\n")
        manifest = {
            "schema_version": 1,
            "environment": environment,
            "production_source_sha256": source_hash,
            "production_class_sha256": class_hash,
            "runs": runs,
            "changes": {name: len(getattr(comparison, name)) for name in CHANGE_NAMES},
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
        )
        output.mkdir(parents=True, exist_ok=True)
        for name in ("before.xml", "after.xml", "comparison.md", "comparison.json", "manifest.json"):
            # Replace complete files, never stream a partial report over an old one.
            destination = output / name
            with tempfile.NamedTemporaryFile(dir=output, prefix=f".{name}.", suffix=".tmp",
                                             delete=False) as handle:
                pending = Path(handle.name)
            try:
                shutil.copyfile(staging / name, pending)
                pending.replace(destination)
            finally:
                pending.unlink(missing_ok=True)
        print(f"Recorded verified PIT reports in {output}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven", default="mvn", help="Maven command or full path to mvn/mvn.cmd")
    parser.add_argument("--output-dir", type=Path, default=PROJECT / "recorded",
                        help="verified reports directory (relative paths use the current directory)")
    args = parser.parse_args(argv)
    try:
        reproduce(args.maven, args.output_dir)
        return 0
    except (OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
