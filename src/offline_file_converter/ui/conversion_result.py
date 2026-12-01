from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMenu, QMessageBox, QPushButton, QWidget


class ConversionResultButton(QPushButton):
    """Keep successful outputs available after the transient status disappears."""

    def __init__(self, strings: dict[str, str], parent: QWidget) -> None:
        super().__init__(parent)
        self._strings = strings
        self._outputs: tuple[Path, ...] = ()
        self.setObjectName("conversionResultButton")
        self.setFixedWidth(220)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._open_single_output)
        self.clear_outputs()

    def clear_outputs(self) -> None:
        self._outputs = ()
        menu = self.menu()
        self.setMenu(None)
        if menu is not None:
            menu.deleteLater()
        self.setToolTip("")
        self.hide()

    def set_outputs(self, outputs: Sequence[Path]) -> None:
        self.clear_outputs()
        self._outputs = tuple(path.resolve() for path in outputs)
        if not self._outputs:
            return

        if len(self._outputs) == 1:
            self.setText(self._strings["open_converted_file"])
            self.setToolTip(str(self._outputs[0]))
        else:
            self.setText(self._strings["open_converted_files"].format(count=len(self._outputs)))
            menu = QMenu(self)
            menu.setObjectName("conversionResultsMenu")
            menu.setToolTipsVisible(True)
            names = Counter(path.name for path in self._outputs)
            for path in self._outputs:
                label = path.name if names[path.name] == 1 else str(path)
                action = menu.addAction(label.replace("&", "&&"))
                action.setToolTip(str(path))
                action.triggered.connect(lambda checked=False, target=path: self._open_path(target))
            menu.addSeparator()
            for folder in dict.fromkeys(path.parent for path in self._outputs):
                label = self._strings["open_result_folder"].format(folder=folder.name)
                action = menu.addAction(label.replace("&", "&&"))
                action.setToolTip(str(folder))
                action.triggered.connect(lambda checked=False, target=folder: self._open_path(target))
            self.setMenu(menu)
        self.show()

    def _open_single_output(self) -> None:
        if len(self._outputs) == 1:
            self._open_path(self._outputs[0])

    def _open_path(self, path: Path) -> None:
        if not path.exists():
            message = self._strings["converted_file_missing"].format(path=path)
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            message = self._strings["converted_file_open_failed"].format(path=path)
        else:
            return
        QMessageBox.warning(self, self._strings["open_result_error_title"], message)
