"""Build a Windows ZIP with an offline, locked wheelhouse."""

import argparse
import hashlib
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
PROJECT_DIR = PROJECT_ROOT / "experiments" / "uv-runtime"
SOURCE_DIR = PROJECT_ROOT / "Source"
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
        missing_names = ", ".join(f"{name}=={version}" for name, version in sorted(missing))
        raise ValueError(f"Wheelhouse is missing locked distributions: {missing_names}")
    return sorted(path.name for path in Path(wheelhouse).glob("*.whl"))


def build_poc(
    version,
    output_dir,
    project_root=None,
    uv_executable="uv",
    release=False,
):
    project_root = Path(project_root or PROJECT_ROOT).resolve()
    source_dir = project_root / "Source"
    project_dir = project_root / "experiments" / "uv-runtime"
    lock = read_lock(project_dir / "uv.lock")
    expected_version = (project_root / "version.txt").read_text(
        encoding="utf-8"
    ).splitlines()[0]
    if not matches_release_version(expected_version, version):
        raise ValueError(
            f"Version mismatch: requested {version!r}, but version.txt contains "
            f"{expected_version!r}; use the exact version or a supported "
            "alpha, beta, or rc prerelease suffix"
        )

    output_dir = Path(output_dir).resolve()
    if output_dir == source_dir or source_dir in output_dir.parents:
        raise ValueError("The output directory must be outside Source/")
    output_dir.mkdir(parents=True, exist_ok=True)

    build_dir = Path(
        tempfile.mkdtemp(prefix=".uv-runtime-poc-build-", dir=project_root)
    )
    try:
        wheelhouse = build_dir / "wheelhouse"
        wheelhouse.mkdir()
        download_requirements = build_dir / "locked-requirements.txt"
        subprocess.run(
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
                str(download_requirements),
            ],
            cwd=project_root,
            check=True,
        )
        subprocess.run(
            [
                uv_executable,
                "run",
                "--locked",
                "--python",
                "3.12.16",
                "--project",
                str(project_dir),
                "--with",
                "pip",
                "python",
                "-m",
                "pip",
                "download",
                "--only-binary=:all:",
                "--dest",
                str(wheelhouse),
                "--requirement",
                str(download_requirements),
            ],
            cwd=project_root,
            env={
                **os.environ,
                "UV_PROJECT_ENVIRONMENT": str(build_dir / "uv-environment"),
            },
            check=True,
        )
        wheels = verify_wheelhouse(wheelhouse, lock)

        staged_source = build_dir / "Source"
        shutil.copytree(source_dir, staged_source)
        staged_wheelhouse = staged_source / "wheelhouse"
        staged_wheelhouse.mkdir(exist_ok=True)
        for wheel_name in wheels:
            shutil.copy2(wheelhouse / wheel_name, staged_wheelhouse / wheel_name)
        (staged_wheelhouse / "requirements.txt").write_text(
            "\n".join(runtime_requirements(lock)) + "\n",
            encoding="utf-8",
        )

        pyz_path = output_dir / PYZ_NAME
        subprocess.run(
            [
                sys.executable,
                str(staged_source / "package_files.py"),
                str(staged_source),
                str(pyz_path),
            ],
            cwd=project_root,
            check=True,
        )

        if release:
            zip_path = output_dir / f"SSURGO_Portal-{version}.zip"
            readme = project_root / "SSURGO_Portal_README.txt"
            readme_name = readme.name
        else:
            zip_path = output_dir / f"SSURGO_Portal-{version}-uv-runtime-poc.zip"
            readme = project_root / "experiments" / "uv-runtime" / "README.md"
            readme_name = "README.md"
        with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(pyz_path, arcname=PYZ_NAME)
            archive.write(readme, arcname=readme_name)
    finally:
        shutil.rmtree(build_dir)
    return zip_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="version without a tag prefix")
    parser.add_argument(
        "--output-dir",
        required=True,
        help="caller-provided directory outside Source/ for generated package files",
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="build the standard versioned release ZIP instead of the prototype ZIP",
    )
    args = parser.parse_args()
    try:
        build_poc(args.version, args.output_dir, release=args.release)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Package build failed: {error}\n")


if __name__ == "__main__":
    main()
