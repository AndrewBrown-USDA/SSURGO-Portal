"""Tests for the online uv runtime bootstrap."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from Source import online_bootstrap


class PythonSelectionTests(unittest.TestCase):
    def test_explicit_version_is_removed_from_application_arguments(self):
        version, app_arguments = online_bootstrap.select_python(
            ["SSURGO_Portal.pyz", "--python", "3.14.7", "--smoke-test"]
        )

        self.assertEqual(version, "3.14.7")
        self.assertEqual(app_arguments, ["SSURGO_Portal.pyz", "--smoke-test"])

    def test_missing_version_prompts_for_a_supported_runtime(self):
        with patch("builtins.input", return_value="3.13.18") as prompt:
            version, app_arguments = online_bootstrap.select_python(
                ["SSURGO_Portal.pyz", "--smoke-test"]
            )

        prompt.assert_called_once()
        self.assertEqual(version, "3.13.18")
        self.assertEqual(app_arguments, ["SSURGO_Portal.pyz", "--smoke-test"])

    def test_runtime_below_minimum_is_rejected(self):
        with self.assertRaisesRegex(online_bootstrap.BootstrapError, "3.11"):
            online_bootstrap.select_python(["app.pyz", "--python", "3.10.14"])


class UvDiscoveryTests(unittest.TestCase):
    def test_exact_accessible_uv_is_reused_without_installing(self):
        with tempfile.TemporaryDirectory() as temporary:
            uv = Path(temporary) / "uv.exe"
            uv.touch()
            with (
                patch.object(online_bootstrap.shutil, "which", return_value=str(uv)),
                patch.object(
                    online_bootstrap.subprocess,
                    "run",
                    return_value=online_bootstrap.subprocess.CompletedProcess(
                        [str(uv)], 0, stdout="uv 0.13.14 (test)\n", stderr=""
                    ),
                ) as run,
                patch.object(online_bootstrap, "_install_uv") as install,
            ):
                result = online_bootstrap.find_uv(Path(temporary) / "tools")

        self.assertEqual(result, uv.resolve())
        install.assert_not_called()
        run.assert_called_once_with(
            [str(uv.resolve()), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_missing_uv_uses_official_app_local_installer_and_absolute_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            tools = Path(temporary) / "tools"
            expected_uv = tools / "uv.exe"
            original_path = os.environ.get("PATH")

            def run_installer(command, **kwargs):
                if command[0].lower() == "powershell.exe":
                    self.assertEqual(command[1:3], ["-NoProfile", "-File"])
                    self.assertIn("0.13.14", command[-1])
                    self.assertEqual(
                        kwargs["env"]["UV_UNMANAGED_INSTALL"], str(tools.resolve())
                    )
                    expected_uv.parent.mkdir(parents=True, exist_ok=True)
                    expected_uv.touch()
                    return online_bootstrap.subprocess.CompletedProcess(
                        command, 0, stdout="", stderr=""
                    )
                self.assertEqual(command, [str(expected_uv.resolve()), "--version"])
                return online_bootstrap.subprocess.CompletedProcess(
                    command, 0, stdout="uv 0.13.14 (test)\n", stderr=""
                )

            with (
                patch.object(online_bootstrap.shutil, "which", return_value=None),
                patch.object(online_bootstrap, "_download_installer") as download,
                patch.object(
                    online_bootstrap.subprocess, "run", side_effect=run_installer
                ) as run,
            ):
                result = online_bootstrap.find_uv(tools)

        self.assertEqual(result, expected_uv.resolve())
        self.assertTrue(Path(result).is_absolute())
        download.assert_called_once()
        installer_script = download.call_args.args[0]
        self.assertIn(online_bootstrap.UV_VERSION, installer_script.name)
        self.assertIn(tools.resolve(), installer_script.parents)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0][0].lower(), "powershell.exe")
        self.assertEqual(os.environ.get("PATH"), original_path)

    def test_installer_policy_failure_is_reported_without_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            with (
                patch.object(online_bootstrap.shutil, "which", return_value=None),
                patch.object(online_bootstrap, "_download_installer"),
                patch.object(
                    online_bootstrap.subprocess,
                    "run",
                    return_value=online_bootstrap.subprocess.CompletedProcess(
                        ["powershell.exe"], 1, stdout="", stderr="execution policy"
                    ),
                ),
            ):
                with self.assertRaisesRegex(
                    online_bootstrap.BootstrapError, "execution policy"
                ):
                    online_bootstrap.find_uv(Path(temporary) / "tools")


class DependencySelectionTests(unittest.TestCase):
    def test_missing_matching_gdal_wheel_fails_with_actionable_diagnostic(self):
        with patch.object(online_bootstrap, "_wheel_exists", return_value=False):
            with self.assertRaisesRegex(
                online_bootstrap.BootstrapError, "Python 3.16.0.*GDAL"
            ):
                online_bootstrap.target_for_python("3.16.0")

    def test_out_of_matrix_minor_version_attempts_matching_wheel(self):
        target = online_bootstrap.target_for_python(
            "3.11", wheel_probe=lambda _url: True
        )

        self.assertEqual(target["id"], "out-of-matrix")
        self.assertIn("cp311-cp311-win_amd64.whl", target["gdal-wheel"])


class OnlineHandoffTests(unittest.TestCase):
    def test_selected_environment_receives_application_arguments_and_handoff_flag(self):
        with tempfile.TemporaryDirectory() as temporary:
            pyz_path = Path(temporary) / "SSURGO_Portal.pyz"
            pyz_path.touch()
            environment_python = Path(temporary) / "env" / "Scripts" / "python.exe"
            environment_python.parent.mkdir(parents=True)
            environment_python.touch()
            with (
                patch.object(online_bootstrap.sys, "version_info", (3, 14, 7)),
                patch.object(online_bootstrap, "provision_runtime", return_value=environment_python),
                patch.object(
                    online_bootstrap.subprocess,
                    "run",
                    return_value=online_bootstrap.subprocess.CompletedProcess([], 0),
                ) as run,
                patch.dict(os.environ, {}, clear=False),
            ):
                result = online_bootstrap.bootstrap(
                    [str(pyz_path), "--python", "3.14.7", "--smoke-test"]
                )

        self.assertEqual(result, 0)
        command = run.call_args.args[0]
        self.assertEqual(
            command,
            [str(environment_python), str(pyz_path.resolve()), "--smoke-test"],
        )
        self.assertEqual(run.call_args.kwargs["env"][online_bootstrap.HANDOFF_FLAG], "1")

    def test_package_metadata_includes_versioned_lock_targets(self):
        with tempfile.TemporaryDirectory() as temporary:
            pyz_path = Path(temporary) / "package.pyz"
            with zipfile.ZipFile(pyz_path, "w") as package:
                package.writestr(
                    "online_metadata.json",
                    '{"app_version":"1.0.1","targets":[]}',
                )
            metadata = online_bootstrap._read_package_metadata(pyz_path)

        self.assertEqual(metadata["app_version"], "1.0.1")
        self.assertEqual(metadata["targets"], [])

    def test_provision_uses_packed_lock_and_only_app_owned_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pyz_path = root / "package.pyz"
            target = {
                "id": "py314",
                "python": "3.14.7",
                "project": "unused-in-package",
                "lock": "unused-in-package",
                "package-project": "online-locks/py314/pyproject.toml",
                "package-lock": "online-locks/py314/uv.lock",
            }
            with zipfile.ZipFile(pyz_path, "w") as package:
                package.writestr(
                    "online_metadata.json",
                    online_bootstrap.json.dumps(
                        {"app_version": "1.0.1", "targets": [target]}
                    ),
                )
                package.writestr(
                    target["package-project"],
                    '[project]\nname="probe"\nversion="1.0.0"\n',
                )
                package.writestr(target["package-lock"], "version = 1\n")

            paths = online_bootstrap.AppPaths(
                root=root / "SSURGO-Portal",
                tools=root / "SSURGO-Portal" / "tools" / "uv",
                python=root / "SSURGO-Portal" / "python",
                cache=root / "SSURGO-Portal" / "cache",
                downloads=root / "SSURGO-Portal" / "downloads",
                environments=root / "SSURGO-Portal" / "envs",
            )
            managed_python = paths.python / "cpython-3.14.7" / "python.exe"
            managed_python.parent.mkdir(parents=True)
            managed_python.touch()
            calls = []

            def run_uv(command, **kwargs):
                calls.append((command, kwargs))
                if command[1:3] == ["python", "find"]:
                    return online_bootstrap.subprocess.CompletedProcess(
                        command, 0, stdout=str(managed_python), stderr=""
                    )
                if command[1] == "sync":
                    project = Path(command[command.index("--project") + 1])
                    self.assertEqual(
                        (project / "pyproject.toml").read_text(encoding="utf-8"),
                        '[project]\nname="probe"\nversion="1.0.0"\n',
                    )
                    self.assertEqual(
                        (project / "uv.lock").read_text(encoding="utf-8"),
                        "version = 1\n",
                    )
                    environment = Path(kwargs["env"]["UV_PROJECT_ENVIRONMENT"])
                    interpreter = environment / "Scripts" / "python.exe"
                    interpreter.parent.mkdir(parents=True, exist_ok=True)
                    interpreter.touch()
                return online_bootstrap.subprocess.CompletedProcess(
                    command, 0, stdout="", stderr=""
                )

            with patch.object(online_bootstrap, "find_uv", return_value=root / "uv.exe"):
                interpreter = online_bootstrap.provision_runtime(
                    "3.14.7", pyz_path, paths=paths, runner=run_uv
                )

        self.assertEqual(
            interpreter,
            (
                paths.environment("3.14.7", "1.0.1")
                / "Scripts"
                / "python.exe"
            ).resolve(),
        )
        self.assertEqual(len(calls), 3)
        install_command, install_kwargs = calls[0]
        self.assertIn(str(paths.python), install_command)
        self.assertEqual(install_kwargs["env"]["UV_PYTHON_INSTALL_DIR"], str(paths.python))
        sync_command, sync_kwargs = calls[2]
        self.assertIn("--locked", sync_command)
        self.assertEqual(sync_kwargs["env"]["UV_CACHE_DIR"], str(paths.cache))
        self.assertNotIn("pip", [command[1] for command, _kwargs in calls])


if __name__ == "__main__":
    unittest.main()
