import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QCoreApplication, QEvent, QMimeData, QSettings, QThreadPool, QUrl
from PySide6.QtGui import QColor, QImage, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pypdf import PdfReader

from offline_file_converter.app import create_application
from offline_file_converter.ui.main_window import MainWindow


class ClipboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_application()

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.settings_patch = patch(
            'offline_file_converter.settings.QSettings',
            lambda *_: QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat),
        )
        self.settings_patch.start()
        self.window = MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window._cleanup_clipboard()
        self.app.processEvents()
        QApplication.clipboard().clear()
        self.window._settings_window.close()
        self.window._settings_window.deleteLater()
        self.window.close()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.settings_patch.stop()
        self.directory.cleanup()

    def image(self, color='red'):
        image = QImage(320, 180, QImage.Format.Format_ARGB32)
        image.fill(QColor(color))
        image.setDotsPerMeterX(7559)
        image.setDotsPerMeterY(7559)
        return image

    def paste(self, image=None):
        QApplication.clipboard().setImage(image or self.image())
        self.window._paste_action.trigger()
        self.app.processEvents()

    def wait_for_action(self, action):
        deadline = time.monotonic() + 30
        while action._running and time.monotonic() < deadline:
            self.app.processEvents()
            QTest.qWait(10)
        self.assertFalse(action._running, 'Conversion timed out')
        QThreadPool.globalInstance().waitForDone()
        self.app.processEvents()

    def test_paste_creates_independent_snapshot_with_original_pixels_and_dpi(self):
        self.paste()
        item, = self.window._drop_area.ordered_files
        self.assertTrue(item.from_clipboard)
        self.assertEqual(item.detected_format, 'png')
        saved = QImage(str(item.path))
        self.assertEqual(saved.size(), self.image().size())
        self.assertEqual(saved.pixelColor(0, 0), QColor('red'))
        self.assertEqual(saved.dotsPerMeterX(), 7559)
        self.assertTrue(self.window._png_to_pdf_action.isVisible())
        QApplication.clipboard().setImage(self.image('blue'))
        self.assertEqual(QImage(str(item.path)).pixelColor(0, 0), QColor('red'))

    def test_native_paste_shortcut_adds_image(self):
        QApplication.clipboard().setImage(self.image())
        self.window.activateWindow()
        self.app.processEvents()
        QTest.keySequence(self.window, QKeySequence(QKeySequence.StandardKey.Paste))
        self.app.processEvents()
        self.assertEqual(len(self.window._drop_area.ordered_files), 1)

    def test_multiple_screenshots_make_one_pdf_in_card_order(self):
        self.paste(self.image('red'))
        self.paste(self.image('blue'))
        area = self.window._drop_area
        area._move_file(area.ordered_files[1].id, 0)
        with patch('offline_file_converter.ui.output_directory.QFileDialog.getExistingDirectory',
                   return_value=str(self.root)) as chooser:
            self.window._png_to_pdf_action._start_conversion()
        chooser.assert_called_once()
        self.wait_for_action(self.window._png_to_pdf_action)
        output, = self.root.glob('*.pdf')
        reader = PdfReader(output)
        self.assertEqual(len(reader.pages), 2)
        self.assertGreater(reader.pages[0].images[0].image.getpixel((0, 0))[2], 200)

    def test_cancel_destination_creates_no_result_and_keeps_snapshot(self):
        self.paste()
        item, = self.window._drop_area.ordered_files
        with patch('offline_file_converter.ui.output_directory.QFileDialog.getExistingDirectory', return_value=''):
            self.window._png_to_pdf_action._start_conversion()
        self.assertFalse(self.window._png_to_pdf_action._running)
        self.assertTrue(item.path.exists())
        self.assertEqual(list(item.path.parent.glob('*.pdf')), [])

    def test_configured_folder_works_for_pdf_and_jpeg_without_prompt(self):
        self.paste()
        for action in (self.window._png_to_pdf_action, self.window._png_to_jpeg_action):
            action.set_output_directory(self.root)
            with patch('offline_file_converter.ui.output_directory.QFileDialog.getExistingDirectory') as chooser:
                action._start_conversion()
                chooser.assert_not_called()
            self.wait_for_action(action)
        self.assertEqual(len(list(self.root.glob('*.pdf'))), 1)
        self.assertEqual(len(list(self.root.glob('*.jpg'))), 1)

    def test_plain_text_empty_image_and_mixed_inputs_do_not_replace_selection(self):
        QApplication.clipboard().setText('some text')
        self.window._paste_action.trigger()
        self.window._drop_area.add_clipboard_image(QImage())
        self.assertEqual(self.window._drop_area.ordered_files, ())
        source = self.root / 'document.html'
        source.write_text('<p>HTML</p>')
        self.window._drop_area.add_files([str(source)])
        self.paste()
        self.assertEqual(len(self.window._drop_area.ordered_files), 1)
        self.assertIn('Разные типы', self.window._drop_area._hint.text())

    def test_copied_local_files_are_deduplicated_and_not_temporary(self):
        path = self.root / 'original.png'
        self.image().save(str(path))
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        QApplication.clipboard().setMimeData(mime)
        self.window._paste_action.trigger()
        self.window._paste_action.trigger()
        item, = self.window._drop_area.ordered_files
        self.assertEqual(item.path, path)
        self.assertFalse(item.from_clipboard)

    def test_cleanup_waits_for_previews_then_removes_snapshots(self):
        self.paste()
        item, = self.window._drop_area.ordered_files
        self.window._drop_area.remove_file(item.id)
        self.assertTrue(item.path.exists())
        self.window._cleanup_clipboard()
        self.assertFalse(item.path.parent.exists())

    def test_html_action_is_available_in_current_edition(self):
        source = self.root / 'document.htm'
        source.write_text('<p>Browser PDF</p>')
        self.window._drop_area.add_files([str(source)])
        self.assertTrue(self.window._html_to_pdf_action.isVisible())
        self.assertFalse(self.window._png_to_pdf_action.isVisible())
        self.window._html_to_pdf_action._activate()
        self.wait_for_action(self.window._html_to_pdf_action)
        self.assertTrue((self.root / 'document.pdf').exists())

    def test_markdown_preview_pdf_action_and_file_picker(self):
        source = self.root / 'document.md'
        source.write_text('# Markdown PDF\n\n![Screenshot](screen.png)', encoding='utf-8')
        self.image().save(str(self.root / 'screen.png'))
        self.window._drop_area.add_files([str(source)])
        self.assertEqual(self.window._drop_area.selected_format, 'markdown')
        self.assertTrue(self.window._markdown_to_pdf_action.isVisible())
        self.assertFalse(self.window._html_to_pdf_action.isVisible())
        self.window._drop_area._preview_pool.waitForDone()
        self.app.processEvents()
        self.assertFalse(self.window._drop_area._cards[0]._source_image.isNull())
        with patch('offline_file_converter.ui.main_window.QFileDialog.getOpenFileNames', return_value=([], '')) as chooser:
            self.window._select_files()
        self.assertIn('*.md', chooser.call_args.args[3])
        destination = self.root / 'output'
        destination.mkdir()
        self.window._settings.set_output_directory(destination)
        self.window._markdown_to_pdf_action._activate()
        self.wait_for_action(self.window._markdown_to_pdf_action)
        reader = PdfReader(destination / 'document.pdf')
        self.assertIn('Markdown PDF', reader.pages[0].extract_text())
        self.assertEqual(len(reader.pages[0].images), 1)
