"""Focused tests for the pinned GDAL wheel downloader."""

import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import download_gdal_wheel


class DownloadGdalWheelTests(unittest.TestCase):
    def test_pinned_release_url_and_filename(self):
        self.assertEqual(
            download_gdal_wheel.WHEEL_URL,
            "https://github.com/cgohlke/geospatial-wheels/releases/download/"
            "v2025.3.30/gdal-3.10.2-cp310-cp310-win_amd64.whl",
        )
        self.assertEqual(
            download_gdal_wheel.WHEEL_FILENAME,
            "gdal-3.10.2-cp310-cp310-win_amd64.whl",
        )

    def test_successful_mocked_download_to_requested_destination(self):
        wheel_content = b"verified wheel fixture"
        expected_hash = hashlib.sha256(wheel_content).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "nested" / download_gdal_wheel.WHEEL_FILENAME
            mocked_response = io.BytesIO(wheel_content)
            opener = Mock(return_value=mocked_response)

            with patch.object(download_gdal_wheel, "WHEEL_SHA256", expected_hash):
                result = download_gdal_wheel.download_wheel(destination, opener=opener)

            self.assertEqual(result, destination)
            self.assertEqual(destination.read_bytes(), wheel_content)
            opener.assert_called_once_with(download_gdal_wheel.WHEEL_URL, timeout=60)
            self.assertEqual(list(destination.parent.glob("*.part")), [])

    def test_hash_mismatch_preserves_existing_destination_and_cleans_temporary_file(self):
        original_content = b"existing destination"
        incorrect_hash = hashlib.sha256(b"different content").hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / download_gdal_wheel.WHEEL_FILENAME
            destination.write_bytes(original_content)
            mocked_response = io.BytesIO(b"unverified content")

            with patch.object(download_gdal_wheel, "WHEEL_SHA256", incorrect_hash):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    download_gdal_wheel.download_wheel(
                        destination, opener=Mock(return_value=mocked_response)
                    )

            self.assertEqual(destination.read_bytes(), original_content)
            self.assertEqual(list(destination.parent.glob("*.part")), [])


if __name__ == "__main__":
    unittest.main()
