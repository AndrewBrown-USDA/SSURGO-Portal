# desktopShortcut.py
# Keeps a "SSURGO Portal" shortcut on the user's desktop. The shortcut starts the .pyz
# with the same Python that is running the app, so it always uses the supported version.
# It is created at startup if it is missing, and an existing shortcut is never duplicated.

import os
import subprocess

from template_logger import tlogger

SHORTCUT_NAME = "SSURGO Portal.lnk"


def getDesktopFolder():
    """The user's desktop folder as Windows reports it (this also finds OneDrive desktops)."""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        capture_output=True, text=True, timeout=30
    )
    return result.stdout.strip()


def ensureDesktopShortcut(pyzPath, pythonExe, desktopFolder=None):
    """
    Make sure the desktop shortcut exists. It is created when missing, and an existing
    shortcut is left alone, so there is never a second copy. Returns True if one was created.
    """
    if os.name != "nt" or not pyzPath.lower().endswith(".pyz"):
        return False

    if desktopFolder is None:
        desktopFolder = getDesktopFolder()
    if not desktopFolder or not os.path.isdir(desktopFolder):
        return False

    shortcutPath = os.path.join(desktopFolder, SHORTCUT_NAME)
    created = False
    if not os.path.exists(shortcutPath):
        # The values are passed as environment variables so paths with spaces need no extra quoting.
        environment = dict(os.environ)
        environment["SSURGO_LNK"] = shortcutPath
        environment["SSURGO_TARGET"] = pythonExe
        environment["SSURGO_ARGS"] = f'"{pyzPath}"'
        environment["SSURGO_WORKDIR"] = os.path.dirname(pyzPath)
        script = (
            "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SSURGO_LNK); "
            "$s.TargetPath = $env:SSURGO_TARGET; "
            "$s.Arguments = $env:SSURGO_ARGS; "
            "$s.WorkingDirectory = $env:SSURGO_WORKDIR; "
            "$s.Description = 'Launch SSURGO Portal'; "
            "$s.Save()"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env=environment, capture_output=True, text=True, timeout=60, check=True
        )
        created = True
        tlogger.info(f"Desktop shortcut created: {shortcutPath} -> {pythonExe} {pyzPath}")
    return created
