"""Validate and exercise a self-contained offline runtime package."""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "experiments" / "uv-runtime" / "runtime_matrix.toml"
SMOKE_MARKER = "SSURGO_PORTAL_SMOKE_TEST_OK"
REQUIRED_IMPORTS = ("numpy", "pandas", "osgeo.gdal", "osgeo.ogr", "osgeo.osr")
README_NAMES = {"SSURGO_Portal_README.txt"}
RUNTIME_METADATA = "runtime/ssurgo-runtime.json"


def _read_toml(path):
    with Path(path).open("rb") as stream:
        return tomllib.load(stream)


def _target_map(matrix_path=MATRIX_PATH):
    targets = _read_toml(matrix_path).get("targets", [])
    if not targets or any(
        not target.get("availability", "").startswith("validated:")
        for target in targets
    ):
        raise ValueError("Runtime matrix must contain only validated targets")
    return {target["id"]: target for target in targets}


def _lock_for_target(target):
    lock_path = ROOT / target["lock"]
    lock = _read_toml(lock_path)
    if lock.get("requires-python") != f"=={target['python']}":
        raise ValueError(
            f"{target['id']} lock does not pin exact Python {target['python']}"
        )
    return lock


def _locked_dependencies(lock):
    return {
        package["name"]: package["version"]
        for package in lock["package"]
        if package["source"].get("virtual") is None
    }


