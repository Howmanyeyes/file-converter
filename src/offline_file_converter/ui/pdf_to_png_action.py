from importlib.resources import files
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    Signal,
    Slot,
)
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from offline_file_converter.conversion.pdf_to_png import convert_pdf_files_to_png
from offline_file_converter.models.selected_file import SelectedFile
from offline_file_converter.ui.conversion_result import ConversionResultButton


def _load_icon(name: str) -> QIcon:
    resource = files("offline_file_converter.resources.icons").joinpath(name)
    return QIcon(str(resource))


class ConversionSignals(QObject):
    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)


class PdfToPngWorker(QRunnable):
    def __init__(
        self,
        paths: tuple[Path, ...],
        dpi: int,
        output_directory: Path | None,
        export_mode: str,
    ) -> None:
        super().__init__()
        self._paths = paths
        self._dpi = dpi
        self._output_directory = output_directory
        self._export_mode = export_mode
        self.signals = ConversionSignals()

    @Slot()
    def run(self) -> None:
        try:
            outputs = convert_pdf_files_to_png(
                self._paths,
                self._dpi,
                self._output_directory,
                self._export_mode,
                self.signals.progress.emit,
            )
        except Exception as error:
            details = str(error).strip() or error.__class__.__name__
            self.signals.failed.emit(details)
            return

        self.signals.succeeded.emit(outputs)


class PdfToPngAction(QFrame):
    def __init__(self, strings: dict[str, str]) -> None:
        super().__init__()
        self._strings = strings
        self._pdf_paths: tuple[Path, ...] = ()
        self._dpi = 150
        self._output_directory: Path | None = None
        self._export_mode = "separate"
        self._running = False
        self._worker: PdfToPngWorker | None = None

        self.setObjectName("pdfToPngAction")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self._button_shell = QFrame()
        self._button_shell.setObjectName("pdfToPngButton")
        self._button_shell.setFixedSize(220, 46)

        button_layout = QHBoxLayout(self._button_shell)
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.setSpacing(0)

        self._run_button = QPushButton(self._strings["pdf_to_png"])
        self._run_button.setObjectName("pdfToPngRunButton")
        self._run_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._run_button.clicked.connect(self._start_conversion)

        button_layout.addWidget(self._run_button, stretch=1)

        self._status_badge = QFrame(self._button_shell)
        self._status_badge.setObjectName("conversionStatus")
        self._status_badge.setGeometry(84, 5, 52, 36)
        self._status_badge.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )

        self._status_icon = QLabel(self._status_badge)
        self._status_icon.setObjectName("conversionStatusIcon")
        self._status_icon.setGeometry(0, 2, 52, 27)
        self._status_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_icon.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )

        self._status_countdown = QProgressBar(self._status_badge)
        self._status_countdown.setObjectName("conversionStatusCountdown")
        self._status_countdown.setGeometry(6, 31, 40, 3)
        self._status_countdown.setRange(0, 100)
        self._status_countdown.setTextVisible(False)
        self._status_countdown.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )

        self._status_animation = QPropertyAnimation(
            self._status_countdown,
            b"value",
            self,
        )
        self._status_animation.setDuration(3000)
        self._status_animation.setStartValue(100)
        self._status_animation.setEndValue(0)
        self._status_animation.setEasingCurve(QEasingCurve.Type.Linear)
        self._status_animation.finished.connect(self._status_badge.hide)
        self._status_badge.hide()

        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self._result_button = ConversionResultButton(self._strings, self)
        layout.addWidget(
            self._button_shell,
        )
        layout.addWidget(self._result_button)

        self.hide()

    @Slot(object)
    def set_files(self, selected_files: tuple[SelectedFile, ...]) -> None:
        self._pdf_paths = tuple(
            item.path for item in selected_files if item.detected_format == "pdf"
        )
        if not self._running:
            self._set_status(None)
        self.setVisible(bool(self._pdf_paths))

    @Slot(int)
    def set_dpi(self, dpi: int) -> None:
        self._dpi = dpi
        if not self._running:
            self._set_status(None)

    @Slot(object)
    def set_output_directory(self, directory: Path | None) -> None:
        self._output_directory = directory
        if not self._running:
            self._set_status(None)

    @Slot(str)
    def set_export_mode(self, mode: str) -> None:
        self._export_mode = mode
        if not self._running:
            self._set_status(None)

    def _start_conversion(self) -> None:
        if self._running or not self._pdf_paths:
            return

        self._running = True
        self._set_status(None)
        self._run_button.setEnabled(False)
        self._run_button.setText(self._strings["conversion_starting"])

        self._worker = PdfToPngWorker(
            self._pdf_paths,
            self._dpi,
            self._output_directory,
            self._export_mode,
        )
        self._worker.signals.progress.connect(self._update_progress)
        self._worker.signals.succeeded.connect(self._conversion_succeeded)
        self._worker.signals.failed.connect(self._conversion_failed)
        QThreadPool.globalInstance().start(self._worker)

    @Slot(int, int)
    def _update_progress(self, completed: int, total: int) -> None:
        self._run_button.setText(
            self._strings["conversion_progress"].format(
                completed=completed,
                total=total,
            )
        )

    @Slot(object)
    def _conversion_succeeded(self, outputs: list[Path]) -> None:
        folders = sorted({str(output.parent) for output in outputs})
        tooltip = self._strings["conversion_success"].format(count=len(outputs))
        if folders:
            tooltip = f"{tooltip}\n" + "\n".join(folders)
        self._finish_conversion()
        self._set_status("success", tooltip)
        self._result_button.set_outputs(outputs)

    @Slot(str)
    def _conversion_failed(self, details: str) -> None:
        tooltip = f"{self._strings['conversion_failed']}\n{details}"
        self._finish_conversion()
        self._set_status("failure", tooltip)

    def _finish_conversion(self) -> None:
        self._running = False
        self._worker = None
        self._run_button.setText(self._strings["pdf_to_png"])
        self._run_button.setEnabled(True)

    def _set_status(self, status: str | None, tooltip: str = "") -> None:
        self._status_animation.stop()
        if status != "success":
            self._result_button.clear_outputs()
        if status is None:
            self._status_badge.hide()
            self._status_badge.setToolTip("")
            return

        icon_name = "status-success.svg" if status == "success" else "status-failure.svg"
        self._status_icon.setPixmap(_load_icon(icon_name).pixmap(QSize(22, 22)))
        self._status_badge.setProperty("status", status)
        self._status_badge.setToolTip(tooltip)
        self._status_badge.style().unpolish(self._status_badge)
        self._status_badge.style().polish(self._status_badge)
        self._status_countdown.setValue(100)
        self._status_badge.show()
        self._status_badge.raise_()
        self._status_animation.start()
