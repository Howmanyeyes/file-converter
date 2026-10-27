from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog, QWidget

from offline_file_converter.models.selected_file import SelectedFile


def select_output_directory(
    parent: QWidget,
    strings: dict[str, str],
    configured_directory: Path | None,
    selected_files: tuple[SelectedFile, ...],
) -> tuple[bool, Path | None]:
    if configured_directory is not None or not any(
        item.from_clipboard for item in selected_files
    ):
        return True, configured_directory
    directory = QFileDialog.getExistingDirectory(
        parent, strings["clipboard_output_directory"],
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
    )
    return bool(directory), Path(directory) if directory else None