def validate_package(package_path, extraction_dir, target_id=None):
    package_path = Path(package_path)
    extraction_dir = Path(extraction_dir)
    targets = _target_map()
    with ZipFile(package_path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Package ZIP contains duplicate members")
        if archive.testzip() is not None:
            raise ValueError("Package ZIP contains a corrupt member")
        if any(Path(name).is_absolute() or ".." in Path(name).parts for name in names):
            raise ValueError("Package ZIP contains an unsafe member path")

        top_level = {name.split("/", 1)[0] for name in names}
        if not {"SSURGO_Portal.pyz", "SSURGO_Portal_README.txt", "runtime", "licenses"} <= top_level:
            raise ValueError(f"Package is missing required content: {sorted(top_level)}")
        if any("wheelhouse/" in name.lower() or Path(name).name.lower() == "uv.exe" for name in names):
            raise ValueError("Offline package must not contain a wheelhouse or uv.exe")
        if "runtime/python.exe" not in names:
            raise ValueError("Package is missing runtime/python.exe")
        if not any(
            name.startswith("runtime/") and name.lower().endswith(".dll")
            for name in names
        ):
            raise ValueError("Package is missing native runtime DLLs")
        if not any(
            name.startswith("runtime/") and name.lower().endswith(".pyd")
            for name in names
        ):
            raise ValueError("Package is missing native Python extension modules")
        if RUNTIME_METADATA not in names:
            raise ValueError(f"Package is missing {RUNTIME_METADATA}")
        if "licenses/Python" not in top_level and not any(
            name.startswith("licenses/Python/") for name in names
        ):
            raise ValueError("Package is missing managed Python license notices")
        if not any(name.startswith("licenses/dependencies/") for name in names):
            raise ValueError("Package is missing dependency license notices")

        pyz_path = extraction_dir / "SSURGO_Portal.pyz"
        extraction_dir.mkdir(parents=True, exist_ok=True)
        with archive.open("SSURGO_Portal.pyz") as source, pyz_path.open("wb") as target:
            shutil.copyfileobj(source, target)
        with ZipFile(pyz_path) as pyz:
            if pyz.testzip() is not None:
                raise ValueError("Nested .pyz contains a corrupt member")
            if "__main__.py" not in pyz.namelist():
                raise ValueError("Nested .pyz is missing __main__.py")
            if any(name.startswith("wheelhouse/") for name in pyz.namelist()):
                raise ValueError("Nested .pyz must not contain a wheelhouse")

        metadata = json.loads(archive.read(RUNTIME_METADATA).decode("utf-8"))
        actual_target_id = metadata.get("target")
        if target_id is not None and actual_target_id != target_id:
            raise ValueError(
                f"Package target {actual_target_id!r} does not match {target_id!r}"
            )
        if actual_target_id not in targets:
            raise ValueError(f"Package identifies unsupported target {actual_target_id!r}")
        target = targets[actual_target_id]
        if metadata.get("python") != target["python"]:
            raise ValueError(
                f"Package metadata Python does not match {target['python']}"
            )
        dependencies = _locked_dependencies(_lock_for_target(target))
        if metadata.get("dependencies") != dependencies:
            raise ValueError("Package dependency versions do not exactly match its lock")
        for member in names:
            if member.startswith("runtime/") and not member.endswith("/"):
                archive.extract(member, extraction_dir)
        runtime_python = extraction_dir / "runtime" / "python.exe"
        return pyz_path, runtime_python, target, metadata


def _child_environment(temp_root, runtime_python, bootstrap_python):
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    paths = [
        runtime_python.parent,
        Path(bootstrap_python).resolve().parent,
        system_root / "System32",
        system_root,
    ]
    path_entries = []
    for path in paths:
        if path.is_dir() and str(path) not in path_entries:
            path_entries.append(str(path))
    child_env = os.environ.copy()
    child_env.update(
        {
            "PATH": os.pathsep.join(path_entries),
            "TEMP": str(temp_root),
            "TMP": str(temp_root),
            "PYTHONNOUSERSITE": "1",
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_NO_INDEX": "1",
            "UV_OFFLINE": "1",
            "HTTP_PROXY": "http://127.0.0.1:9",
            "HTTPS_PROXY": "http://127.0.0.1:9",
            "ALL_PROXY": "http://127.0.0.1:9",
            "NO_PROXY": "",
            "SSURGO_OFFLINE_NETWORK_LOG": str(temp_root / "network-attempts.log"),
        }
    )
    child_env.pop("PYTHONHOME", None)
    child_env.pop("PYTHONPATH", None)
    for executable in ("uv", "uv.exe"):
        if shutil.which(executable, path=child_env["PATH"]):
            raise ValueError(f"Child PATH unexpectedly contains {executable}")
    return child_env


def _check_bootstrap(bootstrap_python):
    result = subprocess.run(
        [
            str(bootstrap_python),
            "-c",
            "import platform,sys; print(platform.python_implementation() + ':' + "
            "'.'.join(map(str, sys.version_info[:3])))",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    try:
        implementation, version = result.stdout.strip().split(":", 1)
        parsed_version = tuple(int(part) for part in version.split("."))
    except (ValueError, TypeError) as error:
        raise ValueError("Controlled bootstrap returned an invalid Python version") from error
    if implementation != "CPython" or parsed_version < (3, 10):
        raise ValueError(
            f"Controlled bootstrap must be CPython 3.10+; got {result.stdout.strip()!r}"
        )


def _run_package_checks(pyz_path, runtime_python, target, temp_root, bootstrap_python):
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise ValueError("Validation requires Windows x64 (AMD64)")
    _check_bootstrap(bootstrap_python)
    site_path = subprocess.run(
        [
            str(runtime_python),
            "-c",
            "import sysconfig; print(sysconfig.get_paths()['purelib'])",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout.strip()
    guard_dir = Path(site_path)
    guard_dir.mkdir(parents=True, exist_ok=True)
    (guard_dir / "sitecustomize.py").write_text(
        "import os, socket\n"
        "from pathlib import Path\n"
        "def _deny(*args, **kwargs):\n"
        "    Path(os.environ['SSURGO_OFFLINE_NETWORK_LOG']).open('a').write("
        "str(args[0] if args else 'network') + '\\n')\n"
        "    raise OSError('network disabled by offline package validator')\n"
        "import json, sys\n"
        "log = Path(os.environ['SSURGO_OFFLINE_NETWORK_LOG'])\n"
        "with log.with_suffix('.processes.jsonl').open('a', encoding='utf-8') as stream:\n"
        "    stream.write(json.dumps({'executable': sys.executable, "
        "'argv': sys.argv}) + '\\n')\n"
        "socket.create_connection = _deny\n"
        "socket.getaddrinfo = _deny\n"
        "socket.gethostbyname = _deny\n"
        "socket.gethostbyaddr = _deny\n"
        "socket.socket.connect = _deny\n"
        "socket.socket.connect_ex = _deny\n"
        "socket.socket.sendto = _deny\n",
        encoding="utf-8",
    )
    child_env = _child_environment(temp_root, runtime_python, bootstrap_python)

    smoke = subprocess.run(
        [str(bootstrap_python), str(pyz_path), "--smoke-test"],
        cwd=temp_root,
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=90,
        check=False,
    )
    if smoke.returncode != 0:
        raise ValueError(
            f".pyz smoke test failed ({smoke.returncode}): "
            f"{smoke.stdout}\n{smoke.stderr}"
        )
    if SMOKE_MARKER not in smoke.stdout:
        raise ValueError(f".pyz smoke test did not print {SMOKE_MARKER}")

    check_script = r"""
import importlib
import importlib.util
import importlib.metadata
import json
import platform
import sys
from pathlib import Path

expected_python = sys.argv[1]
expected_versions = json.loads(sys.argv[2])
sitecustomize = sys.modules.get("sitecustomize")
if sitecustomize is None or not sitecustomize.__file__:
    raise SystemExit("offline network guard did not load in bundled runtime")
modules = ("numpy", "pandas", "osgeo.gdal", "osgeo.ogr", "osgeo.osr")
loaded = {name: importlib.import_module(name) for name in modules}
runtime = Path(sys.executable).resolve().parent
for name, module in loaded.items():
    module_file = getattr(module, "__file__", None)
    if module_file and runtime not in Path(module_file).resolve().parents:
        raise SystemExit(f"{name} imported outside bundled runtime: {module_file}")
versions = {
    name: importlib.metadata.version(name)
    for name in expected_versions
}
if platform.python_implementation() != "CPython" or platform.python_version() != expected_python:
    raise SystemExit(f"unexpected bundled Python: {platform.python_version()}")
if versions != expected_versions:
    raise SystemExit(f"installed dependencies differ from lock: {versions!r}")
if importlib.util.find_spec("uv") is not None:
    raise SystemExit("uv is importable in the bundled runtime")
print(json.dumps({
    "python": platform.python_version(),
    "executable": str(Path(sys.executable).resolve()),
    "versions": versions,
    "gdal_version": loaded["osgeo.gdal"].VersionInfo(),
    "modules": list(modules),
}))
"""
    expected_versions = json.dumps(target["_dependencies"], sort_keys=True)
    imports = subprocess.run(
        [
            str(runtime_python),
            "-c",
            check_script,
            target["python"],
            expected_versions,
        ],
        cwd=temp_root,
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
        check=False,
    )
    if imports.returncode != 0:
        raise ValueError(
            f"bundled runtime imports failed ({imports.returncode}): "
            f"{imports.stdout}\n{imports.stderr}"
        )
    try:
        report = json.loads(imports.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as error:
        raise ValueError(f"Bundled runtime returned invalid import evidence: {imports.stdout}") from error
    if Path(report["executable"]).resolve() != Path(runtime_python).resolve():
        raise ValueError("Dependency imports did not use the packaged runtime executable")
    process_log = Path(child_env["SSURGO_OFFLINE_NETWORK_LOG"]).with_suffix(
        ".processes.jsonl"
    )
    if not process_log.is_file():
        raise ValueError("Offline validation did not record child interpreter launches")
    process_records = [
        json.loads(line)
        for line in process_log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    runtime_smoke = [
        record
        for record in process_records
        if Path(record["executable"]).resolve() == Path(runtime_python).resolve()
        and any(str(pyz_path) in arg for arg in record["argv"])
        and "--smoke-test" in record["argv"]
    ]
    if not runtime_smoke:
        raise ValueError("Smoke test did not execute under the bundled runtime")
    if Path(bootstrap_python).resolve() == Path(runtime_python).resolve():
        raise ValueError("Bootstrap and bundled runtime must be distinct interpreters")
    network_log = Path(child_env["SSURGO_OFFLINE_NETWORK_LOG"])
    if network_log.exists() and network_log.stat().st_size:
        raise ValueError(
            "Offline package attempted network access: "
            + network_log.read_text(encoding="utf-8", errors="replace")
        )
    print(smoke.stdout, end="")
    print(json.dumps(report, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, help="path to the runtime ZIP package")
    parser.add_argument(
        "--target",
        help="expected target ID (otherwise read from the package metadata)",
    )
    parser.add_argument(
        "--bootstrap-python",
        default=sys.executable,
        help="controlled CPython 3.10+ executable used to start the .pyz",
    )
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="ssurgo-uv-validate-") as temp_name:
            temp_root = Path(temp_name)
            extract_dir = temp_root / "extracted"
            pyz_path, runtime_python, target, metadata = validate_package(
                args.package, extract_dir, target_id=args.target
            )
            target["_dependencies"] = metadata["dependencies"]
            print(
                f"Validated {target['id']} package for CPython {target['python']} "
                f"with {len(metadata['dependencies'])} locked dependencies"
            )
            _run_package_checks(
                pyz_path,
                runtime_python,
                target,
                temp_root,
                Path(args.bootstrap_python).resolve(),
            )
    except (OSError, ValueError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Offline runtime validation failed: {error}\n")


if __name__ == "__main__":
    main()
