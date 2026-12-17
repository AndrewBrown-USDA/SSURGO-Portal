"""Provision and hand off to an isolated, application-owned Python runtime."""

import ast
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile


UV_VERSION = "0.13.14"
UV_INSTALLER_URL = f"https://astral.sh/uv/{UV_VERSION}/install.ps1"
MIN_BOOTSTRAP = (3, 10)
MIN_RUNTIME = (3, 11)
HANDOFF_FLAG = "SSURGO_PORTAL_RUNTIME_HANDOFF"
GDAL_RELEASES = (
    ("v2026.11.14", "3.13.3"),
    ("v2025.3.30", "3.10.2"),
)
APP_NAME = "SSURGO-Portal"
VERSION_PATTERN = re.compile(r"^\d+\.\d+(?:\.\d+)?$")


class BootstrapError(RuntimeError):
    """A user-actionable online runtime setup error."""


@dataclass(frozen=True)
class AppPaths:
    root: Path
    tools: Path
    python: Path
    cache: Path
    downloads: Path
    environments: Path

    def environment(self, version, app_version):
        return self.environments / version / app_version


def app_paths(environ=None):
    environ = os.environ if environ is None else environ
    local_app_data = environ.get("LOCALAPPDATA")
    if local_app_data:
        root = Path(local_app_data) / APP_NAME
    elif os.name == "nt":
        raise BootstrapError("LOCALAPPDATA is unavailable; cannot choose an app-owned data path.")
    else:
        root = Path.home() / ".local" / "share" / APP_NAME
    return AppPaths(
        root=root,
        tools=root / "tools" / "uv",
        python=root / "python",
        cache=root / "cache",
        downloads=root / "downloads",
        environments=root / "envs",
    )


def select_python(arguments, prompt=None):
    """Return the chosen managed Python version and application arguments."""
    prompt = input if prompt is None else prompt
    remaining = []
    selected = None
    index = 1 if arguments else 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--python":
            if selected is not None or index + 1 >= len(arguments):
                raise BootstrapError("Use --python <version> exactly once, for example --python 3.14.7.")
            selected = arguments[index + 1]
            index += 2
            continue
        if argument.startswith("--python="):
            if selected is not None:
                raise BootstrapError("Use --python <version> exactly once.")
            selected = argument.partition("=")[2]
            index += 1
            continue
        remaining.append(argument)
        index += 1

    if selected is None:
        selected = prompt("Select managed Python version (3.11 or newer): ").strip()
    if not VERSION_PATTERN.fullmatch(selected or ""):
        raise BootstrapError(
            f"Invalid Python version {selected!r}; use a version such as 3.14.7."
        )
    parts = tuple(int(part) for part in selected.split("."))
    if parts[:2] < MIN_RUNTIME:
        raise BootstrapError(
            "The managed SSURGO Portal runtime must be Python 3.11 or newer."
        )
    return selected, ([arguments[0]] if arguments else []) + remaining


def _parse_matrix_toml(text):
    targets = []
    target = None
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line == "[[targets]]":
            target = {}
            targets.append(target)
        elif target is not None and "=" in line:
            key, value = (part.strip() for part in line.split("=", 1))
            try:
                target[key] = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                continue
    return targets


def _read_matrix(matrix_path=None):
    if matrix_path is None:
        matrix_path = (
            Path(__file__).resolve().parents[1]
            / "experiments"
            / "uv-runtime"
            / "runtime_matrix.toml"
        )
    path = Path(matrix_path)
    if not path.is_file():
        raise BootstrapError(f"Runtime matrix is missing: {path}")
    targets = _parse_matrix_toml(path.read_text(encoding="utf-8"))
    if not targets:
        raise BootstrapError(f"Runtime matrix has no targets: {path}")
    return targets


def target_for_python(
    version, matrix_path=None, wheel_probe=None, matrix_targets=None
):
    """Resolve a validated lock target or a compatible out-of-matrix GDAL wheel."""
    targets = _read_matrix(matrix_path) if matrix_targets is None else matrix_targets
    for target in targets:
        if target.get("python") == version:
            return target

    parts = version.split(".")
    cp_tag = f"cp{parts[0]}{parts[1]}"
    probe = _wheel_exists if wheel_probe is None else wheel_probe
    for release, gdal_version in GDAL_RELEASES:
        wheel_url = (
            "https://github.com/cgohlke/geospatial-wheels/releases/download/"
            f"{release}/gdal-{gdal_version}-{cp_tag}-{cp_tag}-win_amd64.whl"
        )
        if probe(wheel_url):
            return {
                "id": "out-of-matrix",
                "python": version,
                "availability": "compatible resolution; not validated by the runtime matrix",
                "project": None,
                "lock": None,
                "gdal-wheel": wheel_url,
            }
    raise BootstrapError(
        f"Python {version} is outside the validated runtime matrix, and no matching "
        f"Windows x64 GDAL wheel ({cp_tag}) was found. Choose a validated version "
        "or verify that a matching GDAL wheel is available."
    )


