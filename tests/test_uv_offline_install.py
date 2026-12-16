import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


SCRIPT = Path(__file__).with_name("verify_uv_offline_install.py")
SPEC = importlib.util.spec_from_file_location("verify_uv_offline_install", SCRIPT)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class UvOfflineInstallValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ssurgo-offline-unit-")
        self.root = Path(self.temp.name)
        self.target = validator._target_map()["py312"]
        self.dependencies = validator._locked_dependencies(
            validator._lock_for_target(self.target)
        )
        self.metadata = {
            "target": "py312",
            "python": self.target["python"],
            "dependencies": self.dependencies,
        }

    def tearDown(self):
        self.temp.cleanup()

    def _write_package(
        self, *, metadata=None, wheelhouse=False, python_license=True
    ):
        package = self.root / "package.zip"
        with ZipFile(package, "w", compression=ZIP_DEFLATED) as archive:
            pyz_bytes = self.root / "app.pyz"
            with ZipFile(pyz_bytes, "w", compression=ZIP_DEFLATED) as pyz:
                pyz.writestr("__main__.py", "pass\n")
                if wheelhouse:
                    pyz.writestr("wheelhouse/requirements.txt", "demo==1\n")
            archive.write(pyz_bytes, arcname="SSURGO_Portal.pyz")
            archive.writestr("SSURGO_Portal_README.txt", "offline runtime")
            archive.writestr("runtime/python.exe", b"managed interpreter")
            archive.writestr(
                validator.RUNTIME_METADATA,
                json.dumps(metadata if metadata is not None else self.metadata),
            )
            archive.writestr("runtime/python312.dll", b"native runtime")
            archive.writestr("runtime/Lib/site-packages/osgeo/_gdal.pyd", b"extension")
            if python_license:
                archive.writestr("licenses/Python/LICENSE.txt", "Python license")
            archive.writestr(
                "licenses/dependencies/gdal-3.13.3.dist-info/licenses/LICENSE",
                "GDAL license",
            )
        return package

    def test_self_contained_package_matches_target_lock(self):
        package = self._write_package()
        pyz, runtime_python, target, metadata = validator.validate_package(
            package, self.root / "extract", target_id="py312"
        )
        self.assertTrue(pyz.is_file())
        self.assertTrue(runtime_python.is_file())
        self.assertEqual(target["python"], metadata["python"])
        self.assertEqual(len(metadata["dependencies"]), len(self.dependencies))

    def test_wrong_expected_target_fails(self):
        package = self._write_package()
        with self.assertRaisesRegex(ValueError, "does not match"):
            validator.validate_package(
                package, self.root / "extract", target_id="py311"
            )

    def test_dependency_versions_must_match_exact_lock(self):
        metadata = dict(self.metadata)
        metadata["dependencies"] = dict(self.dependencies)
        metadata["dependencies"]["numpy"] = "0.0.0"
        package = self._write_package(metadata=metadata)
        with self.assertRaisesRegex(ValueError, "do not exactly match its lock"):
            validator.validate_package(package, self.root / "extract")

    def test_missing_python_license_fails(self):
        package = self._write_package(python_license=False)
        with self.assertRaisesRegex(ValueError, "Python license"):
            validator.validate_package(package, self.root / "extract")

    def test_wheelhouse_in_nested_pyz_is_rejected(self):
        package = self._write_package(wheelhouse=True)
        with self.assertRaisesRegex(ValueError, "must not contain a wheelhouse"):
            validator.validate_package(package, self.root / "extract")

    def test_unknown_runtime_target_fails(self):
        metadata = dict(self.metadata)
        metadata["target"] = "py999"
        package = self._write_package(metadata=metadata)
        with self.assertRaisesRegex(ValueError, "unsupported target"):
            validator.validate_package(package, self.root / "extract")

    def test_bootstrap_version_check_accepts_current_controlled_python(self):
        validator._check_bootstrap(Path(__import__("sys").executable))


if __name__ == "__main__":
    unittest.main()
