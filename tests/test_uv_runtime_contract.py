import re
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "experiments" / "uv-runtime" / "runtime_matrix.toml"
EXPECTED_TARGETS = {
    "py311": (
        "3.11.18",
        "experiments/uv-runtime/targets/py311/pyproject.toml",
        "experiments/uv-runtime/targets/py311/uv.lock",
    ),
    "py312": (
        "3.12.16",
        "experiments/uv-runtime/pyproject.toml",
        "experiments/uv-runtime/uv.lock",
    ),
    "py313": (
        "3.13.18",
        "experiments/uv-runtime/targets/py313/pyproject.toml",
        "experiments/uv-runtime/targets/py313/uv.lock",
    ),
    "py314": (
        "3.14.7",
        "experiments/uv-runtime/targets/py314/pyproject.toml",
        "experiments/uv-runtime/targets/py314/uv.lock",
    ),
    "py315": (
        "3.15.2",
        "experiments/uv-runtime/targets/py315/pyproject.toml",
        "experiments/uv-runtime/targets/py315/uv.lock",
    ),
}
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
        cls.matrix = _read_toml(MATRIX_PATH)

    def test_candidate_targets_have_exact_pins_and_authoritative_lock_paths(self):
        self.assertEqual(self.matrix["status"], "candidate-only")
        targets = {target["id"]: target for target in self.matrix["targets"]}
        self.assertEqual(set(targets), set(EXPECTED_TARGETS))

        for target_id, (
            expected_python,
            expected_project,
            expected_lock,
        ) in EXPECTED_TARGETS.items():
            with self.subTest(target=target_id):
                target = targets[target_id]
                self.assertEqual(target["python"], expected_python)
                self.assertEqual(target["project"], expected_project)
                self.assertEqual(target["lock"], expected_lock)
                self.assertTrue(target["availability"])

                project_path = ROOT / Path(target["project"])
                lock_path = ROOT / Path(target["lock"])
                self.assertTrue(project_path.is_file())
                self.assertTrue(lock_path.is_file())
                project = _read_toml(project_path)
                lock = _read_toml(lock_path)
                self.assertEqual(
                    project["project"]["requires-python"],
                    f"=={expected_python}",
                )
                self.assertEqual(lock["requires-python"], f"=={expected_python}")
                environments = project["tool"]["uv"]["environments"]
                self.assertTrue(
                    any(
                        "sys_platform == 'win32'" in marker
                        and "platform_machine == 'AMD64'" in marker
                        for marker in environments
                    )
                )

    def test_manifest_and_lock_cover_runtime_distributions(self):
        for target in self.matrix["targets"]:
            with self.subTest(target=target["id"]):
                project = _read_toml(ROOT / Path(target["project"]))
                lock = _read_toml(ROOT / Path(target["lock"]))
                dependencies = project["project"]["dependencies"]
                manifest_names = {
                    _normalize(re.split(r"\s*(?:==|@)", dependency, maxsplit=1)[0])
                    for dependency in dependencies
                }
                locked_names = {
                    _normalize(package["name"]) for package in lock["package"]
                }
                self.assertTrue(EXPECTED_DISTRIBUTIONS <= manifest_names)
                self.assertTrue(EXPECTED_DISTRIBUTIONS <= locked_names)
                self.assertIn("bottle==0.12.19", dependencies)

    def test_gdal_wheel_url_and_locked_digest_match_each_target(self):
        for target in self.matrix["targets"]:
            with self.subTest(target=target["id"]):
                project = _read_toml(ROOT / Path(target["project"]))
                lock = _read_toml(ROOT / Path(target["lock"]))
                dependencies = project["project"]["dependencies"]
                gdal_requirement = next(
                    dependency
                    for dependency in dependencies
                    if dependency.lower().startswith("gdal @ ")
                )
                gdal_url = gdal_requirement.split(" @ ", maxsplit=1)[1]
                self.assertEqual(gdal_url, target["gdal-wheel"])

                gdal_package = next(
                    package
                    for package in lock["package"]
                    if _normalize(package["name"]) == "gdal"
                )
                self.assertEqual(gdal_package["source"]["url"], gdal_url)
                self.assertTrue(gdal_package["wheels"])
                for wheel in gdal_package["wheels"]:
                    self.assertEqual(wheel["url"], gdal_url)
                    self.assertRegex(wheel["hash"], r"^sha256:[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
