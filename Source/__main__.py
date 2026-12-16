# __main__.py

# Entry point for PYZ execution.

import os
import subprocess
import sys

REQUIRED_PYTHON_VERSION = (3, 12, 16)
REQUIRED_PYTHON_VERSION_TEXT = ".".join(map(str, REQUIRED_PYTHON_VERSION))
# Set on a relaunched copy so it can't relaunch again in a loop.
RELAUNCH_FLAG = "SSURGO_PORTAL_RELAUNCHED"
PYTHON_DOWNLOAD_URL = "https://www.python.org/downloads/release/python-31216/"

try:
    import winreg
except ImportError:  # Not Windows
    winreg = None


def _isRequiredPython(pythonExe):
    """Return whether pythonExe is exactly the supported Python version."""
    try:
        result = subprocess.run(
            [pythonExe, "-c", "import sys; print('.'.join(map(str, sys.version_info[:3])))"],
            capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and result.stdout.strip() == REQUIRED_PYTHON_VERSION_TEXT


def _pythonFromLauncher():
    """Ask the Windows Python launcher for Python 3.12.16, or return None."""
    systemRoot = os.environ.get("SystemRoot", r"C:\Windows")
    launcher = os.path.join(systemRoot, "py.exe")
    if not os.path.isfile(launcher):
        return None
    try:
        result = subprocess.run(
            [launcher, "-3.12", "-c", "import sys; print(sys.executable)"],
            capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    path = result.stdout.strip()
    return path if result.returncode == 0 and os.path.isfile(path) and _isRequiredPython(path) else None


def _pythonFromRegistry():
    """Read the Python 3.12 install folder and require version 3.12.16."""
    if winreg is None:
        return None
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"SOFTWARE\Python\PythonCore\3.12\InstallPath") as key:
                installPath = winreg.QueryValue(key, None)
        except OSError:
            continue
        path = os.path.join(installPath, "python.exe")
        if os.path.isfile(path) and _isRequiredPython(path):
            return path
    return None


def _pythonFromDefaultFolder():
    """Look in the default per-user Python 3.12 folder and require version 3.12.16."""
    localAppData = os.environ.get("LOCALAPPDATA")
    if not localAppData:
        return None
    path = os.path.join(localAppData, "Programs", "Python", "Python312", "python.exe")
    return path if os.path.isfile(path) and _isRequiredPython(path) else None


def findSupportedPython():
    """Return the path to Python 3.12.16, or None."""
    for finder in (_pythonFromLauncher, _pythonFromRegistry, _pythonFromDefaultFolder):
        path = finder()
        if path:
            return path
    return None


def buildRelaunchCommand(pythonExe, pyzPath, args):
    """The command line that runs the .pyz with the given Python."""
    return [pythonExe, pyzPath] + list(args)


def relaunchWithSupportedPython(pyzPath, args):
    """
    Run the .pyz again under a supported Python, in this same console, and wait for it.
    Returns the exit code of that run, or None if no supported Python was found.
    Staying in the same console avoids a second window.
    """
    pythonExe = findSupportedPython()
    if pythonExe is None:
        return None
    environment = dict(os.environ)
    environment[RELAUNCH_FLAG] = "1"
    return subprocess.run(buildRelaunchCommand(pythonExe, pyzPath, args), env=environment).returncode


def ensureSupportedPython(argv):
    """
    Stop early if this Python version is not supported. If the app was started from the
    .pyz, run it again under a supported Python and exit this copy.
    """
    version = tuple(sys.version_info[:3])
    if version == REQUIRED_PYTHON_VERSION:
        return
    pyzPath = os.path.abspath(argv[0]) if argv else ""
    if os.environ.get(RELAUNCH_FLAG) != "1" and pyzPath.lower().endswith(".pyz"):
        exitCode = relaunchWithSupportedPython(pyzPath, argv[1:])
        if exitCode is not None:
            sys.exit(exitCode)
    currentVersion = ".".join(map(str, version))
    print(f"SSURGO Portal requires Python {REQUIRED_PYTHON_VERSION_TEXT}, but this is Python {currentVersion}.")
    print(f"Install Python 3.12.16 from {PYTHON_DOWNLOAD_URL}, then start SSURGO Portal again.")
    input("Press Enter to close.")
    sys.exit(1)


if __name__ == "__main__":
    ensureSupportedPython(sys.argv)
    if sys.argv[1:] == ["--smoke-test"]:
        print("SSURGO_PORTAL_SMOKE_TEST_OK")
        sys.exit(0)
    import main as MAIN
    MAIN.main(sys.argv)
