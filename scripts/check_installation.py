"""Build a wheel and smoke-test its installed commands outside the checkout."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check_installation() -> None:
    environment = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME"):
        environment.pop(name, None)
    environment["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    environment["PIP_PROGRESS_BAR"] = "off"
    environment["PYTHONIOENCODING"] = "utf-8"

    with tempfile.TemporaryDirectory(prefix="mutation-diff-install-") as directory:
        work = Path(directory).resolve()
        require(not work.is_relative_to(ROOT), "installation check must run outside the checkout")

        def run(command: list[str], *, expected: int = 0, visible: bool = False):
            result = subprocess.run(
                command, cwd=work, env=environment, text=True, encoding="utf-8",
                errors="replace", capture_output=not visible, timeout=180,
            )
            if result.returncode != expected:
                detail = "" if visible else f"\n{result.stdout}\n{result.stderr}"
                raise ValueError(
                    f"{command[0]} returned {result.returncode}; expected {expected}{detail}"
                )
            return result

        print("Building a wheel from the local project...", flush=True)
        wheelhouse = work / "wheels"
        run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir",
             str(wheelhouse), str(ROOT)], visible=True)
        wheels = list(wheelhouse.glob("*.whl"))
        require(len(wheels) == 1, "expected exactly one project wheel")

        virtualenv = work / "venv"
        run([sys.executable, "-m", "venv", str(virtualenv)], visible=True)
        bin_dir = virtualenv / ("Scripts" if os.name == "nt" else "bin")
        python = str(bin_dir / ("python.exe" if os.name == "nt" else "python"))
        command = str(bin_dir / ("mutation-diff.exe" if os.name == "nt" else "mutation-diff"))
        run([python, "-m", "pip", "--isolated", "install", "--no-index", "--no-deps",
             str(wheels[0])], visible=True)

        probe = run([python, "-I", "-c", (
            "import importlib.metadata, json, mutation_diff, sys; "
            "print(json.dumps({'module': mutation_diff.__file__, 'prefix': sys.prefix, "
            "'version': importlib.metadata.version('pit-mutation-diff'), "
            "'module_version': mutation_diff.__version__}))"
        )])
        installed = json.loads(probe.stdout)
        module = Path(installed["module"]).resolve()
        require(Path(installed["prefix"]).resolve() == virtualenv,
                "probe did not use the fresh virtual environment")
        require(module.is_relative_to(virtualenv) and not module.is_relative_to(ROOT),
                "import resolved to the checkout instead of the installed wheel")
        require(installed["version"] == installed["module_version"],
                "distribution metadata and module version disagree")

        version = f"mutation-diff {installed['version']}"
        require(run([command, "--version"]).stdout.strip() == version,
                "console command reported the wrong version")
        require(run([python, "-m", "mutation_diff", "--version"]).stdout.strip() == version,
                "python -m entry point reported the wrong version")
        require("--fail-on-regression" in run([command, "--help"]).stdout,
                "installed help is missing report options")

        recorded = ROOT / "examples" / "java-pit" / "recorded"
        inputs = [str(recorded / "before.xml"), str(recorded / "after.xml")]
        report = json.loads(run([command, *inputs, "--format", "json",
                                 "--fail-on-regression"]).stdout)
        require((report["totals"]["before"]["total"], report["totals"]["after"]["total"])
                == (6, 6), "installed command changed the real report totals")
        require(report["totals"]["before"]["statuses"]["KILLED"] == 4
                and report["totals"]["before"]["statuses"]["SURVIVED"] == 2
                and report["totals"]["after"]["statuses"]["KILLED"] == 6
                and report["totals"]["after"]["statuses"]["SURVIVED"] == 0,
                "installed command changed the real report status counts")
        require(len(report["changes"]["newly_killed"]) == 2
                and not report["changes"]["regressed"],
                "installed command changed the real report transitions")

        output = work / "reports" / "comparison.md"
        run([command, *inputs, "--output", str(output)])
        require(output.read_text(encoding="utf-8").startswith("# PIT mutation comparison"),
                "installed command did not create the Markdown report")

        protected_input = work / "before.xml"
        original_xml = (recorded / "before.xml").read_bytes()
        protected_input.write_bytes(original_xml)
        conflict = run([command, str(protected_input), inputs[1],
                        "--output", str(protected_input)], expected=2)
        require("--output must not overwrite input report:" in conflict.stderr
                and not conflict.stdout and protected_input.read_bytes() == original_xml,
                "installed command did not protect the original input report")

        filtering = ROOT / "examples" / "filtering"
        regression = run([command, str(filtering / "before.xml"), str(filtering / "after.xml"),
                          "--class", "demo.Calculator", "--format", "json",
                          "--fail-on-regression"], expected=1)
        require(len(json.loads(regression.stdout)["changes"]["regressed"]) == 1,
                "regression exit code did not include the expected report")
        invalid = run([command, *inputs, "--format", "invalid"], expected=2)
        require("error:" in invalid.stderr and not invalid.stdout,
                "invalid option did not produce an error on stderr")
        print(f"Installed {version}: isolated import, both entry points, reports, input protection and exit codes OK.")


def main() -> int:
    try:
        check_installation()
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
