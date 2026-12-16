"""Build a versioned SSURGO Portal ZIP from the source tree."""

import argparse
import ast
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYZ_NAME = "SSURGO_Portal.pyz"


def configured_gdal_wheel_path(source_dir):
    """Resolve the GDAL wheel configured for a supported Python runtime."""
    config_path = source_dir / "config.py"
    config_tree = ast.parse(config_path.read_text(encoding="utf-8"))
    config_assignment = next(
        (
            statement
            for statement in config_tree.body
            if isinstance(statement, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "static_config"
                for target in statement.targets
            )
        ),
        None,
    )
    if config_assignment is None or not isinstance(config_assignment.value, ast.Dict):
        raise ValueError(f"Unable to read static_config from {config_path}")

    supported_versions = ()
    gdal_wheels = {}
    for key_node, value_node in zip(
        config_assignment.value.keys, config_assignment.value.values
    ):
        if not isinstance(key_node, ast.Constant):
            continue
        if key_node.value == "supportedPythonVersions":
            supported_versions = ast.literal_eval(value_node)
        elif key_node.value == "gdalWheel":
            gdal_wheels = ast.literal_eval(value_node)

    for version in supported_versions:
        if version in gdal_wheels:
            configured_path = Path(gdal_wheels[version])
            if not configured_path.is_absolute():
                configured_path = source_dir / configured_path
            return configured_path.resolve()

    raise ValueError(
        f"No GDAL wheel is configured for supported Python versions in {config_path}"
    )


def build_release_package(version, output_dir, project_root=None):
    """Build the .pyz and its versioned wrapper ZIP in output_dir."""
    project_root = Path(project_root or PROJECT_ROOT).resolve()
    source_dir = project_root / "Source"
    packager = source_dir / "package_files.py"
    readme = project_root / "SSURGO_Portal_README.txt"
    expected_version = (project_root / "version.txt").read_text(
        encoding="utf-8"
    ).splitlines()[0]
    if version != expected_version:
        raise ValueError(
            f"Version mismatch: requested {version!r}, "
            f"but version.txt contains {expected_version!r}"
        )

    output_dir = Path(output_dir).resolve()
    if (
        output_dir == source_dir.resolve()
        or source_dir.resolve() in output_dir.parents
    ):
        raise ValueError("The output directory must be outside Source/")
    wheel_path = configured_gdal_wheel_path(source_dir)
    if not wheel_path.is_file():
        raise FileNotFoundError(f"Configured GDAL wheel is missing: {wheel_path}")
    output_dir.mkdir(parents=True, exist_ok=True)

    pyz_path = output_dir / PYZ_NAME
    subprocess.run(
        [sys.executable, str(packager), str(source_dir.resolve()), str(pyz_path)],
        cwd=str(project_root),
        check=True,
    )

    zip_path = output_dir / f"SSURGO_Portal-{version}.zip"
    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
        archive.write(pyz_path, arcname=PYZ_NAME)
        archive.write(readme, arcname=readme.name)
    return zip_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--version", required=True, help="version without the v tag prefix"
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        help="directory outside Source/ for generated package files",
    )
    args = parser.parse_args()
    try:
        build_release_package(args.version, args.output_dir)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Package build failed: {error}\n")


if __name__ == "__main__":
    main()
