import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from offline_file_converter.app import create_application
from offline_file_converter.i18n import load_strings
from offline_file_converter.ui.conversion_result import ConversionResultButton
from offline_file_converter.ui.html_to_pdf_action import HtmlToPdfAction
from offline_file_converter.ui.markdown_to_pdf_action import MarkdownToPdfAction
from offline_file_converter.ui.jpeg_actions import (
    JpegCompressAction, JpegMergeAction, JpegToPdfAction, JpegToPngAction,
)
from offline_file_converter.ui.office_actions import (
    OfficeToJpegAction, OfficeToPdfAction, OfficeToPngAction,
)
from offline_file_converter.ui.pdf_to_jpeg_action import PdfToJpegAction
from offline_file_converter.ui.pdf_to_png_action import PdfToPngAction
from offline_file_converter.ui.pdf_tools import PdfCompressAction, PdfMergeAction, PdfSplitAction
from offline_file_converter.ui.png_to_jpeg_action import PngToJpegAction
from offline_file_converter.ui.png_to_pdf_action import PngToPdfAction
from offline_file_converter.ui.png_tools import PngCompressAction, PngMergeAction


class ConversionResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_application()
        cls.strings = load_strings()

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.root = Path(self.directory.name).resolve()
        self.parent = QWidget()
        self.button = ConversionResultButton(self.strings, self.parent)
        self.parent.show()
        self.app.processEvents()

    def tearDown(self):
        self.parent.close()
        self.parent.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def output(self, name="Результат #1 & готово.pdf"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"output")
        return path

    def test_single_click_opens_exact_output_in_default_application(self):
        output = self.output()
        with patch("offline_file_converter.ui.conversion_result.QDesktopServices.openUrl", return_value=True) as open_url:
            self.button.set_outputs([output])
            open_url.assert_not_called()
            self.assertTrue(self.button.isVisible())
            self.assertEqual(self.button.text(), "Открыть файл")
            QTest.mouseClick(self.button, Qt.MouseButton.LeftButton)
        open_url.assert_called_once_with(QUrl.fromLocalFile(str(output)))

    def test_batch_menu_opens_selected_file_or_its_folder(self):
        outputs = [self.output("one/страница.png"), self.output("two/страница.png")]
        self.button.set_outputs(outputs)
        actions = self.button.menu().actions()
        self.assertNotEqual(actions[0].text(), actions[1].text())
        with patch("offline_file_converter.ui.conversion_result.QDesktopServices.openUrl", return_value=True) as open_url:
            actions[1].trigger()
            open_url.assert_called_once_with(QUrl.fromLocalFile(str(outputs[1])))
            open_url.reset_mock()
            actions[-1].trigger()
            open_url.assert_called_once_with(QUrl.fromLocalFile(str(outputs[1].parent)))

    def test_missing_file_or_failed_system_open_shows_an_error(self):
        output = self.output()
        self.button.set_outputs([output])
        with patch("offline_file_converter.ui.conversion_result.QMessageBox.warning") as warning:
            with patch("offline_file_converter.ui.conversion_result.QDesktopServices.openUrl", return_value=False):
                self.button.click()
            warning.assert_called_once()
            warning.reset_mock()
            output.unlink()
            with patch("offline_file_converter.ui.conversion_result.QDesktopServices.openUrl") as open_url:
                self.button.click()
                open_url.assert_not_called()
            warning.assert_called_once()
            self.assertIn(str(output), warning.call_args.args[2])

    def test_new_results_replace_menu_and_empty_results_hide_button(self):
        self.button.set_outputs([self.output("one.pdf"), self.output("two.pdf")])
        output = self.output("latest.pdf")
        self.button.set_outputs([output])
        self.assertIsNone(self.button.menu())
        with patch("offline_file_converter.ui.conversion_result.QDesktopServices.openUrl", return_value=True) as open_url:
            self.button.click()
            open_url.assert_called_once_with(QUrl.fromLocalFile(str(output)))
        self.button.set_outputs([])
        self.assertTrue(self.button.isHidden())

    def test_all_actions_keep_outputs_after_status_timeout_and_clear_on_reset_or_failure(self):
        output = self.output()
        classes = (
            HtmlToPdfAction, MarkdownToPdfAction, PdfToPngAction, PdfToJpegAction,
            PngToPdfAction, PngToJpegAction, PdfSplitAction, PdfMergeAction, PdfCompressAction,
            PngCompressAction, PngMergeAction, JpegCompressAction, JpegMergeAction,
            JpegToPdfAction, JpegToPngAction, OfficeToPdfAction, OfficeToPngAction, OfficeToJpegAction,
        )
        for action_class in classes:
            with self.subTest(action=action_class.__name__):
                action = action_class(self.strings)
                action.setParent(self.parent)
                action.show()
                succeeded = getattr(action, "_operation_succeeded", None) or action._conversion_succeeded
                failed = getattr(action, "_operation_failed", None) or action._conversion_failed
                succeeded([output])
                self.app.processEvents()
                action.layout().activate()
                self.assertFalse(action._result_button.isHidden())
                self.assertGreater(action._result_button.y(), action._button_shell.geometry().bottom())
                self.assertGreaterEqual(action.height(), action._result_button.geometry().bottom() + 1)
                action._status_animation.setCurrentTime(action._status_animation.duration())
                self.assertTrue(action._status_badge.isHidden())
                self.assertFalse(action._result_button.isHidden())
                with patch("offline_file_converter.ui.conversion_result.QDesktopServices.openUrl", return_value=True) as open_url:
                    action._result_button.click()
                    open_url.assert_called_once_with(QUrl.fromLocalFile(str(output)))
                action._set_status(None)
                self.assertTrue(action._result_button.isHidden())
                succeeded([output])
                failed("failure")
                self.assertTrue(action._result_button.isHidden())
                action.deleteLater()


if __name__ == "__main__":
    unittest.main()
