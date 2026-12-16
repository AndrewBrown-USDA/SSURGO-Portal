"""Build a self-contained Windows ZIP for one validated uv runtime target."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MATRIX_PATH = Path(__file__).with_name("runtime_matrix.toml")
PYZ_NAME = "SSURGO_Portal.pyz"
NORMALIZE = re.compile(r"[-_.]+")
PRERELEASE_SUFFIX = re.compile(
    r"-(?:alpha|beta|rc)[.-]?\d+(?:\.\d+)*",
    re.IGNORECASE,
)


def _normalize(value):
    return NORMALIZE.sub("-", value).lower()


def matches_release_version(release_version, requested_version):
    if requested_version == release_version:
        return True
    if not requested_version.startswith(release_version):
        return False
    return (
        PRERELEASE_SUFFIX.fullmatch(requested_version[len(release_version) :])
        is not None
    )


def read_lock(lock_path):
    with Path(lock_path).open("rb") as lock_file:
        return tomllib.load(lock_file)


def runtime_requirements(lock):
    return [
        f"{package['name']}=={package['version']}"
        for package in lock["package"]
        if package["source"].get("virtual") is None
    ]


def verify_wheelhouse(wheelhouse, lock):
    expected = {
        (_normalize(package["name"]), _normalize(package["version"])): {
            entry["hash"].removeprefix("sha256:")
            for entry in package.get("wheels", [])
            if entry["hash"].startswith("sha256:")
        }
        for package in lock["package"]
        if package["source"].get("virtual") is None
    }
    found = set()
    for wheel_path in Path(wheelhouse).glob("*.whl"):
        filename_parts = wheel_path.name.split("-")
        if len(filename_parts) < 5:
            raise ValueError(f"Unrecognized wheel filename: {wheel_path.name}")
        key = (_normalize(filename_parts[0]), _normalize(filename_parts[1]))
        if key not in expected:
            raise ValueError(f"Wheel is not present in the lock: {wheel_path.name}")
        digest = hashlib.sha256(wheel_path.read_bytes()).hexdigest()
        if digest not in expected[key]:
            raise ValueError(f"Wheel hash does not match uv.lock: {wheel_path.name}")
        found.add(key)

    missing = set(expected) - found
    if missing:
        missing_names = ", ".join(
            f"{name}=={version}" for name, version in sorted(missing)
        )
        raise ValueError(f"Wheelhouse is missing locked distributions: {missing_names}")
    return sorted(path.name for path in Path(wheelhouse).glob("*.whl"))


def read_targets(matrix_path=MATRIX_PATH):
    with Path(matrix_path).open("rb") as matrix_file:
        matrix = tomllib.load(matrix_file)
    targets = matrix.get("targets", [])
    supported = [target for target in targets if target.get("availability", "").startswith("validated:")]
    if not targets or len(supported) != len(targets):
        raise ValueError("Runtime matrix must contain only validated targets")
    if len({target["id"] for target in targets}) != len(targets):
        raise ValueError("Runtime matrix contains duplicate target IDs")
    return {target["id"]: target for target in targets}


def _run(command, cwd, env):
    subprocess.run(
        command,
        cwd=cwd,
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _python_installation(python_install_dir, version):
    candidates = sorted(python_install_dir.glob("*/python.exe"))
    for executable in candidates:
        result = subprocess.run(
            [
                str(executable),
                "-c",
                "import platform; print(platform.python_implementation() + ':' + "
                "platform.python_version())",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        if result.stdout.strip() == f"CPython:{version}":
            return executable
    raise ValueError(f"uv did not install CPython {version} into staging")


def _copy_python_runtime(python_executable, runtime_dir):
    source_dir = python_executable.parent
    shutil.copytree(source_dir, runtime_dir)
    copied_python = runtime_dir / "python.exe"
    if not copied_python.is_file():
        raise ValueError(f"Managed runtime is missing {copied_python}")
    return copied_python


def _copy_python_license_notices(python_executable, license_dir):
    found = False
    for path in python_executable.parent.rglob("*"):
        if path.is_file() and re.search(r"licen[cs]e|copying|notice", path.name, re.I):
            relative = path.relative_to(python_executable.parent)
            target = license_dir / "Python" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            found = True
    if not found:
        raise ValueError("Managed Python installation contains no license notice")


def _copy_dependency_license_notices(runtime_dir, license_dir):
    found = 0
    for dist_info in runtime_dir.rglob("*.dist-info"):
        for path in dist_info.rglob("*"):
            if not path.is_file():
                continue
            if not re.search(r"licen[cs]e|copying|notice", path.name, re.I):
                continue
            relative = path.relative_to(dist_info)
            target = license_dir / "dependencies" / dist_info.name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            found += 1
    if not found:
        raise ValueError("Installed dependencies contain no license notices")


def build_poc(
    target_id,
    output_dir,
    project_root=None,
    uv_executable="uv",
    release=False,
):
    project_root = Path(project_root or PROJECT_ROOT).resolve()
    source_dir = project_root / "Source"
    targets = read_targets(project_root / "experiments" / "uv-runtime" / "runtime_matrix.toml")
    if target_id not in targets:
        versions = {target["python"]: key for key, target in targets.items()}
        target_id = versions.get(str(target_id), target_id)
    if target_id not in targets:
        raise ValueError(
            f"Unsupported runtime target {target_id!r}; choose from {', '.join(targets)}"
        )
    target = targets[target_id]
    project_dir = project_root / target["project"]
    lock_path = project_root / target["lock"]
    lock = read_lock(lock_path)
    if lock["requires-python"] != f"=={target['python']}":
        raise ValueError(f"{target_id} lock does not pin CPython {target['python']}")

    expected_version = (project_root / "version.txt").read_text(
        encoding="utf-8"
    ).splitlines()[0]
    version = expected_version
    if not matches_release_version(expected_version, version):
        raise ValueError(f"Version mismatch: {version!r} != {expected_version!r}")

    output_dir = Path(output_dir).resolve()
    if output_dir == source_dir or source_dir in output_dir.parents:
        raise ValueError("The output directory must be outside Source/")
    output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f"ssurgo-uv-{target_id}-") as temp_name:
        staging = Path(temp_name)
        python_install_dir = staging / "python-install"
        runtime_dir = staging / "runtime"
        env = {
            **os.environ,
            "UV_CACHE_DIR": str(staging / "cache"),
            "UV_PYTHON_INSTALL_DIR": str(python_install_dir),
            "UV_PROJECT_ENVIRONMENT": str(staging / "uv-project-environment"),
            "UV_PYTHON_PREFERENCE": "only-managed",
            "PIP_CACHE_DIR": str(staging / "pip-cache"),
            "UV_NO_PROGRESS": "1",
        }
        _run(
            [
                uv_executable,
                "python",
                "install",
                "--install-dir",
                str(python_install_dir),
                "--no-bin",
                target["python"],
            ],
            project_root,
            env,
        )
        installed_python = _python_installation(python_install_dir, target["python"])
        runtime_python = _copy_python_runtime(installed_python, runtime_dir)

        requirements_path = staging / "locked-requirements.txt"
        _run(
            [
                uv_executable,
                "export",
                "--locked",
                "--format",
                "requirements-txt",
                "--no-emit-project",
                "--project",
                str(project_dir),
                "--output-file",
                str(requirements_path),
            ],
            project_root,
            env,
        )
        _run(
            [
                uv_executable,
                "pip",
                "sync",
                "--system",
                "--break-system-packages",
                "--python",
                str(runtime_python),
                "--require-hashes",
                "--only-binary",
                ":all:",
                str(requirements_path),
            ],
            project_root,
            env,
        )

        staged_source = staging / "Source"
        shutil.copytree(source_dir, staged_source)
        pyz_path = staging / PYZ_NAME
        _run(
            [
                sys.executable,
                str(staged_source / "package_files.py"),
                str(staged_source),
                str(pyz_path),
            ],
            project_root,
            env,
        )

        license_dir = staging / "licenses"
        _copy_python_license_notices(runtime_python, license_dir)
        _copy_dependency_license_notices(runtime_dir, license_dir)
        metadata = {
            "target": target_id,
            "python": target["python"],
            "dependencies": {
                package["name"]: package["version"]
                for package in lock["package"]
                if package["source"].get("virtual") is None
            },
        }
        (runtime_dir / "ssurgo-runtime.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        if release:
            zip_path = output_dir / f"SSURGO_Portal-{version}-{target_id}.zip"
            readme = project_root / "SSURGO_Portal_README.txt"
            readme_name = readme.name
        else:
            zip_path = output_dir / f"SSURGO_Portal-{version}-{target_id}-offline.zip"
            readme = project_root / "SSURGO_Portal_README.txt"
            readme_name = readme.name
        with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(pyz_path, arcname=PYZ_NAME)
            archive.write(readme, arcname=readme_name)
            for root_name, root_path in (
                ("runtime", runtime_dir),
                ("licenses", license_dir),
            ):
                for path in root_path.rglob("*"):
                    if path.is_file():
                        archive.write(path, arcname=path.relative_to(staging).as_posix())
    return zip_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="validated target ID or exact Python version")
    parser.add_argument(
        "--output-dir",
        required=True,
        help="caller-provided directory outside Source/ for generated package files",
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="use a release-style target ZIP filename",
    )
    args = parser.parse_args()
    try:
        result = build_poc(args.target, args.output_dir, release=args.release)
        print(result)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Package build failed: {error}\n")


if __name__ == "__main__":
    main()
