"""Guards for Windows Application Control: the app must not depend on
scikit-learn's compiled modules just to start or to run its features."""
import ast
import os
import pathlib
import subprocess
import sys
import unittest

from services.compat import environment_report

ROOT = pathlib.Path(__file__).resolve().parent.parent
NATIVE_PACKAGES = {"sklearn", "scipy"}
INSIDE_BLOCKED_RUN = bool(os.environ.get("RESUME_ANALYZER_BLOCKED_RUN"))


class TestNoModuleLevelNativeImports(unittest.TestCase):
    def test_scikit_learn_and_scipy_are_only_imported_inside_functions(self):
        offenders = []
        for path in [ROOT / "app.py", *(ROOT / "services").glob("*.py"), *(ROOT / "ui").glob("*.py")]:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:           # module level only
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module]
                if any(n.split(".")[0] in NATIVE_PACKAGES for n in names):
                    offenders.append(f"{path.relative_to(ROOT)}: {names}")
        self.assertEqual(offenders, [], "module-level import would crash start-up when blocked")


class TestEnvironmentReport(unittest.TestCase):
    def test_report_lists_every_component_with_an_impact_statement(self):
        report = environment_report()
        self.assertGreaterEqual(len(report), 4)
        for item in report:
            self.assertIsInstance(item["ok"], bool)
            self.assertTrue(item["impact_if_unavailable"])


@unittest.skipIf(INSIDE_BLOCKED_RUN, "already running inside a blocked run")
class TestWholeSuiteUnderSimulatedBlock(unittest.TestCase):
    """Runs every test again in a fresh interpreter in which Windows' error is
    injected for scikit-learn's native modules."""

    def _run(self, mode):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.run([sys.executable, str(ROOT / "tests" / "run_blocked.py"), mode],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-2000:])
        self.assertIn("OK", proc.stderr + proc.stdout)

    def test_only_liblinear_blocked(self):
        self._run("liblinear")

    def test_scikit_learn_and_scipy_entirely_blocked(self):
        self._run("all")


if __name__ == "__main__":
    unittest.main()
