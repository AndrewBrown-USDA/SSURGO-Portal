import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from urllib.parse import unquote, urlparse


ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "experiments" / "uv-runtime" / "runtime_matrix.toml"
CONFIG_PATH = ROOT / "Source" / "config.py"
REQUIRED_IMPORTS = ("numpy", "pandas", "osgeo.gdal", "osgeo.ogr", "osgeo.osr")
RECORDED_PACKAGES = {"numpy", "pandas", "gdal"}


def _read_toml(path):
    with path.open("rb") as stream:
        return tomllib.load(stream)


def _normalized_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _config_values():
    import ast

    tree = ast.parse(CONFIG_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == "static_config" for target in node.targets):
            continue
        for key_node, value_node in zip(node.value.keys, node.value.values):
            if isinstance(key_node, ast.Constant) and key_node.value in {
                "supportedPythonVersions",
                "gdalWheel",
                "pinnedLibraryVersions",
            }:
                try:
                    yield key_node.value, ast.literal_eval(value_node)
                except (ValueError, TypeError):
                    raise ValueError(f"Source/config.py value {key_node.value!r} is not literal")
        return
    raise ValueError("Source/config.py has no static_config assignment")


def _validate_config(matrix, successful_targets):
    config = dict(_config_values())
    target_versions = {target["python"] for target in matrix["targets"]}
    supported = set(config.get("supportedPythonVersions", ()))
    if supported != successful_targets:
        raise ValueError(
            "Source/config.py supportedPythonVersions must equal successful target versions; "
            f"configured={sorted(supported)}, successful={sorted(successful_targets)}"
        )
    if "3.14.7" not in successful_targets:
        raise ValueError("Required CPython 3.14.7 did not pass installation and imports")
    if supported - target_versions:
        raise ValueError(f"Configured versions are absent from runtime matrix: {sorted(supported - target_versions)}")
    configured_wheels = config.get("gdalWheel", {})
    expected_wheels = {}
    for target in matrix["targets"]:
        if target["python"] not in successful_targets:
            continue
        filename = unquote(Path(urlparse(target["gdal-wheel"]).path).name)
        expected_wheels[target["python"]] = f"wheelhouse/{filename}"
    if configured_wheels != expected_wheels:
        raise ValueError(
            "Source/config.py gdalWheel must exactly match successful matrix targets; "
            f"configured={configured_wheels}, expected={expected_wheels}"
        )
    pins = config.get("pinnedLibraryVersions", {})
    if pins.get("bottle") != "0.12.19":
        raise ValueError("Source/config.py must retain bottle==0.12.19")
    for target in matrix["targets"]:
        lock = _read_toml(ROOT / target["lock"])
        locked_versions = {
            _normalized_name(package["name"]): package["version"]
            for package in lock["package"]
        }
        for name, version in pins.items():
            if locked_versions.get(_normalized_name(name)) != version:
                raise ValueError(
                    f"Source/config.py pin {name}=={version} disagrees with "
                    f"{target['id']} lock"
                )


def _locked_wheel_hashes(lock, package_name, python_version):
    package = next(
        (item for item in lock["package"] if _normalized_name(item["name"]) == package_name),
        None,
    )
    if package is None:
        raise ValueError(f"Lock does not contain {package_name}")
    minor = "".join(python_version.split(".")[:2])
    expected_tag = f"cp{minor}-cp{minor}-win_amd64.whl"
    result = []
    for wheel in package.get("wheels", []):
        digest = wheel.get("hash", "")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid wheel hash for {package_name}: {digest!r}")
        if urlparse(wheel["url"]).path.endswith(expected_tag):
            result.append({"url": wheel["url"], "sha256": digest.removeprefix("sha256:")})
    if not result and package.get("source", {}).get("url", "").lower().endswith(".whl"):
        source_url = package["source"]["url"]
        source_hash = package.get("source", {}).get("hash", "")
        if not urlparse(source_url).path.endswith(expected_tag):
            raise ValueError(f"No Windows x64 CPython {python_version} wheel hash for {package_name}")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", source_hash):
            raise ValueError(f"Invalid source wheel hash for {package_name}: {source_hash!r}")
        result.append({"url": source_url, "sha256": source_hash.removeprefix("sha256:")})
    if not result:
        raise ValueError(f"No Windows x64 CPython {python_version} wheel hash for {package_name}")
    return result


def _validate_target_lock(target):
    project_path = ROOT / target["project"]
    lock_path = ROOT / target["lock"]
    if not project_path.is_file() or not lock_path.is_file():
        raise ValueError(f"{target['id']} project or lock is missing")
    project = _read_toml(project_path)
    lock = _read_toml(lock_path)
    expected_python = f"=={target['python']}"
    if project["project"]["requires-python"] != expected_python:
        raise ValueError(f"{target['id']} project does not pin {expected_python}")
    if lock["requires-python"] != expected_python:
        raise ValueError(f"{target['id']} lock does not pin {expected_python}")
    gdal_requirement = next(
        (item for item in project["project"]["dependencies"] if item.lower().startswith("gdal @ ")),
        None,
    )
    if not gdal_requirement or gdal_requirement.split(" @ ", 1)[1] != target["gdal-wheel"]:
        raise ValueError(f"{target['id']} project GDAL URL disagrees with runtime matrix")
    gdal = next(
        (item for item in lock["package"] if _normalized_name(item["name"]) == "gdal"),
        None,
    )
    if gdal is None or gdal.get("source", {}).get("url") != target["gdal-wheel"]:
        raise ValueError(f"{target['id']} lock GDAL URL disagrees with runtime matrix")
    return project_path.parent, lock


