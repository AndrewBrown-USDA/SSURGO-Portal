"""Validate and exercise the offline uv-runtime package."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "experiments" / "uv-runtime" / "uv.lock"
OUTER_MEMBERS = {"SSURGO_Portal.pyz", "README.md"}
RELEASE_OUTER_MEMBERS = {
    "SSURGO_Portal.pyz",
    "SSURGO_Portal_README.txt",
}
SMOKE_MARKER = "SSURGO_PORTAL_SMOKE_TEST_OK"
OFFLINE_MARKER = "SSURGO_PORTAL_OFFLINE_INSTALL_OK"
NORMALIZE = re.compile(r"[-_.]+")


def _normalize(value):
    return NORMALIZE.sub("-", value).lower()


def _expected_wheels(lock):
    expected = {}
    for package in lock["package"]:
        if package["source"].get("virtual") is not None:
            continue
        key = (_normalize(package["name"]), _normalize(package["version"]))
        hashes = {
            entry["hash"].removeprefix("sha256:").lower()
            for entry in package.get("wheels", [])
            if entry["hash"].startswith("sha256:")
        }
        if not hashes:
            raise ValueError(f"No locked wheel hashes for {package['name']}=={package['version']}")
        expected[key] = hashes
    if not expected:
        raise ValueError("uv.lock contains no runtime wheel packages")
    return expected


def _wheel_key(filename, expected):
    normalized_name = _normalize(Path(filename).name[:-4])
    matches = [
        key for key in expected
        if normalized_name.startswith(f"{key[0]}-{key[1]}-")
    ]
    if len(matches) != 1:
        raise ValueError(f"Wheel is not uniquely represented in uv.lock: {filename}")
    return matches[0]


def validate_nested_pyz(pyz_path, lock):
    expected = _expected_wheels(lock)
    found = {}
    with ZipFile(pyz_path) as archive:
        members = archive.namelist()
        if archive.testzip() is not None:
            raise ValueError("Nested .pyz contains a corrupt member")
        if "__main__.py" not in members:
            raise ValueError("Nested .pyz is missing __main__.py")

        wheelhouse_members = [
            member for member in members if member.startswith("wheelhouse/")
        ]
        requirements_member = "wheelhouse/requirements.txt"
        if requirements_member not in wheelhouse_members:
            raise ValueError("Nested .pyz is missing wheelhouse/requirements.txt")

        for member in wheelhouse_members:
            if member == requirements_member:
                continue
            if member.count("/") != 1 or not member.lower().endswith(".whl"):
                raise ValueError(f"Unexpected wheelhouse member: {member}")
            key = _wheel_key(member, expected)
            if key in found:
                raise ValueError(f"Duplicate locked wheel for {key[0]}=={key[1]}")
            digest = hashlib.sha256(archive.read(member)).hexdigest()
            if digest not in expected[key]:
                raise ValueError(f"Wheel hash does not match uv.lock: {member}")
            found[key] = member

        missing = set(expected) - set(found)
        if missing:
            names = ", ".join(f"{name}=={version}" for name, version in sorted(missing))
            raise ValueError(f"Nested .pyz is missing locked wheels: {names}")

        requirements = archive.read(requirements_member).decode("utf-8").splitlines()
        if len(requirements) != len(set(requirements)):
            raise ValueError("Wheelhouse requirements contain duplicate entries")
        actual_requirements = set()
        for line in requirements:
            parts = line.split("==")
            if len(parts) != 2 or not all(parts):
                raise ValueError(f"Invalid wheelhouse requirement: {line!r}")
            actual_requirements.add((_normalize(parts[0]), _normalize(parts[1])))
        if actual_requirements != set(expected):
            raise ValueError("Wheelhouse requirements do not exactly match uv.lock")

    return found


def validate_package(package_path, extraction_dir, lock, release=False):
    package_path = Path(package_path)
    with ZipFile(package_path) as outer:
        names = outer.namelist()
        expected_members = RELEASE_OUTER_MEMBERS if release else OUTER_MEMBERS
        if len(names) != len(expected_members) or set(names) != expected_members:
            raise ValueError(f"Unexpected outer ZIP members: {names}")
        if outer.testzip() is not None:
            raise ValueError("Outer ZIP contains a corrupt member")
        pyz_path = Path(extraction_dir) / "SSURGO_Portal.pyz"
        with outer.open("SSURGO_Portal.pyz") as source, pyz_path.open("wb") as target:
            shutil.copyfileobj(source, target)
    return pyz_path, validate_nested_pyz(pyz_path, lock)


def _child_path(venv_python):
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    candidates = [
        Path(venv_python).parent,
        Path(sys.executable).resolve().parent,
        system_root / "System32",
        system_root,
    ]
    entries = []
    for candidate in candidates:
        if candidate.is_dir() and str(candidate) not in entries:
            entries.append(str(candidate))
    path_value = os.pathsep.join(entries)
    for executable in ("uv", "uv.exe"):
        if shutil.which(executable, path=path_value):
            raise ValueError(f"Child PATH unexpectedly contains {executable}")
    return path_value


def _is_within_path(path, root):
    candidate = Path(os.path.abspath(path))
    root = Path(os.path.abspath(root))
    while True:
        try:
            if os.path.samefile(candidate, root):
                return True
        except OSError:
            pass
        parent = candidate.parent
        if parent == candidate:
            return False
        candidate = parent


CHILD_SCRIPT = r"""
import os
from pathlib import Path
import shutil
import sys
import tempfile

