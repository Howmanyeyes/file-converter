import hashlib
from pathlib import Path
import sys


root = Path(__file__).resolve().parents[1]
version = (root / "packaging/version.txt").read_text().strip()
destination = Path(sys.argv[1])
expected = {
    f"OfflineFileConverter-{version}-{edition}-{platform}"
    for edition in ("full", "lite")
    for platform in (
        "macos-arm64.dmg", "windows-arm64-setup.exe", "windows-amd64-setup.exe",
    )
}
actual = {path.name for path in destination.iterdir() if path.suffix in {".dmg", ".exe"}}
if actual != expected:
    raise SystemExit(f"Installer set mismatch. Missing: {expected - actual}; unexpected: {actual - expected}")
checksums = []
for name in sorted(expected):
    with (destination / name).open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    checksums.append(f"{digest}  {name}\n")
(destination / "SHA256SUMS.txt").write_text("".join(checksums))