def _wheel_exists(url):
    request = Request(url, method="HEAD")
    try:
        with urlopen(request, timeout=20) as response:
            return 200 <= response.status < 400
    except HTTPError as error:
        if error.code == 404:
            return False
        raise BootstrapError(
            f"Could not verify the matching GDAL wheel at {url}: "
            f"HTTP {error.code} {error.reason}"
        ) from error
    except (URLError, OSError) as error:
        raise BootstrapError(
            f"Could not verify the matching GDAL wheel at {url}: {error}"
        ) from error


def _uv_version(executable, runner=None):
    runner = subprocess.run if runner is None else runner
    try:
        result = runner(
            [str(executable), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode:
        return None
    match = re.match(r"^uv\s+(\S+)", result.stdout.strip())
    return match.group(1) if match else None


def _download_installer(path, opener=None):
    opener = urlopen if opener is None else opener
    request = Request(
        UV_INSTALLER_URL,
        headers={"User-Agent": "SSURGO-Portal-online-bootstrap"},
    )
    try:
        with opener(request, timeout=30) as response:
            content = response.read()
    except (HTTPError, URLError, OSError) as error:
        raise BootstrapError(
            f"Could not download Astral's pinned uv {UV_VERSION} installer: {error}"
        ) from error
    path.write_bytes(content)


def _install_uv(tools, runner=None, downloader=None):
    if os.name != "nt":
        raise BootstrapError("Automatic uv installation is supported only on Windows.")
    tools = Path(tools).resolve()
    tools.mkdir(parents=True, exist_ok=True)
    runner = subprocess.run if runner is None else runner
    download = _download_installer if downloader is None else downloader
    try:
        with tempfile.TemporaryDirectory(prefix="uv-installer-", dir=tools) as temporary:
            script = Path(temporary) / f"install-uv-{UV_VERSION}.ps1"
            download(script)
            environment = dict(os.environ)
            environment["UV_UNMANAGED_INSTALL"] = str(tools)
            command = [
                "powershell.exe",
                "-NoProfile",
                "-File",
                str(script),
            ]
            result = runner(
                command,
                capture_output=True,
                text=True,
                timeout=180,
                env=environment,
            )
    except (OSError, subprocess.SubprocessError) as error:
        raise BootstrapError(
            f"Astral's pinned uv installer could not run: {error}. "
            "Check endpoint policy and retry; no policy bypass was attempted."
        ) from error
    if result.returncode:
        detail = (result.stderr or result.stdout or "").strip()
        raise BootstrapError(
            f"Astral's pinned uv {UV_VERSION} installer failed "
            f"(possibly blocked by execution policy or endpoint controls): "
            f"{detail or f'exit status {result.returncode}'}. "
            "No policy bypass was attempted."
        )
    executable = tools / "uv.exe"
    if not executable.is_file():
        raise BootstrapError(
            f"Astral's installer completed but did not create the expected app-local "
            f"uv executable: {executable}"
        )
    return executable


def find_uv(tools, runner=None, downloader=None, which=None):
    """Reuse only an accessible pinned uv; otherwise install it app-locally."""
    tools = Path(tools).resolve()
    candidates = [tools / "uv.exe", tools / "uv"]
    which = shutil.which if which is None else which
    accessible = which("uv")
    if accessible:
        candidates.append(Path(accessible).resolve())
    seen = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in seen or not candidate.is_file():
            continue
        seen.add(candidate)
        if _uv_version(candidate, runner=runner) == UV_VERSION:
            return candidate

    executable = _install_uv(tools, runner=runner, downloader=downloader)
    if _uv_version(executable, runner=runner) != UV_VERSION:
        raise BootstrapError(
            f"The app-local uv installer did not provide the required version {UV_VERSION}."
        )
    return executable.resolve()


def _read_package_metadata(pyz_path):
    try:
        with zipfile.ZipFile(pyz_path) as package:
            return json.loads(package.read("online_metadata.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        pass
    root = Path(__file__).resolve().parents[1]
    version_file = root / "version.txt"
    matrix_file = root / "experiments" / "uv-runtime" / "runtime_matrix.toml"
    if not version_file.is_file():
        raise BootstrapError("Online package metadata is missing its application version.")
    return {
        "app_version": version_file.read_text(encoding="utf-8").splitlines()[0].strip(),
        "targets": _read_matrix(matrix_file),
    }


@contextmanager
def _project_for_target(pyz_path, target, paths):
    package_project = target.get("package-project")
    package_lock = target.get("package-lock")
    if not package_project or not package_lock:
        project = Path(__file__).resolve().parents[1] / target["project"]
        yield project
        return

    paths.downloads.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pyz_path) as package:
        project_content = package.read(package_project)
        lock_content = package.read(package_lock)
    with tempfile.TemporaryDirectory(
        prefix=f"uv-lock-{target['id']}-", dir=paths.downloads
    ) as temporary:
        project = Path(temporary)
        (project / "pyproject.toml").write_bytes(project_content)
        (project / "uv.lock").write_bytes(lock_content)
        yield project


def provision_runtime(version, pyz_path, paths=None, runner=None, wheel_probe=None):
    """Install the selected managed interpreter and locked or resolved dependencies."""
    paths = app_paths() if paths is None else paths
    runner = subprocess.run if runner is None else runner
    metadata = _read_package_metadata(pyz_path)
    target = target_for_python(
        version,
        wheel_probe=wheel_probe,
        matrix_targets=metadata.get("targets"),
    )
    uv = find_uv(paths.tools, runner=runner)
    env_path = paths.environment(version, metadata["app_version"])
    paths.cache.mkdir(parents=True, exist_ok=True)
    paths.python.mkdir(parents=True, exist_ok=True)
    env_path.parent.mkdir(parents=True, exist_ok=True)
    managed_python_args = [
        "python",
        "install",
        "--install-dir",
        str(paths.python),
        version,
    ]
    try:
        _run_uv(uv, managed_python_args, paths, env_path, runner)
    except BootstrapError as error:
        if target.get("id") == "out-of-matrix":
            raise BootstrapError(
                f"Python {version} is not supported by the managed runtime "
                f"installer: {error}"
            ) from error
        raise
    find_result = _run_uv(
        uv,
        ["python", "find", "--managed-python", version],
        paths,
        env_path,
        runner,
    )
    managed_python = Path(find_result.stdout.strip()).resolve()
    if not managed_python.is_file():
        raise BootstrapError(
            f"uv installed Python {version} but did not return a usable managed interpreter."
        )

    if target.get("lock"):
        with _project_for_target(pyz_path, target, paths) as project:
            _run_uv(
                uv,
                [
                    "sync",
                    "--locked",
                    "--project",
                    str(project),
                    "--python",
                    str(managed_python),
                ],
                paths,
                env_path,
                runner,
            )
    else:
        try:
            _run_uv(
                uv,
                [
                    "venv",
                    "--allow-existing",
                    "--python",
                    str(managed_python),
                    str(env_path),
                ],
                paths,
                env_path,
                runner,
            )
            env_python = env_path / "Scripts" / "python.exe"
            requirements = [
                "bottle==0.12.19",
                "jsonschema",
                "requests",
                "dbf",
                "numpy",
                "psutil",
                "pandas",
                "openpyxl",
                f"GDAL @ {target['gdal-wheel']}",
            ]
            _run_uv(
                uv,
                ["pip", "install", "--python", str(env_python), *requirements],
                paths,
                env_path,
                runner,
            )
        except BootstrapError as error:
            raise BootstrapError(
                f"Python {version} could not resolve and install compatible "
                f"application dependencies or GDAL: {error}"
            ) from error

    environment_python = env_path / "Scripts" / "python.exe"
    if not environment_python.is_file():
        raise BootstrapError(
            f"uv did not create the app-owned environment interpreter: {environment_python}"
        )
    return environment_python.resolve()


def _run_uv(uv, arguments, paths, env_path, runner):
    env = dict(os.environ)
    env.update(
        {
            "UV_CACHE_DIR": str(paths.cache),
            "UV_PYTHON_INSTALL_DIR": str(paths.python),
            "UV_PROJECT_ENVIRONMENT": str(env_path),
        }
    )
    try:
        result = runner(
            [str(uv), *arguments],
            capture_output=True,
            text=True,
            timeout=1800,
            cwd=os.getcwd(),
            env=env,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise BootstrapError(f"uv command failed: {error}") from error
    if result.returncode:
        detail = (result.stderr or result.stdout or "").strip()
        raise BootstrapError(
            f"uv command {arguments[0]!r} failed: "
            f"{detail or f'exit status {result.returncode}'}"
        )
    return result


def bootstrap(arguments=None, pyz_path=None):
    """Provision and run an online pyz; return None when legacy handoff should proceed."""
    arguments = list(sys.argv if arguments is None else arguments)
    if not arguments:
        return None
    pyz_path = Path(pyz_path or arguments[0]).resolve()
    if pyz_path.suffix.lower() != ".pyz" or os.environ.get(HANDOFF_FLAG) == "1":
        return None
    if tuple(sys.version_info[:2]) < MIN_BOOTSTRAP:
        print("SSURGO Portal online bootstrap requires Python 3.10 or newer.")
        return 1

    bundled_runtime = pyz_path.parent / "runtime" / "python.exe"
    if bundled_runtime.is_file():
        return None

    try:
        version, app_arguments = select_python(arguments)
        paths = app_paths()
        environment_python = provision_runtime(version, pyz_path, paths=paths)
        environment = dict(os.environ)
        environment[HANDOFF_FLAG] = "1"
        return subprocess.run(
            [str(environment_python), str(pyz_path), *app_arguments[1:]],
            cwd=os.getcwd(),
            env=environment,
        ).returncode
    except BootstrapError as error:
        print(f"SSURGO Portal online setup failed: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(bootstrap())
