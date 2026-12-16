import re
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT_PATH = ROOT / "experiments" / "uv-runtime" / "pyproject.toml"
LOCK_PATH = ROOT / "experiments" / "uv-runtime" / "uv.lock"
EXPECTED_DISTRIBUTIONS = {
    "bottle",
    "jsonschema",
    "requests",
    "dbf",
    "numpy",
    "psutil",
    "pandas",
    "openpyxl",
}


def _read_toml(path):
    with path.open("rb") as file:
        return tomllib.load(file)


def _normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


class UvRuntimeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = _read_toml(PROJECT_PATH)
        cls.lock = _read_toml(LOCK_PATH)

    def test_candidate_targets_supported_python_and_windows_x64(self):
        project = self.project["project"]
        self.assertEqual(project["requires-python"], "==3.12.16")
        environments = self.project["tool"]["uv"]["environments"]
        self.assertTrue(
            any(
                "sys_platform == 'win32'" in marker
                and "platform_machine == 'AMD64'" in marker
                and "python_version == '3.12'" in marker
                for marker in environments
            )
        )
        self.assertEqual(self.lock["requires-python"], project["requires-python"])

    def test_manifest_and_lock_cover_all_configured_online_distributions(self):
        dependencies = self.project["project"]["dependencies"]
        manifest_names = {
            _normalize(re.split(r"\s*(?:==|@)", dependency, maxsplit=1)[0])
            for dependency in dependencies
        }
        locked_names = {
            _normalize(package["name"]) for package in self.lock["package"]
        }
        self.assertTrue(EXPECTED_DISTRIBUTIONS <= manifest_names)
        self.assertTrue(EXPECTED_DISTRIBUTIONS <= locked_names)
        self.assertIn("bottle==0.12.19", dependencies)
        self.assertIn("numpy==1.26.4", dependencies)

    def test_gdal_wheel_url_and_locked_digest_match_python_target(self):
        dependencies = self.project["project"]["dependencies"]
        gdal_requirement = next(
            dependency for dependency in dependencies if dependency.lower().startswith("gdal @ ")
        )
        gdal_url = gdal_requirement.split(" @ ", maxsplit=1)[1]
        self.assertIn("gdal-3.13.3-cp312-cp312-win_amd64.whl", gdal_url)

        gdal_package = next(
            package
            for package in self.lock["package"]
            if _normalize(package["name"]) == "gdal"
        )
        self.assertEqual(gdal_package["source"]["url"], gdal_url)
        digest = gdal_package["wheels"][0]["hash"]
        self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
