# Windows x64 uv runtime candidate

## Result

Python 3.12.16 x64 is a viable build-host candidate for this isolated runtime
experiment. The complete configured online dependency set resolves, and the
GDAL/OGR wheel imports successfully. This experiment does not change or select
a production runtime: `Source/config.py` and the existing Python 3.10.2/cp310
GDAL wheel configuration remain unchanged.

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

This is build-host evidence from Task 2.2.1. At that stage, no production
config, workflow, version file, or existing GDAL download URL was changed.

## Non-production wheelhouse ZIP prototype

The `build_poc.py` builder creates a separate experimental ZIP. It does not
change the production release workflow or release URL. The prototype requires
the user to have CPython 3.12.16 installed; it does not bundle an interpreter.

From the repository root, provide an output directory outside `Source/`:

```powershell
python experiments/uv-runtime/build_poc.py --version 1.0.1 --output-dir D:\build\ssurgo-uv-runtime
```

The builder exports the approved lock with `uv`, uses the explicitly selected
CPython 3.12.16 interpreter and pip to download the platform wheels, verifies
each wheel against the hashes in `uv.lock`, and places the complete locked
wheelhouse inside the experimental `.pyz`. To avoid Windows path-length
failures, temporary wheel staging and the candidate build environment use a
short-path temporary directory under the repository root; it is removed when
the build finishes. The output ZIP contains `SSURGO_Portal.pyz` and this README.

When the `.pyz` detects that dependencies need initialization, it extracts the
bundled wheels only for that installation and invokes the selected interpreter's
pip with `--no-index` and `--find-links`; it does not invoke uv or access an
online package index. GDAL and its dependencies are installed through the same
offline path. No wheel files are staged in `Source/`.

The candidate interpreter can be used to smoke-test the generated package:

```powershell
uv run --python 3.12.16 --project experiments/uv-runtime python SSURGO_Portal.pyz --smoke-test
```

Expected output includes `SSURGO_PORTAL_SMOKE_TEST_OK`. This ZIP is a prototype,
not a production release artifact.
