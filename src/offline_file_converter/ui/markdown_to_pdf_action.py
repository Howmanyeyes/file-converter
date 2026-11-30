from pathlib import Path

from PySide6.QtCore import Slot

from offline_file_converter.conversion.markdown_to_pdf import convert_markdown_files_to_pdf
from offline_file_converter.models.selected_file import SelectedFile
from offline_file_converter.ui.pdf_tools import PdfToolAction


class MarkdownToPdfAction(PdfToolAction):
    def __init__(self, strings: dict[str, str]) -> None:
        super().__init__(strings, "markdown_to_pdf", "markdown_pdf_success", "markdown_pdf_failed")
        self._markdown_paths: tuple[Path, ...] = ()
        self.setObjectName("markdownConversionAction")
        self._button_shell.setObjectName("markdownConversionButton")
        self._run_button.setObjectName("markdownConversionRunButton")
        self._run_button.setToolTip(strings["markdown_conversion_description"])

    @Slot(object)
    def set_files(self, selected_files: tuple[SelectedFile, ...]) -> None:
        self._markdown_paths = tuple(
            item.path for item in selected_files if item.detected_format == "markdown"
        )
        if not self._running:
            self._set_status(None)
        self.setVisible(bool(self._markdown_paths))
        self._update_availability()

    def _update_availability(self) -> None:
        self._run_button.setEnabled(bool(self._markdown_paths) and not self._running)

    def _activate(self) -> None:
        if not self._markdown_paths:
            return
        paths = self._markdown_paths
        output_directory = self._output_directory
        self._start_operation(
            lambda progress: convert_markdown_files_to_pdf(paths, output_directory, progress)
        )
