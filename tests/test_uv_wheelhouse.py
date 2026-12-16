import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Source"
sys.path.insert(0, str(SOURCE))

from utilities import initializer

BUILD_SCRIPT = ROOT / "experiments" / "uv-runtime" / "build_poc.py"
BUILD_SPEC = importlib.util.spec_from_file_location("uv_runtime_build_poc", BUILD_SCRIPT)
build_poc = importlib.util.module_from_spec(BUILD_SPEC)
BUILD_SPEC.loader.exec_module(build_poc)


class UvWheelhouseTests(unittest.TestCase):
    def test_release_version_accepts_prerelease_suffix_for_current_version(self):
        self.assertTrue(build_poc.matches_release_version("1.0.1", "1.0.1-rc1"))
        self.assertTrue(build_poc.matches_release_version("1.0.1", "1.0.1-beta.2"))
        self.assertFalse(build_poc.matches_release_version("1.0.1", "1.0.2-rc1"))
        self.assertFalse(build_poc.matches_release_version("1.0.1", "1.0.1-test"))

    def test_runtime_requirements_pin_every_locked_distribution(self):
        lock = build_poc.read_lock(ROOT / "experiments" / "uv-runtime" / "uv.lock")
        requirements = build_poc.runtime_requirements(lock)
        expected = {
            f"{package['name']}=={package['version']}"
            for package in lock["package"]
            if package["source"].get("virtual") is None
        }
        self.assertEqual(set(requirements), expected)
        self.assertEqual(len(requirements), len(expected))

    def test_runtime_installs_only_from_wheelhouse_and_cleans_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            pyz_path = Path(directory) / "poc.pyz"
            with ZipFile(pyz_path, "w", compression=ZIP_DEFLATED) as archive:
                archive.writestr("wheelhouse/locked-demo-1.2.3-py3-none-any.whl", b"wheel")
                archive.writestr("wheelhouse/requirements.txt", "locked-demo==1.2.3\n")

            captured = {}

            def mock_run(command, verbose):
                captured["command"] = command
                links_dir = Path(command[command.index("--find-links") + 1])
                captured["links_dir"] = links_dir
                self.assertIn(
                    "locked-demo-1.2.3-py3-none-any.whl",
                    {wheel.name for wheel in links_dir.glob("*.whl")},
                )
                self.assertEqual(Path(command[-1]).read_text(encoding="utf-8"), "locked-demo==1.2.3\n")
                return True, "installed"

            with patch.object(initializer.config, "isPyzFile", True), patch.object(
                initializer, "RunChild"
            ) as run_child, patch.object(sys, "argv", [str(pyz_path)]):
                run_child.runSub.side_effect = mock_run
                status, message = initializer.installLibrariesFromWheelhouse(False)

            self.assertTrue(status, message)
            command = captured["command"]
            self.assertEqual(
                command[:5],
                [sys.executable, "-m", "pip", "install", "--no-index"],
            )
            self.assertIn("--find-links", command)
            self.assertNotIn("uv", command)
            self.assertFalse(captured["links_dir"].exists())

    def test_bundled_wheelhouse_detection_uses_only_embedded_lock_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            pyz_path = Path(directory) / "poc.pyz"
            with ZipFile(pyz_path, "w") as archive:
                archive.writestr("wheelhouse/requirements.txt", "demo==1\n")
            with patch.object(initializer.config, "isPyzFile", True), patch.object(
                sys, "argv", [str(pyz_path)]
            ):
                self.assertTrue(initializer.hasBundledWheelhouse())


if __name__ == "__main__":
    unittest.main()
