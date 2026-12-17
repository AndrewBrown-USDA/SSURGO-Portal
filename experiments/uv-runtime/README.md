# Windows x64 managed runtime packages

This experiment produces two Windows x64 distributions. Offline archives bundle
a complete managed interpreter and locked dependencies; the online bootstrap
package provisions an app-owned interpreter and dependencies at first run. Both
launch through `SSURGO_Portal.pyz`.

## Supported runtime targets

The validated Windows x64 targets and their lock projects are:

| Target | CPython | Lock project |
| --- | --- | --- |
| `py311` | 3.11.18 | `experiments/uv-runtime/targets/py311` |
| `py312` | 3.12.16 | `experiments/uv-runtime` (root project/lock) |
| `py313` | 3.13.18 | `experiments/uv-runtime/targets/py313` |
| `py314` | 3.14.7 | `experiments/uv-runtime/targets/py314` |
| `py315` | 3.15.2 | `experiments/uv-runtime/targets/py315` |

Each target passed locked installation and imports of NumPy, pandas, GDAL, OGR,
and OSR. This list is the supported offline set and the tested online set; it is
not a claim that every Python version uv can install is compatible.

## User runtime selection and bootstrap prerequisite

The `.pyz` bootstrap requires a 64-bit CPython 3.10+ to start. The application
runs under a managed CPython 3.11+ runtime, not the bootstrap interpreter.
Offline users choose a ZIP for its included version. Online users select a
version at the prompt or pass it explicitly, for example:

```powershell
python SSURGO_Portal.pyz --python 3.14.7
```

The online package includes the supported target locks. Out-of-matrix versions
are best-effort: dependencies may not resolve and a matching Windows GDAL wheel
may be unavailable; the bootstrap reports this explicitly.

## Offline package build and validation

From the repository root, build each release-mode archive into a unique output
directory outside `Source/`:

```powershell
$target = 'py314'
$python = '3.14.7'
$project = 'experiments/uv-runtime/targets/py314'
$outputDir = Join-Path $env:TEMP ("ssurgo-offline-$target-" + [guid]::NewGuid())
uv run --python $python --project $project python experiments/uv-runtime/build_poc.py --target $target --output-dir $outputDir --release
$package = Join-Path $outputDir "SSURGO_Portal-$(Get-Content version.txt -TotalCount 1)-$target.zip"
uv run --python $python --project $project python tests/verify_uv_offline_install.py --package $package --target $target
```

Use the matching target ID, exact CPython version, and lock project from the
table. The `py312` project is the root `experiments/uv-runtime` project. The
release ZIP contains `SSURGO_Portal.pyz`, this user README, the managed runtime,
locked dependencies/native libraries, and license notices. The validator checks
package contents, runtime handoff, imports, and offline behavior.

## Online bootstrap build and integration

Build the network bootstrap `.pyz` from the root lock project, then exercise the
integration with the exact required CPython version:

```powershell
$outputDir = Join-Path $env:TEMP ("ssurgo-online-" + [guid]::NewGuid())
uv run --python 3.12.16 --project experiments/uv-runtime python experiments/uv-runtime/build_online.py --output-dir $outputDir
$package = Join-Path $outputDir "SSURGO_Portal-$(Get-Content version.txt -TotalCount 1).pyz"
uv run --python 3.14.7 --no-project python $package --python 3.14.7 --smoke-test-gdal
```

Expected output starts with `SSURGO_PORTAL_SMOKE_TEST_OK` and reports GDAL,
OGR, and OSR imports/versions. This integration needs network access and uses
Astral's pinned uv installer only when no accessible uv 0.13.14 is available.

## Lock and CI validation

Check the root/`py312` lock and every other target lock:

```powershell
uv lock --check --project experiments/uv-runtime
uv lock --check --project experiments/uv-runtime/targets/py311
uv lock --check --project experiments/uv-runtime/targets/py313
uv lock --check --project experiments/uv-runtime/targets/py314
uv lock --check --project experiments/uv-runtime/targets/py315
```

The target verifier installs every declared runtime into isolated temporary
environments and validates native imports and lock/config agreement:

```powershell
python tests/verify_uv_runtime_targets.py --all
```

The PR workflow runs lock checks, the complete unit-test suite, native imports,
and release-mode offline build/validation across all five targets. It runs the
online integration with exactly `--python 3.14.7`. The tag workflow uploads one
uniquely named offline artifact per target and one online bootstrap artifact;
it does not create a GitHub Release.

Accepted prerelease tags retain the existing tag-validation behavior, but the
in-scope builders derive package filenames and online package metadata from
`version.txt`; they have no tag-version option. For prerelease tags, artifact
names therefore identify both the tag version and the package's `version.txt`
version, while the contained ZIP/`.pyz` retains the latter. Making package
metadata itself match a prerelease tag requires an out-of-scope builder change.

## App-owned online data and network limits

On Windows, the online bootstrap stores its managed assets under
`%LOCALAPPDATA%\SSURGO-Portal\`: `tools\uv`, `python`, `cache`, `downloads`, and
`envs\<python-version>\<app-version>`. It leaves PATH and shell profiles
unchanged. Managed-device execution policy or restricted network access can
block Astral's installer, package sources, or native GDAL wheel downloads. The
bootstrap reports installer/policy failures and does not attempt to bypass
endpoint controls. Use the offline archive if online setup is prohibited.

A native `.exe` launcher/installer remains deferred; these distributions use a
ZIP plus `.pyz` bootstrap.
