"""Download and verify the pinned Windows GDAL wheel."""

import argparse
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen


WHEEL_URL = (
    "https://github.com/cgohlke/geospatial-wheels/releases/download/"
    "v2025.3.30/gdal-3.10.2-cp310-cp310-win_amd64.whl"
)
WHEEL_FILENAME = "gdal-3.10.2-cp310-cp310-win_amd64.whl"
WHEEL_SHA256 = "a8b96d81bd8b26561fd32670e8e842176abce1bf89e4eaffd9e42754d04a6af5"


def download_wheel(destination, opener=None):
    """Download the pinned wheel and atomically install it after hash verification."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    opener = opener or urlopen
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".part", dir=destination.parent
    )
    temporary_path = Path(temporary_name)
    digest = hashlib.sha256()

    try:
        with os.fdopen(descriptor, "wb") as output:
            with opener(WHEEL_URL, timeout=60) as response:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    output.write(chunk)

        actual_sha256 = digest.hexdigest()
        if actual_sha256 != WHEEL_SHA256:
            raise ValueError(
                f"GDAL wheel SHA-256 mismatch: expected {WHEEL_SHA256}, "
                f"received {actual_sha256}"
            )

        os.replace(temporary_path, destination)
        return destination
    finally:
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination",
        required=True,
        help="path at which to stage the verified GDAL wheel",
    )
    args = parser.parse_args()
    download_wheel(args.destination)


if __name__ == "__main__":
    main()
