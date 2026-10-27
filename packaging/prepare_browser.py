"""Download the offline browser at build time; users never need a download."""

import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import playwright


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    destination = root / "vendor/html-renderer"
    destination.mkdir(parents=True, exist_ok=True)
    browsers = destination / "browsers"
    subprocess.run(
        [sys.executable, "-m", "playwright", "install", "--only-shell", "chromium"],
        env=dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(browsers)),
        check=True,
    )
    driver_source = Path(playwright.__file__).parent / "driver"
    shutil.copytree(driver_source, destination / "driver", dirs_exist_ok=True)
    executable_name = "chrome-headless-shell.exe" if sys.platform == "win32" else "chrome-headless-shell"
    executables = sorted(path for path in browsers.rglob(executable_name) if path.is_file())
    if len(executables) != 1:
        raise RuntimeError(f"Expected one Chromium executable, found: {executables}")
    manifest = {
        "playwright_version": importlib.metadata.version("playwright"),
        "node": "driver/node.exe" if sys.platform == "win32" else "driver/node",
        "browser": executables[0].relative_to(destination).as_posix(),
    }
    (destination / "runtime.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Offline HTML renderer prepared: {destination}")


if __name__ == "__main__":
    main()
