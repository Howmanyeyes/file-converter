"""End-to-end check executed against each built distribution before release."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time


def _wait_for_action(action, app) -> None:
    deadline = time.monotonic() + 30
    while action._running and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    if action._running:
        raise RuntimeError("PDF conversion timed out")


def main() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QThreadPool
    from PySide6.QtGui import QColor, QImage
    from pypdf import PdfReader
    from offline_file_converter import __version__
    from offline_file_converter.app import create_application
    from offline_file_converter.conversion.html_to_pdf import convert_html_files_to_pdf
    from offline_file_converter.ui.main_window import MainWindow

    app = create_application()
    window = MainWindow()
    try:
        with TemporaryDirectory(prefix="offline-converter-smoke-") as directory:
            root = Path(directory)
            html = root / "browser.html"
            html.write_text(
                '<meta charset="utf-8"><style>div{display:grid;grid-template-columns:1fr 1fr}</style>'
                '<h1>Browser PDF</h1><div><p>One</p><p>Two</p></div><p id="js"></p>'
                '<script>document.querySelector("#js").textContent="JavaScript rendered";</script>',
                encoding="utf-8",
            )
            pdf = convert_html_files_to_pdf([html], root, lambda *_: None)[0]
            if "JavaScript rendered" not in PdfReader(pdf).pages[0].extract_text():
                raise RuntimeError("Browser render did not include JavaScript content")
            image = QImage(160, 100, QImage.Format.Format_RGB32)
            image.fill(QColor("#168bd2"))
            image.save(str(root / "screen.png"))
            markdown = root / "markdown.md"
            markdown.write_text(
                '# Markdown PDF\n\n![Screenshot](screen.png)\n\n'
                '| Feature | Result |\n| --- | --- |\n| Markdown | Ready |\n',
                encoding="utf-8",
            )
            window._drop_area.add_files([str(markdown)])
            markdown_action = window._markdown_to_pdf_action
            markdown_action.set_output_directory(root)
            markdown_action._activate()
            _wait_for_action(markdown_action, app)
            markdown_pdf = PdfReader(root / "markdown.pdf")
            if "Markdown PDF" not in markdown_pdf.pages[0].extract_text() or not markdown_pdf.pages[0].images:
                raise RuntimeError("Markdown render did not preserve text and screenshot")
            window._drop_area._preview_pool.waitForDone()
            for item in window._drop_area.ordered_files:
                window._drop_area.remove_file(item.id)
            for _ in range(2):
                app.clipboard().setImage(image)
                window._paste_action.trigger()
            if len(window._drop_area.ordered_files) != 2:
                raise RuntimeError("Clipboard images were not added")
            action = window._png_to_pdf_action
            action.set_output_directory(root)
            action._start_conversion()
            _wait_for_action(action, app)
            outputs = list(root.glob("Screenshot-*.pdf"))
            if len(outputs) != 1 or len(PdfReader(outputs[0]).pages) != 2:
                raise RuntimeError("Clipboard PDF did not contain two pages")
            QThreadPool.globalInstance().waitForDone()
            window._cleanup_clipboard()
        print(json.dumps({"version": __version__, "html": "ok", "markdown": "ok", "clipboard": "ok"}))
        return 0
    finally:
        window._cleanup_clipboard()
        window._settings_window.close()
        window.close()
