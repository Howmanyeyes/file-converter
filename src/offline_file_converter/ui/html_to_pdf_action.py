from pathlib import Path

from PySide6.QtCore import Slot

from offline_file_converter.conversion.html_to_pdf import convert_html_files_to_pdf
from offline_file_converter.models.selected_file import SelectedFile
from offline_file_converter.ui.pdf_tools import PdfToolAction


class HtmlToPdfAction(PdfToolAction):
    def __init__(self, strings: dict[str, str]) -> None:
        super().__init__(strings, "html_to_pdf", "html_pdf_success", "html_pdf_failed")
        self._html_paths: tuple[Path, ...] = ()
        self.setObjectName("htmlConversionAction")
        self._button_shell.setObjectName("htmlConversionButton")
        self._run_button.setObjectName("htmlConversionRunButton")
        self._run_button.setToolTip(strings["html_conversion_description"])

    @Slot(object)
    def set_files(self, selected_files: tuple[SelectedFile, ...]) -> None:
        self._html_paths = tuple(
            item.path for item in selected_files if item.detected_format == "html"
        )
        if not self._running:
            self._set_status(None)
        self.setVisible(bool(self._html_paths))
        self._update_availability()

    def _update_availability(self) -> None:
        self._run_button.setEnabled(bool(self._html_paths) and not self._running)

    def _activate(self) -> None:
        if not self._html_paths:
            return
        paths = self._html_paths
        output_directory = self._output_directory
        self._start_operation(
            lambda progress: convert_html_files_to_pdf(paths, output_directory, progress)
        )
