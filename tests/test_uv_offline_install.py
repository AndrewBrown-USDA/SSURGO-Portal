import ctypes
import hashlib
import importlib.util
import os
import sys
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
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.wheel_bytes = b"locked-wheel"
        self.lock = {
            "package": [
                {
                    "name": "charset-normalizer",
                    "version": "3.5.3",
                    "source": {"registry": "https://pypi.org/simple"},
                    "wheels": [
                        {"hash": f"sha256:{hashlib.sha256(self.wheel_bytes).hexdigest()}"}
                    ],
                }
            ]
        }

    def tearDown(self):
        self.temp.cleanup()

    def _write_pyz(self, wheel_bytes=None, wheel_name="charset_normalizer-3.5.3-py3-none-any.whl"):
        pyz_path = self.root / "SSURGO_Portal.pyz"
        with ZipFile(pyz_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("__main__.py", "pass\n")
            archive.writestr(f"wheelhouse/{wheel_name}", wheel_bytes or self.wheel_bytes)
            archive.writestr("wheelhouse/requirements.txt", "charset-normalizer==3.5.3\n")
        return pyz_path

    def test_valid_locked_wheel_and_requirements_pass(self):
        pyz_path = self._write_pyz()
        found = validator.validate_nested_pyz(pyz_path, self.lock)
        self.assertEqual(len(found), 1)

    def test_wheel_hash_mismatch_fails(self):
        pyz_path = self._write_pyz(b"tampered-wheel")
        with self.assertRaisesRegex(ValueError, "hash does not match"):
            validator.validate_nested_pyz(pyz_path, self.lock)

    def test_missing_locked_wheel_fails(self):
        pyz_path = self.root / "missing.pyz"
        with ZipFile(pyz_path, "w") as archive:
            archive.writestr("__main__.py", "pass\n")
            archive.writestr("wheelhouse/requirements.txt", "charset-normalizer==3.5.3\n")
        with self.assertRaisesRegex(ValueError, "missing locked wheels"):
            validator.validate_nested_pyz(pyz_path, self.lock)

    def test_unlocked_wheel_fails(self):
        pyz_path = self._write_pyz(wheel_name="other-1.0-py3-none-any.whl")
        with self.assertRaisesRegex(ValueError, "not uniquely represented"):
            validator.validate_nested_pyz(pyz_path, self.lock)

    def test_requirements_must_match_lock(self):
        pyz_path = self.root / "wrong-requirements.pyz"
        with ZipFile(pyz_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("__main__.py", "pass\n")
            archive.writestr("wheelhouse/charset_normalizer-3.5.3-py3-none-any.whl", self.wheel_bytes)
            archive.writestr("wheelhouse/requirements.txt", "charset-normalizer==3.5.2\n")
        with self.assertRaisesRegex(ValueError, "requirements do not exactly match"):
            validator.validate_nested_pyz(pyz_path, self.lock)

    def test_outer_zip_requires_exact_package_members(self):
        pyz_path = self._write_pyz()
        package = self.root / "package.zip"
        with ZipFile(package, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(pyz_path, arcname="SSURGO_Portal.pyz")
            archive.writestr("README.md", "readme")
            archive.writestr("unexpected.txt", "extra")
        with self.assertRaisesRegex(ValueError, "Unexpected outer ZIP members"):
            validator.validate_package(package, self.root, self.lock)

    def test_release_zip_uses_standard_readme_member(self):
        pyz_path = self._write_pyz()
        package = self.root / "release.zip"
        with ZipFile(package, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(pyz_path, arcname="SSURGO_Portal.pyz")
            archive.writestr("SSURGO_Portal_README.txt", "release readme")

        validator.validate_package(package, self.root, self.lock, release=True)

    def test_find_links_containment_accepts_temp_directory(self):
        temp_root = self.root / "temp"
        wheelhouse = temp_root / "ssurgo-wheelhouse-test"
        wheelhouse.mkdir(parents=True)
        self.assertTrue(validator._is_within_path(wheelhouse, temp_root))

    def test_find_links_containment_rejects_directory_outside_temp(self):
        temp_root = self.root / "temp"
        wheelhouse = self.root / "outside" / "ssurgo-wheelhouse-test"
        temp_root.mkdir()
        wheelhouse.mkdir(parents=True)
        self.assertFalse(validator._is_within_path(wheelhouse, temp_root))

    @unittest.skipUnless(sys.platform == "win32", "Windows short-path alias check")
    def test_find_links_containment_accepts_short_temp_path_alias(self):
        short_path = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(
            str(self.root), short_path, len(short_path)
        )
        if not length:
            self.skipTest("Windows could not provide a short-path alias")
        short_root = Path(short_path.value)
        if os.path.normcase(str(short_root)) == os.path.normcase(str(self.root)):
            self.skipTest("TEMP path has no distinct short-path alias")

        wheelhouse = self.root / "ssurgo-wheelhouse-alias"
        wheelhouse.mkdir()
        self.assertTrue(validator._is_within_path(wheelhouse, short_root))


if __name__ == "__main__":
    unittest.main()
