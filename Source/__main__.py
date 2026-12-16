# Entry point for PYZ execution.

import sys

from runtime_bootstrap import handoff_to_bundled_runtime

try:
    from online_bootstrap import bootstrap as bootstrap_online_runtime
except ModuleNotFoundError as error:
    if error.name != "online_bootstrap":
        raise
    bootstrap_online_runtime = None


if __name__ == "__main__":
    if bootstrap_online_runtime is not None:
        exit_code = bootstrap_online_runtime(sys.argv)
        if exit_code is not None:
            sys.exit(exit_code)
    exit_code = handoff_to_bundled_runtime(sys.argv)
    if exit_code is not None:
        sys.exit(exit_code)
    if sys.argv[1:] == ["--smoke-test"]:
        print("SSURGO_PORTAL_SMOKE_TEST_OK")
        sys.exit(0)
    if sys.argv[1:] == ["--smoke-test-gdal"]:
        from osgeo import gdal, ogr, osr

        print(
            "SSURGO_PORTAL_SMOKE_TEST_OK "
            f"GDAL={gdal.VersionInfo()} OGR={ogr.GetDriverCount()} "
            f"OSR={osr.GetPROJVersionMajor()}.{osr.GetPROJVersionMinor()}"
        )
        sys.exit(0)
    import main as MAIN
    MAIN.main(sys.argv)
