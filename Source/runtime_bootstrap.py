"""Standard-library-only handoff from the zipapp to its adjacent Python runtime."""

import os
from pathlib import Path
import subprocess
import sys


HANDOFF_FLAG = "SSURGO_PORTAL_RUNTIME_HANDOFF"
MINIMUM_RUNTIME = (3, 11)
RUNTIME_DIRECTORY = "runtime"
WINDOWS_RUNTIME = "python.exe"
POSIX_RUNTIME = os.path.join("bin", "python3")


def _runtime_executable(pyz_path):
    runtime_directory = Path(pyz_path).resolve().parent / RUNTIME_DIRECTORY
    executable = runtime_directory / (
        WINDOWS_RUNTIME if os.name == "nt" else POSIX_RUNTIME
    )
    return executable if executable.is_file() else None


def _runtime_version(executable):
    command = (
        "import sys; "
        "print(sys.implementation.name + ':' + "
        "'.'.join(map(str, sys.version_info[:3])))"
    )
    try:
        result = subprocess.run(
            [str(executable), "-c", command],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return None, str(error)
    if result.returncode != 0:
        return None, result.stderr.strip() or f"exit status {result.returncode}"
    try:
        implementation, version_text = result.stdout.strip().split(":", 1)
        version = tuple(int(part) for part in version_text.split("."))
    except (ValueError, TypeError):
        return None, "interpreter returned an invalid version response"
    if implementation != "cpython" or version < MINIMUM_RUNTIME:
        return None, f"unsupported interpreter {implementation} {version_text}"
    return version, None


def handoff_to_bundled_runtime(argv):
    """Return None to continue, or the child exit status after a runtime handoff."""
    pyz_path = os.path.abspath(argv[0]) if argv else ""
    if not pyz_path.lower().endswith(".pyz"):
        return None

    handoff_started = os.environ.get(HANDOFF_FLAG) == "1"
    if handoff_started:
        if tuple(sys.version_info[:2]) < MINIMUM_RUNTIME:
            print("SSURGO Portal bundled runtime handoff failed: target Python is too old.")
            return 1
        return None

    if tuple(sys.version_info[:2]) < (3, 10):
        print("SSURGO Portal requires Python 3.10 or newer to start its .pyz bootstrap.")
        return 1

    executable = _runtime_executable(pyz_path)
    if executable is None:
        print(
            "SSURGO Portal bundled Python runtime is missing; "
            "expected an adjacent runtime interpreter."
        )
        return 1

    version, error = _runtime_version(executable)
    if error is not None:
        print(f"SSURGO Portal bundled Python runtime is corrupt or unusable: {error}.")
        return 1

    environment = dict(os.environ)
    environment[HANDOFF_FLAG] = "1"
    try:
        return subprocess.run(
            [str(executable), pyz_path, *argv[1:]],
            cwd=os.getcwd(),
            env=environment,
        ).returncode
    except (OSError, subprocess.SubprocessError) as error:
        print(f"SSURGO Portal bundled Python {'.'.join(map(str, version))} failed: {error}.")
        return 1
