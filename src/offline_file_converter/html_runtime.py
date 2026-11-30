import json
import os
from pathlib import Path
import signal
import subprocess
import sys


def find_html_renderer() -> Path:
    executable_directory = Path(sys.executable).resolve().parent
    candidates = (
        executable_directory.parent / "Resources/html-renderer",
        executable_directory / "html-renderer",
        Path(__file__).resolve().parents[2] / "vendor/html-renderer",
    )
    for candidate in candidates:
        if (candidate / "runtime.json").is_file():
            return candidate
    raise RuntimeError(
        "Отсутствует компонент конвертации HTML. Переустановите приложение. "
        "Для запуска из исходников выполните: python packaging/prepare_browser.py"
    )


def render_html_to_pdf(
    source: Path,
    output: Path,
    *,
    html_content: str | None = None,
    require_images: bool = False,
) -> None:
    runtime = find_html_renderer()
    manifest = json.loads((runtime / "runtime.json").read_text())
    configuration = {
        "driver": str(runtime / "driver/package"),
        "browser": str(runtime / manifest["browser"]),
        "source": str(source.resolve(strict=True)),
        "output": str(output.absolute()),
        "requireImages": require_images,
        "htmlContent": html_content,
    }
    script = Path(__file__).parent / "resources/render_html.cjs"
    options = {"start_new_session": True} if sys.platform != "win32" else {
        "creationflags": subprocess.CREATE_NO_WINDOW,
    }
    process = subprocess.Popen(
        [str(runtime / manifest["node"]), str(script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        **options,
    )
    try:
        stdout, stderr = process.communicate(json.dumps(configuration), timeout=90)
    except subprocess.TimeoutExpired as error:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise RuntimeError(f"HTML не удалось обработать за 90 секунд: {source.name}") from error
    if process.returncode:
        raise RuntimeError(f"Не удалось обработать {source.name}.\n{stderr.strip()[-2000:]}")
    if not output.is_file() or not output.read_bytes().startswith(b"%PDF-"):
        raise RuntimeError(f"Не удалось создать PDF из {source.name}.")
