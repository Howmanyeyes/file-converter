import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from offline_file_converter.app import main


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        from offline_file_converter.smoke_test import main as smoke_test
        raise SystemExit(smoke_test())
    raise SystemExit(main())
