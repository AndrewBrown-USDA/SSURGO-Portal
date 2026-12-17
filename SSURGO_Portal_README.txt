SSURGO Portal
=============

Package options
---------------
Choose one of the Windows x64 packages:

- Offline package: contains the application, a complete managed CPython runtime,
  locked dependencies, and GDAL. No network access or uv installation is needed
  to initialize the bundled runtime.
- Online bootstrap package: downloads/installs uv when needed and provisions a
  managed Python environment and locked dependencies. It requires network access
  and may be blocked by managed-device policy.

The `.pyz` bootstrap needs a 64-bit CPython 3.10 or newer to start. That Python
only starts the bootstrap: the application itself runs with the selected managed
CPython runtime (3.11 or newer). For offline use, select the archive matching
its included runtime: 3.11.18, 3.12.16, 3.13.18, 3.14.7, or 3.15.2. For online
use, specify a version with `--python` or choose one at the prompt. The online
package contains the tested target locks; other Python versions are best-effort
and may not have compatible dependencies or a Windows GDAL wheel.

Run an offline package
----------------------
1. Extract the package ZIP to a folder.
2. Start `SSURGO_Portal.pyz` (or run it with a Python 3.10+ executable if `.pyz`
   files are not associated with Python). The application hands off to the
   CPython runtime adjacent to the `.pyz`; dependencies are installed from the
   included wheelhouse without contacting a package index.

Run the online bootstrap
------------------------
Start `SSURGO_Portal.pyz` and select a Python version when prompted, or run:

    python SSURGO_Portal.pyz --python 3.14.7

Use a CPython 3.10+ executable to start the `.pyz`. The bootstrap uses a
matching locked environment for the tested targets and runs SSURGO Portal under
the managed interpreter. On Windows, its app-owned data is under
`%LOCALAPPDATA%\SSURGO-Portal\`: uv under `tools\uv`, managed interpreters under
`python`, cache under `cache`, temporary downloads under `downloads`, and
versioned environments under `envs\<python-version>\<app-version>`. It does not
modify PATH or shell profiles.

Network and managed-device limitations
---------------------------------------
Online setup needs access to Astral's pinned uv installer and the Python/package
and GDAL wheel sources. It reuses an accessible uv 0.13.14 or installs that
version under the app-owned directory. Endpoint execution policy, network
controls, or restricted installer execution may prevent setup; the bootstrap
reports the error and does not bypass policy. In that case, use an offline
package. No online availability is promised for Python versions without a
compatible dependency set and GDAL wheel.

A native launcher/installer is deferred; the current packages are ZIP archives
containing a `.pyz` entry point.

Replace an older copy
---------------------
Close SSURGO Portal and its command window before updating. Extract the new ZIP
and use its `SSURGO_Portal.pyz`; remove the old copy only after confirming the
new package runs.