def _run_target(target, project_dir, lock):
    result = {
        "id": target["id"],
        "python_requested": target["python"],
        "project": target["project"],
        "lock": target["lock"],
        "status": "failed",
    }
    with tempfile.TemporaryDirectory(prefix=f"ssurgo-uv-{target['id']}-") as temp:
        temporary = Path(temp)
        environment = os.environ.copy()
        environment.update(
            {
                "UV_CACHE_DIR": str(temporary / "cache"),
                "UV_PYTHON_INSTALL_DIR": str(temporary / "python"),
                "UV_PROJECT_ENVIRONMENT": str(temporary / "environment"),
                "UV_PYTHON_PREFERENCE": "only-managed",
                "PIP_CACHE_DIR": str(temporary / "pip-cache"),
            }
        )
        command = [
            "uv",
            "sync",
            "--locked",
            "--no-dev",
            "--no-install-project",
            "--project",
            str(project_dir),
            "--python",
            target["python"],
        ]
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if completed.returncode:
            result["evidence"] = {
                "phase": "uv sync",
                "returncode": completed.returncode,
                "output": completed.stdout[-12000:],
            }
            return result

        python_executable = temporary / "environment" / "Scripts" / "python.exe"
        check_script = (
            "import importlib, importlib.metadata, json, platform, sys; "
            f"mods={REQUIRED_IMPORTS!r}; "
            "[importlib.import_module(name) for name in mods]; "
            "print(json.dumps({'python': platform.python_version(), "
            "'implementation': platform.python_implementation(), "
            "'modules': list(mods), "
            "'versions': {name: importlib.metadata.version(name) "
            "for name in ('numpy', 'pandas', 'GDAL')}}))"
        )
        imported = subprocess.run(
            [str(python_executable), "-c", check_script],
            cwd=ROOT,
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if imported.returncode:
            result["evidence"] = {
                "phase": "imports/version query",
                "returncode": imported.returncode,
                "output": imported.stdout[-12000:],
            }
            return result
        try:
            observed = json.loads(imported.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError) as error:
            result["evidence"] = {"phase": "parse import report", "output": imported.stdout, "error": str(error)}
            return result
        if observed["python"] != target["python"] or observed["implementation"] != "CPython":
            result["evidence"] = {
                "phase": "interpreter version check",
                "expected": f"CPython {target['python']}",
                "observed": observed,
            }
            return result
        locked_versions = {
            _normalized_name(package["name"]): package["version"]
            for package in lock["package"]
            if _normalized_name(package["name"]) in RECORDED_PACKAGES
        }
        installed_versions = {
            _normalized_name(name): version for name, version in observed["versions"].items()
        }
        if installed_versions != locked_versions:
            result["evidence"] = {
                "phase": "installed-vs-locked versions",
                "locked": locked_versions,
                "installed": installed_versions,
            }
            return result
        result.update(
            {
                "status": "passed",
                "python": observed["python"],
                "numpy": observed["versions"]["numpy"],
                "pandas": observed["versions"]["pandas"],
                "gdal": observed["versions"]["GDAL"],
                "imports": observed["modules"],
                "locked_wheel_hashes": {
                    name: _locked_wheel_hashes(lock, name, target["python"])
                    for name in sorted(RECORDED_PACKAGES)
                },
            }
        )
    return result


def main():
    parser = argparse.ArgumentParser(description="Install locked Windows x64 uv runtime targets and verify native imports.")
    parser.add_argument("--all", action="store_true", help="validate every declared target")
    args = parser.parse_args()
    if not args.all:
        parser.error("specify --all to validate every declared target")
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        print("ERROR: runtime targets must be validated on Windows x64", file=sys.stderr)
        return 2
    if shutil.which("uv") is None:
        print("ERROR: uv executable is not on PATH", file=sys.stderr)
        return 2

    try:
        matrix = _read_toml(MATRIX_PATH)
        targets = matrix["targets"]
        by_id = {target["id"]: target for target in targets}
        if len(by_id) != len(targets):
            raise ValueError("runtime matrix contains duplicate target IDs")
        selected_ids = list(by_id)
        results = []
        for target_id in selected_ids:
            target = by_id[target_id]
            project_dir, lock = _validate_target_lock(target)
            results.append(_run_target(target, project_dir, lock))
        successful_versions = {result["python"] for result in results if result["status"] == "passed"}
        report = {"platform": "windows-x86_64", "targets": results}
        try:
            _validate_config(matrix, successful_versions)
        except ValueError as error:
            report["configuration_error"] = str(error)
        print(json.dumps(report, indent=2, sort_keys=True))
        if any(result["status"] != "passed" for result in results) or "configuration_error" in report:
            return 1
        return 0
    except Exception as error:
        print(f"ERROR: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
