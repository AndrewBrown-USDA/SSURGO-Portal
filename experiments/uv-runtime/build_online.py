"""Build an online zipapp bootstrap with the validated lock inputs."""

import argparse
import json
from pathlib import Path
import shutil
import tempfile
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PYZ_PREFIX = "SSURGO_Portal-"


def build_online(output_dir, project_root=None):
    root = Path(project_root or PROJECT_ROOT).resolve()
    source_dir = root / "Source"
    matrix_path = root / "experiments" / "uv-runtime" / "runtime_matrix.toml"
    version_path = root / "version.txt"
    app_version = version_path.read_text(encoding="utf-8").splitlines()[0].strip()
    matrix = tomllib.loads(matrix_path.read_text(encoding="utf-8"))
    targets = []

    output_dir = Path(output_dir).resolve()
    if output_dir == source_dir or source_dir in output_dir.parents:
        raise ValueError("The output directory must be outside Source/.")
    output_dir.mkdir(parents=True, exist_ok=True)
    pyz_path = output_dir / f"{PYZ_PREFIX}{app_version}.pyz"
    if pyz_path.exists():
        raise FileExistsError(f"Refusing to overwrite an existing package: {pyz_path}")

    with tempfile.TemporaryDirectory(prefix="ssurgo-online-build-") as temporary:
        staging = Path(temporary)
        for target in matrix["targets"]:
            copied_target = dict(target)
            project_archive_path = f"online-locks/{target['id']}/pyproject.toml"
            lock_archive_path = f"online-locks/{target['id']}/uv.lock"
            copied_target["package-project"] = project_archive_path
            copied_target["package-lock"] = lock_archive_path
            targets.append(copied_target)
            project_path = root / target["project"]
            lock_path = root / target["lock"]
            if not project_path.is_file() or not lock_path.is_file():
                raise FileNotFoundError(
                    f"Missing validated project or lock for {target['id']}: "
                    f"{project_path} / {lock_path}"
                )
            archive_project = staging / project_archive_path
            archive_lock = staging / lock_archive_path
            archive_project.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project_path, archive_project)
            shutil.copyfile(lock_path, archive_lock)

        metadata = {
            "app_version": app_version,
            "targets": targets,
        }
        source_stage = staging / "source"
        shutil.copytree(
            source_dir,
            source_stage,
            ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", ".vscode", "wheelhouse"
            ),
        )
        (source_stage / "online_metadata.json").write_text(
            json.dumps(metadata, separators=(",", ":")),
            encoding="utf-8",
        )

        with ZipFile(pyz_path, "w", compression=ZIP_DEFLATED) as package:
            for path in source_stage.rglob("*"):
                if path.is_file():
                    package.write(path, path.relative_to(source_stage).as_posix())
            for path in staging.glob("online-locks/**/*.toml"):
                package.write(path, path.relative_to(staging).as_posix())
            for path in staging.glob("online-locks/**/*.lock"):
                package.write(path, path.relative_to(staging).as_posix())

    return pyz_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        required=True,
        help="unique output directory outside Source/ for the generated .pyz",
    )
    arguments = parser.parse_args()
    try:
        package = build_online(arguments.output_dir)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Online package build failed: {error}\n")
    print(package)


if __name__ == "__main__":
    main()
