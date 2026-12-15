# arcgisProVersion.py
# Detect the locally installed ArcGIS Pro version and match the CIM version
# stamped into generated .lyrx files, so ArcGIS Pro does not warn that the
# layer file was created with a newer version.

import os
import re
import subprocess
from functools import lru_cache

from template_logger import tlogger

try:
    import winreg
except ImportError:  # Not Windows
    winreg = None

PRO_REGISTRY_KEYS = [
    r"SOFTWARE\ESRI\ArcGISPro",
    r"SOFTWARE\WOW6432Node\ESRI\ArcGISPro",
]
PRO_REGISTRY_VALUES = ["RealVersion", "Version", "CurrentVersion"]
PRO_DEFAULT_EXE = os.path.join(
    os.environ.get("ProgramFiles", r"C:\Program Files"),
    "ArcGIS", "Pro", "bin", "ArcGISPro.exe"
)


def parseVersion(text):
    """Return a tuple of ints for a dotted version string, or None."""
    if not text:
        return None
    match = re.match(r"\s*(\d+(?:\.\d+)+)", str(text))
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def _versionFromRegistry():
    """Return (install_dir_or_None, version_string_or_None) from the registry."""
    if winreg is None:
        return None, None
    for keyPath in PRO_REGISTRY_KEYS:
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, keyPath)
        except OSError:
            continue
        try:
            installDir = None
            try:
                installDir = winreg.QueryValueEx(key, "InstallDir")[0]
            except OSError:
                pass
            for valueName in PRO_REGISTRY_VALUES:
                try:
                    value = winreg.QueryValueEx(key, valueName)[0]
                except OSError:
                    continue
                if parseVersion(value):
                    return installDir, str(value)
            return installDir, None
        finally:
            winreg.CloseKey(key)
    return None, None


def _versionFromExecutable(exePath):
    """Read the FileVersion of ArcGISPro.exe via PowerShell."""
    if not os.path.isfile(exePath):
        return None
    command = (
        f"(Get-Item -LiteralPath '{exePath}').VersionInfo.FileVersion"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    fileVersion = result.stdout.strip()
    return fileVersion if parseVersion(fileVersion) else None


@lru_cache(maxsize=1)
def detectArcGISProVersion():
    """
    Return (version_string, build_int_or_None) for the installed ArcGIS Pro,
    or (None, None) when ArcGIS Pro is not installed or cannot be identified.
    The result is cached for the life of the process.
    """
    installDir, registryVersion = _versionFromRegistry()
    exePath = os.path.join(installDir, "bin", "ArcGISPro.exe") if installDir else PRO_DEFAULT_EXE

    versionString = registryVersion or _versionFromExecutable(exePath)
    if not versionString:
        tlogger.info("ArcGIS Pro not detected; lyrx version left unchanged.")
        return None, None

    parts = parseVersion(versionString)
    # FileVersion is typically major.minor.patch.build; the build is the last part.
    build = parts[3] if len(parts) >= 4 else None
    tlogger.info(f"ArcGIS Pro detected: version={versionString}, build={build}")
    return ".".join(str(p) for p in parts[:3]), build


def matchLayerFileVersion(lyrxJson):
    """
    Lower the lyrx 'version' (and 'build') to the installed ArcGIS Pro version
    when Pro is older than the version the template was saved with. Files are
    never raised to a newer version, and nothing changes when Pro is not found.
    Returns the (possibly modified) lyrxJson.
    """
    proVersionString, proBuild = detectArcGISProVersion()
    if proVersionString is None:
        return lyrxJson

    proVersion = parseVersion(proVersionString)
    fileVersion = parseVersion(lyrxJson.get("version"))
    if fileVersion is None or proVersion >= fileVersion:
        return lyrxJson

    tlogger.info(
        f"Lowering lyrx version from {lyrxJson.get('version')} "
        f"to installed ArcGIS Pro {proVersionString}"
    )
    lyrxJson["version"] = proVersionString
    if proBuild is not None:
        lyrxJson["build"] = proBuild
    else:
        # The template build belongs to the newer version; remove it rather than keep a mismatch.
        lyrxJson.pop("build", None)
    return lyrxJson