pyz_path = Path(sys.argv[1]).resolve()
sys.argv = [str(pyz_path)]
if shutil.which("uv") or shutil.which("uv.exe"):
    raise SystemExit("uv executable is visible on the offline child PATH")
sys.path.insert(0, str(pyz_path))
from utilities import initializer

real_run_sub = initializer.RunChild.runSub
captured = []
def checked_run_sub(command, verbose, stdinString=None):
    if not isinstance(command, list):
        raise SystemExit("offline pip command was not passed as an argument list")
    if command[:5] != [sys.executable, "-m", "pip", "install", "--no-index"]:
        raise SystemExit(f"pip command is not offline: {command!r}")
    if "--find-links" not in command:
        raise SystemExit(f"pip command is missing --find-links: {command!r}")
    links_index = command.index("--find-links")
    links_path = Path(command[links_index + 1])
    temp_root = Path(tempfile.gettempdir()).resolve()
    candidate = Path(os.path.abspath(links_path))
    root = Path(os.path.abspath(temp_root))
    within_temp = False
    while True:
        try:
            if os.path.samefile(candidate, root):
                within_temp = True
                break
        except OSError:
            pass
        parent = candidate.parent
        if parent == candidate:
            break
        candidate = parent
    if (
        not links_path.is_dir()
        or not links_path.name.startswith("ssurgo-wheelhouse-")
        or not within_temp
    ):
        raise SystemExit(f"--find-links is not a temporary local directory: {links_path}")
    captured.append(command)
    return real_run_sub(command, verbose, stdinString)

initializer.RunChild.runSub = checked_run_sub
status, message = initializer.installLibrariesFromWheelhouse(False)
if not status:
    raise SystemExit(f"packaged initializer failed: {message}")
if len(captured) != 1:
    raise SystemExit(f"expected one offline pip invocation, saw {len(captured)}")
from osgeo import gdal, ogr, osr
print(f"GDAL_VERSION={gdal.VersionInfo()}")
print("SSURGO_PORTAL_OFFLINE_INSTALL_OK")
"""


def _run_package_checks(pyz_path, temp_root):
    if sys.version_info[:3] != (3, 12, 16):
        raise ValueError(
            "Validation requires CPython 3.12.16; "
            f"current interpreter is {platform.python_version()}"
        )
    if sys.platform != "win32" or platform.machine().lower() != "amd64":
        raise ValueError("Validation requires Windows x64 (AMD64)")

    venv_dir = Path(temp_root) / "venv"
    subprocess.run(
        [sys.executable, "-m", "venv", str(venv_dir)],
        check=True,
        timeout=120,
    )
    venv_python = venv_dir / "Scripts" / "python.exe"
    if not venv_python.is_file():
        raise ValueError(f"Fresh virtual environment is missing its interpreter: {venv_python}")

    child_env = os.environ.copy()
    child_env["PATH"] = _child_path(venv_python)
    child_env["TEMP"] = str(temp_root)
    child_env["TMP"] = str(temp_root)
    child_env["PYTHONNOUSERSITE"] = "1"
    child_env["PIP_CONFIG_FILE"] = os.devnull
    child_env.pop("PYTHONPATH", None)
    child_env.pop("PYTHONHOME", None)

    smoke = subprocess.run(
        [str(venv_python), str(pyz_path), "--smoke-test"],
        cwd=temp_root,
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
        check=False,
    )
    if smoke.returncode != 0:
        raise ValueError(f".pyz smoke test failed ({smoke.returncode}): {smoke.stderr}")
    if SMOKE_MARKER not in smoke.stdout:
        raise ValueError(f".pyz smoke test did not print {SMOKE_MARKER}")

    offline = subprocess.run(
        [str(venv_python), "-c", CHILD_SCRIPT, str(pyz_path)],
        cwd=temp_root,
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=900,
        check=False,
    )
    if offline.returncode != 0:
        raise ValueError(
            f"offline packaged initializer failed ({offline.returncode}): "
            f"{offline.stdout}\n{offline.stderr}"
        )
    if OFFLINE_MARKER not in offline.stdout:
        raise ValueError(f"offline install did not print {OFFLINE_MARKER}")
    print(smoke.stdout, end="")
    print(offline.stdout, end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, help="path to the runtime ZIP package")
    parser.add_argument(
        "--release",
        action="store_true",
        help="validate the standard release ZIP member names",
    )
    args = parser.parse_args()
    try:
        with LOCK_PATH.open("rb") as lock_file:
            lock = tomllib.load(lock_file)
        with tempfile.TemporaryDirectory(prefix="ssurgo-uv-ci-") as temp_root:
            pyz_path, wheels = validate_package(
                args.package, temp_root, lock, release=args.release
            )
            print(f"Validated {len(wheels)} locked wheel hashes")
            _run_package_checks(pyz_path, temp_root)
    except (OSError, ValueError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Offline runtime validation failed: {error}\n")


if __name__ == "__main__":
    main()
