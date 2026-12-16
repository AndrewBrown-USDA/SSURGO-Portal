# Entry point for PYZ execution.

import sys

from runtime_bootstrap import handoff_to_bundled_runtime


if __name__ == "__main__":
    exit_code = handoff_to_bundled_runtime(sys.argv)
    if exit_code is not None:
        sys.exit(exit_code)
    if sys.argv[1:] == ["--smoke-test"]:
        print("SSURGO_PORTAL_SMOKE_TEST_OK")
        sys.exit(0)
    import main as MAIN
    MAIN.main(sys.argv)
