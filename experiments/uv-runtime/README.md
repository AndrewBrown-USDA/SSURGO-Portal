# Windows x64 uv runtime candidate

## Result

CPython 3.12.16 x64 is the runtime for tagged packages from this branch. The
complete configured dependency set resolves, and the GDAL/OGR wheel imports
successfully.

Python 3.12 remains in CPython security-maintenance status through October 2028
according to the [Python Developer's Guide version schedule](https://devguide.python.org/versions/).
The selected interpreter was CPython 3.12.16, 64-bit AMD64, installed by uv
into an OS temporary directory.

## Resolution evidence

`pyproject.toml` constrains the experiment to CPython 3.12.16 and Windows AMD64.
The lock resolves all eight online installs configured in `Source/config.py`,
including psutil even though its source references appear commented:

| Configured distribution | Locked version |
| --- | --- |
| bottle | 0.12.19 |
| jsonschema | 4.26.0 |
| requests | 2.34.2 |
| dbf | 0.99.11 |
| numpy | 1.26.4 |
| psutil | 7.2.2 |
| pandas | 3.0.6 |
| openpyxl | 3.1.5 |

uv resolved 23 packages total, including these direct dependencies and their
transitive dependencies, for `platform_machine == 'AMD64'` and
`sys_platform == 'win32'`.

## GDAL/OGR wheel evidence

- Wheel: `gdal-3.13.3-cp312-cp312-win_amd64.whl`
- Publisher/release: [cgohlke/geospatial-wheels v2026.11.14](https://github.com/cgohlke/geospatial-wheels/releases/tag/v2026.11.14)
- Asset URL:
  `https://github.com/cgohlke/geospatial-wheels/releases/download/v2026.11.14/gdal-3.13.3-cp312-cp312-win_amd64.whl`
- SHA-256: `ccb27ca0dfb2a7b108299ec9eaba6768e6d86d13b4cb4eef5e7aeb76a2aefec8`
- uv recorded the same SHA-256 in `uv.lock`.
- On the candidate environment, importing `gdal`, `ogr`, and `osr` succeeded;
  `gdal.VersionInfo()` printed `3130300` (GDAL 3.13.3).

The downloaded wheel, interpreter installation, uv cache, and virtual
environment were kept in OS temporary storage and are not project artifacts.

## Validation

With `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`, and `UV_PROJECT_ENVIRONMENT`
pointing to OS temporary paths:

1. `uv lock --check --project experiments/uv-runtime` — passed; resolved 23 packages.
2. `uv run --python 3.12.16 --project experiments/uv-runtime python -c "import platform, sys; from osgeo import gdal, ogr, osr; print(sys.version); print(platform.machine()); print(gdal.VersionInfo())"` — passed; printed CPython 3.12.16, AMD64, and `3130300`.
3. `python -m unittest discover -s tests -p "test_uv_runtime*.py" -v` — focused manifest/lock contract tests.

The initial build-host assessment was completed in Task 2.2.1. The tagged
release workflow in this branch now uses the locked wheelhouse package builder.

## Wheelhouse ZIP builds

The `build_poc.py` builder creates the locked wheelhouse package. The package
requires the user to have CPython 3.12.16 installed; it does not bundle an
interpreter.

From the repository root, provide an output directory outside `Source/` to
build the prototype ZIP:

```powershell
python experiments/uv-runtime/build_poc.py --version 1.0.1 --output-dir D:\build\ssurgo-uv-runtime
```

The default build exports the approved lock with `uv`, uses the explicitly
selected CPython 3.12.16 interpreter and pip to download the platform wheels,
verifies each wheel against the hashes in `uv.lock`, and places the complete
locked wheelhouse inside the `.pyz`. To avoid Windows path-length
failures, temporary wheel staging and the candidate build environment use a
short-path temporary directory under the repository root; it is removed when
the build finishes. The prototype ZIP contains `SSURGO_Portal.pyz` and this
README.

The tagged Windows release workflow passes `--release` to create the standard
`SSURGO_Portal-<version>.zip` with `SSURGO_Portal.pyz` and the user-facing
`SSURGO_Portal_README.txt`.

When the `.pyz` detects that dependencies need initialization, it extracts the
bundled wheels only for that installation and invokes the selected interpreter's
pip with `--no-index` and `--find-links`; it does not invoke uv or access an
online package index. GDAL and its dependencies are installed through the same
offline path. No wheel files are staged in `Source/`.

The candidate interpreter can be used to smoke-test the generated package:

```powershell
uv run --python 3.12.16 --project experiments/uv-runtime python SSURGO_Portal.pyz --smoke-test
```

Expected output includes `SSURGO_PORTAL_SMOKE_TEST_OK`. The default ZIP is a
prototype; the tagged workflow uses the release mode.
