"""Measure report loading with synthetic XML; Python allocation peaks are not RSS."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import gc
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
CURRENT = ROOT / "mutation_diff.py"


def positive_integer(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate_report(path: Path, records: int) -> None:
    """Write deterministic synthetic identities without retaining an XML tree."""
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                     '<mutations xmlns="urn:mutation-diff:benchmark">\n')
        for index in range(records):
            status = ("KILLED", "SURVIVED", "NO_COVERAGE")[index % 3]
            test = "bench.CalculatorTest.checkBoundary()" if status == "KILLED" else ""
            handle.write(
                f'<mutation status="{status}">'
                '<sourceFile>Calculator.java</sourceFile>'
                '<mutatedClass>bench.Calculator</mutatedClass>'
                '<mutatedMethod>calculate</mutatedMethod>'
                '<methodDescription>(I)I</methodDescription>'
                f'<lineNumber>{10 + index % 200}</lineNumber>'
                '<mutator>org.pitest.mutationtest.engine.gregor.mutators.MathMutator</mutator>'
                f'<indexes><index>{index}</index><index>{index + records}</index></indexes>'
                f'<blocks><block>{index % 7}</block></blocks>'
                f'<killingTest>{test}</killingTest></mutation>\n'
            )
        handle.write('</mutations>\n')


def report_digest(report: dict) -> str:
    """Compare all record fields, independent of module or dictionary order."""
    digest = hashlib.sha256()
    for key in sorted(report):
        row = json.dumps(asdict(report[key]), sort_keys=True, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
        digest.update(row + b"\n")
    return digest.hexdigest()


def measure(module_path: Path, report_path: Path) -> dict:
    # Compile the exact bytes being hashed, avoiding stale bytecode-cache entries.
    source = module_path.read_bytes()
    name = "_mutation_diff_benchmark_parser"
    spec = importlib.util.spec_from_file_location(name, module_path)
    if spec is None:
        raise ValueError("cannot load the selected parser module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve annotations through this entry.
    exec(compile(source, str(module_path), "exec"), module.__dict__)
    load_report = getattr(module, "load_report", None)
    if not callable(load_report):
        raise ValueError("parser module does not define load_report")

    gc.collect()
    started = time.perf_counter()
    report = load_report(report_path)
    seconds = time.perf_counter() - started
    records, digest = len(report), report_digest(report)
    del report
    gc.collect()

    # A separate parse measures allocations without inflating the timing sample.
    tracemalloc.start()
    try:
        report = load_report(report_path)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if len(report) != records or report_digest(report) != digest:
        raise ValueError("timing and memory passes returned different report records")
    return {
        "seconds": seconds,
        "python_peak_bytes": peak,
        "records": records,
        "records_sha256": digest,
        "source_sha256": hashlib.sha256(source).hexdigest(),
    }


def benchmark(sizes: list[int], repeat: int, baseline: Path | None) -> dict:
    modules = {"current": CURRENT}
    if baseline is not None:
        modules["baseline"] = baseline.resolve()
    parsers = {name: {"source_sha256": file_sha256(path)}
               for name, path in modules.items()}
    environment = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONTRACEMALLOC"):
        environment.pop(name, None)
    environment.update(PYTHONIOENCODING="utf-8", PYTHONHASHSEED="0")
    cases = []
    with tempfile.TemporaryDirectory(prefix="mutation-diff-benchmark-") as directory:
        work = Path(directory)
        for size in sizes:
            report_path = work / f"synthetic-{size}.xml"
            generate_report(report_path, size)
            case = {
                "records": size,
                "input_bytes": report_path.stat().st_size,
                "input_sha256": file_sha256(report_path),
                "results": {},
            }
            expected_digest = None
            for name, module_path in modules.items():
                samples = []
                for sample_number in range(1, repeat + 1):
                    print(f"Measuring {size} records: {name}, sample {sample_number}/{repeat}",
                          file=sys.stderr, flush=True)
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), "--worker", str(module_path), str(report_path)],
                        cwd=work, env=environment, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=180,
                    )
                    if result.returncode:
                        raise ValueError(f"{name} worker failed: {result.stderr.strip()}")
                    sample = json.loads(result.stdout)
                    if sample["records"] != size:
                        raise ValueError(f"{name} did not read every generated record")
                    if sample["source_sha256"] != parsers[name]["source_sha256"]:
                        raise ValueError(f"{name} source changed during the benchmark")
                    if expected_digest is None:
                        expected_digest = sample["records_sha256"]
                    elif sample["records_sha256"] != expected_digest:
                        raise ValueError("parser samples returned different record contents")
                    samples.append({"seconds": sample["seconds"],
                                    "python_peak_bytes": sample["python_peak_bytes"]})
                case["results"][name] = {
                    "samples": samples,
                    "median_seconds": statistics.median(sample["seconds"] for sample in samples),
                    "median_python_peak_bytes": statistics.median(
                        sample["python_peak_bytes"] for sample in samples),
                    "records": size,
                    "records_sha256": expected_digest,
                }
            cases.append(case)
    return {
        "schema_version": 1,
        "generator": {
            "name": "synthetic-pit-v1",
            "description": "Deterministic namespaced XML; unique two-index identities; three cycling statuses.",
            "real_project": False,
        },
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "measurement": {
            "repeat": repeat,
            "timing": "load_report only; import, input generation and validation digest excluded; tracemalloc off",
            "memory": "separate load_report pass; tracemalloc Python allocation peak, not process RSS",
            "isolation": "fresh worker process per sample; timing precedes memory pass; OS file cache may be warm",
        },
        "parsers": parsers,
        "baseline_included": baseline is not None,
        "cases": cases,
    }


def write_result(output: Path, text: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.",
                                     suffix=".tmp", delete=False) as handle:
        pending = Path(handle.name)
    try:
        pending.write_text(text, encoding="utf-8", newline="\n")
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=positive_integer, default=[1000, 10000],
                        metavar="RECORDS", help="positive mutation counts (default: 1000 10000)")
    parser.add_argument("--repeat", type=positive_integer, default=3, help="independent samples per parser and size")
    parser.add_argument("--baseline", type=Path, help="trusted baseline Python module defining load_report")
    parser.add_argument("--output", type=Path, help="save JSON after all measurements and checks succeed")
    parser.add_argument("--worker", nargs=2, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.worker is not None:
            result = measure(*args.worker)
        else:
            if args.output is not None:
                for source in (SCRIPT, CURRENT, args.baseline):
                    if source is not None and (
                        args.output.resolve() == source.resolve()
                        or (args.output.exists() and source.exists() and args.output.samefile(source))
                    ):
                        raise ValueError("output must not replace a benchmark or parser source file")
            result = benchmark(args.sizes, args.repeat, args.baseline)
        text = json.dumps(result, indent=2) + "\n"
        if args.output is None:
            print(text, end="")
        else:
            write_result(args.output, text)
        return 0
    except (OSError, ValueError, ImportError, KeyError, RuntimeError, SyntaxError,
            subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
