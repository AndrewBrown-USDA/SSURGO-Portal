"""Tests for the isolated zipapp entrypoint smoke mode."""

import builtins
import contextlib
import io
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = PROJECT_ROOT / "Source" / "__main__.py"
SMOKE_MARKER = "SSURGO_PORTAL_SMOKE_TEST_OK"


class EntrypointSmokeTests(unittest.TestCase):
    def run_entrypoint(self, arguments, main_stub=None):
        imported_main = []
        output = io.StringIO()
        original_import = builtins.__import__

        def tracked_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "main":
                imported_main.append(name)
            return original_import(name, globals, locals, fromlist, level)

        with patch.dict(sys.modules):
            sys.modules.pop("main", None)
            if main_stub is not None:
                sys.modules["main"] = main_stub
            with (
                patch("builtins.__import__", side_effect=tracked_import),
                patch.object(sys, "argv", [str(ENTRYPOINT), *arguments]),
                patch.object(sys, "version_info", (3, 12, 16)),
                patch.object(sys, "path", [str(ENTRYPOINT.parent), *sys.path]),
                contextlib.redirect_stdout(output),
            ):
                try:
                    runpy.run_path(str(ENTRYPOINT), run_name="__main__")
                except SystemExit as result:
                    exit_code = result.code
                else:
                    exit_code = None

        return exit_code, output.getvalue(), imported_main

    def test_smoke_mode_exits_before_importing_main(self):
        exit_code, output, imported_main = self.run_entrypoint(["--smoke-test"])

        self.assertEqual(exit_code, 0)
        self.assertIn(SMOKE_MARKER, output)
        self.assertEqual(imported_main, [])

    def test_normal_arguments_still_reach_main_stub(self):
        calls = []
        main_stub = types.ModuleType("main")
        main_stub.main = lambda argv: calls.append(list(argv))

        exit_code, _output, imported_main = self.run_entrypoint(
            ["--normal-probe"], main_stub
        )

        self.assertIsNone(exit_code)
        self.assertEqual(imported_main, ["main"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], ["--normal-probe"])


if __name__ == "__main__":
    unittest.main()
