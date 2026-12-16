"""Tests for building the versioned SSURGO Portal wrapper ZIP."""

import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import build_release_package


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VERSION = (PROJECT_ROOT / "version.txt").read_text(encoding="utf-8").splitlines()[0]
WHEEL_RELATIVE_PATH = "wheelhouse/gdal-3.13.3-cp312-cp312-win_amd64.whl"


class BuildReleasePackageTests(unittest.TestCase):
    def test_missing_configured_wheel_fails_before_invoking_packager(self):
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as directory:
            project_root = Path(directory)
            source_dir = project_root / "Source"
            source_dir.mkdir()
            (project_root / "version.txt").write_text(VERSION + "\n", encoding="utf-8")
            (source_dir / "config.py").write_text(
                "static_config = {\n"
                "    'supportedPythonVersions': ('3.12.16',),\n"
                "    'gdalWheel': {\n"
                "        '3.12.16': "
                "'wheelhouse/gdal-3.13.3-cp312-cp312-win_amd64.whl'\n"
                "    },\n"
                "}\n",
                encoding="utf-8",
            )
            output_dir = project_root / "output"
            with patch.object(build_release_package.subprocess, "run") as run:
                with self.assertRaisesRegex(
                    FileNotFoundError, "Configured GDAL wheel is missing"
                ):
                    build_release_package.build_release_package(
                        VERSION, output_dir, project_root=project_root
                    )

            run.assert_not_called()
            self.assertFalse(output_dir.exists())

    def test_mismatched_version_fails_before_invoking_packager(self):
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as directory:
            output_dir = Path(directory) / "output"
            with patch.object(build_release_package.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "Version mismatch"):
                    build_release_package.build_release_package(
                        "wrong-version", output_dir
                    )

            run.assert_not_called()
            self.assertFalse(output_dir.exists())

    def test_matching_version_builds_exact_wrapper_and_nested_wheel(self):
        wheel_path = PROJECT_ROOT / "Source" / WHEEL_RELATIVE_PATH
        wheelhouse_directory = wheel_path.parent
        if wheel_path.exists():
            self.fail(f"Refusing to overwrite existing staged wheel: {wheel_path}")
        created_wheelhouse = not wheelhouse_directory.exists()
        try:
            wheelhouse_directory.mkdir(parents=True, exist_ok=True)
            wheel_path.write_bytes(b"temporary packaging fixture, not a real wheel")
            with tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as directory:
                output_dir = Path(directory) / "build-output"
                wrapper_path = build_release_package.build_release_package(
                    VERSION, output_dir
                )

                self.assertEqual(wrapper_path.name, f"SSURGO_Portal-{VERSION}.zip")
                with ZipFile(wrapper_path) as wrapper:
                    self.assertEqual(
                        set(wrapper.namelist()),
                        {"SSURGO_Portal.pyz", "SSURGO_Portal_README.txt"},
                    )
                    self.assertIsNone(wrapper.testzip())
                    pyz_bytes = wrapper.read("SSURGO_Portal.pyz")

                with ZipFile(io.BytesIO(pyz_bytes)) as pyz:
                    self.assertIsNone(pyz.testzip())
                    self.assertIn(WHEEL_RELATIVE_PATH, pyz.namelist())
                self.assertTrue((output_dir / "SSURGO_Portal.pyz").is_file())
        finally:
            wheel_path.unlink(missing_ok=True)
            if created_wheelhouse:
                wheelhouse_directory.rmdir()


if __name__ == "__main__":
    unittest.main()
