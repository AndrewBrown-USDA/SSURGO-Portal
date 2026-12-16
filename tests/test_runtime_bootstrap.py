"""Integration tests for the zipapp's managed-runtime handoff."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = PROJECT_ROOT / "Source" / "__main__.py"
BOOTSTRAP_MODULE = PROJECT_ROOT / "Source" / "runtime_bootstrap.py"
HANDOFF_FLAG = "SSURGO_PORTAL_RUNTIME_HANDOFF"


class RuntimeBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(
            prefix="ssurgo-runtime-bootstrap-"
        )
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.pyz_path = self.root / "probe.pyz"
        self.runtime_directory = self.root / "runtime"
        self.runtime_directory.mkdir()
        self.target_python = self.runtime_directory / (
            "python.exe" if os.name == "nt" else "bin/python3"
        )
        self.target_python.parent.mkdir(parents=True, exist_ok=True)

    def make_target_interpreter(self):
        shutil.copytree(
            sys.base_prefix,
            self.runtime_directory,
            dirs_exist_ok=True,
        )
        self.assertTrue(
            self.target_python.is_file(),
            f"base Python installation has no target interpreter at {self.target_python}",
        )

    def make_zipapp(self, app_code):
        with zipfile.ZipFile(self.pyz_path, "w") as archive:
            archive.write(ENTRYPOINT, "__main__.py")
            archive.write(BOOTSTRAP_MODULE, "runtime_bootstrap.py")
            archive.writestr("main.py", app_code)

    def run_bootstrap(self, *arguments, cwd=None, extra_env=None):
        environment = dict(os.environ)
        environment.pop(HANDOFF_FLAG, None)
        if extra_env:
            environment.update(extra_env)
        return subprocess.run(
            [sys.executable, str(self.pyz_path), *arguments],
            cwd=cwd or self.root,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
        )

    @unittest.skipIf(sys.version_info < (3, 10), "bootstrap requires Python 3.10+")
    def test_real_zipapp_hands_off_arguments_working_directory_output_and_status(self):
        self.make_target_interpreter()
        self.make_zipapp(
            "import json, os, sys\n"
            "print('TARGET_APP_OUTPUT')\n"
            "print(json.dumps({'version': list(sys.version_info[:3]), "
            "'arguments': sys.argv[1:], 'cwd': os.getcwd(), "
            "'handoff': os.environ.get('SSURGO_PORTAL_RUNTIME_HANDOFF')}))\n"
            "raise SystemExit(23)\n"
        )
        working_directory = self.root / "working directory"
        working_directory.mkdir()

        result = self.run_bootstrap("arg with spaces", "--second", cwd=working_directory)

        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertIn("TARGET_APP_OUTPUT", result.stdout)
        details = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(details["version"], list(sys.version_info[:3]))
        self.assertEqual(details["arguments"], ["arg with spaces", "--second"])
        self.assertEqual(details["cwd"], str(working_directory))
        self.assertEqual(details["handoff"], "1")

    @unittest.skipIf(sys.version_info < (3, 10), "bootstrap requires Python 3.10+")
    def test_missing_runtime_fails_explicitly_before_application_import(self):
        self.make_zipapp("raise AssertionError('application code must not run')\n")

        result = self.run_bootstrap("--probe")

        self.assertEqual(result.returncode, 1)
        self.assertIn("bundled Python runtime is missing", result.stdout)
        self.assertNotIn("AssertionError", result.stderr)

    @unittest.skipIf(sys.version_info < (3, 10), "bootstrap requires Python 3.10+")
    def test_corrupt_runtime_fails_explicitly_before_application_import(self):
        self.target_python.write_text("not a Python interpreter", encoding="utf-8")
        self.make_zipapp("raise AssertionError('application code must not run')\n")

        result = self.run_bootstrap("--probe")

        self.assertEqual(result.returncode, 1)
        self.assertIn("bundled Python runtime is corrupt or unusable", result.stdout)
        self.assertNotIn("AssertionError", result.stderr)


if __name__ == "__main__":
    unittest.main()
