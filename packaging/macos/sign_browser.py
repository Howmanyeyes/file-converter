"""Sign bundled Node and Chromium executables before signing the app bundle."""

from pathlib import Path
import subprocess
import sys


MACH_O_SIGNATURES = {
    b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xce",
    b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca", b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca",
}


for path in Path(sys.argv[1]).rglob("*"):
    if not path.is_file() or path.is_symlink():
        continue
    with path.open("rb") as stream:
        signature = stream.read(4)
    if signature in MACH_O_SIGNATURES:
        subprocess.run(["codesign", "--force", "--sign", "-", str(path)], check=True)
