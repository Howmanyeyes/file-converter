from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
import unicodedata
from unittest.mock import patch

from pypdf import PdfReader

from offline_file_converter.conversion.html_to_pdf import convert_html_files_to_pdf
from offline_file_converter.html_runtime import find_html_renderer
from offline_file_converter.models.file_format import detect_file_format


class HtmlConversionTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def source(self, name='document.html', content='<meta charset="utf-8"><h1>Привет</h1>'):
        path = self.root / name
        path.write_text(content, encoding='utf-8')
        return path

    def convert(self, paths, destination=None):
        return convert_html_files_to_pdf(paths, destination, lambda *_: None)

    def test_browser_renders_local_css_grid_flex_javascript_and_images(self):
        from PIL import Image
        assets = self.root / 'ресурсы'
        assets.mkdir()
        Image.new('RGB', (80, 40), 'red').save(assets / 'пример.png')
        (assets / 'style.css').write_text(
            '@page{size:800px 1000px;margin:0} body{margin:20px}'
            '.grid{display:grid;grid-template-columns:1fr 1fr}'
            '.flex{display:flex;justify-content:space-between}', encoding='utf-8'
        )
        (assets / 'code.js').write_text(
            'document.querySelector("#dynamic").textContent="JavaScript работает";', encoding='utf-8'
        )
        source = self.source(content='''<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="ресурсы/style.css"><h1>Отчёт</h1>
<div class="grid"><p>LeftColumn</p><p>RightColumn</p></div>
<div class="flex"><p>FlexStart</p><p>FlexEnd</p></div>
<img src="ресурсы/пример.png"><p id="dynamic"></p><script src="ресурсы/code.js"></script>''')
        reader = PdfReader(self.convert([source])[0])
        text = reader.pages[0].extract_text()
        self.assertIn('Отчёт', text)
        self.assertIn('JavaScript работает', text)
        self.assertGreaterEqual(len(reader.pages[0].images), 1)
        import pypdfium2 as pdfium
        from offline_file_converter.pdfium_runtime import PDFIUM_LOCK
        positions = {}
        with PDFIUM_LOCK:
            document = pdfium.PdfDocument(str(self.root / 'document.pdf'))
            page = document[0]
            text_page = page.get_textpage()
            try:
                for key in ('LeftColumn', 'RightColumn', 'FlexStart', 'FlexEnd'):
                    search = text_page.search(key)
                    try:
                        index, count = search.get_next()
                        positions[key] = text_page.get_charbox(index)[0]
                    finally:
                        search.close()
            finally:
                text_page.close()
                page.close()
                document.close()
        self.assertGreater(positions['RightColumn'], positions['LeftColumn'] + 200)
        self.assertGreater(positions['FlexEnd'], positions['FlexStart'] + 200)
        self.assertAlmostEqual(float(reader.pages[0].mediabox.width), 600, delta=2)

    def test_uses_screen_styles_and_preserves_backgrounds(self):
        source = self.source(content='''<style>
@media print { .screen {display:none} }
@media screen { .print {display:none} }
body {background:#ffeecc}
</style><p class="screen">ScreenContent</p><p class="print">PrintContent</p>''')
        page = PdfReader(self.convert([source])[0]).pages[0]
        self.assertIn('ScreenContent', page.extract_text())
        self.assertNotIn('PrintContent', page.extract_text())
        import pypdfium2 as pdfium
        from offline_file_converter.pdfium_runtime import PDFIUM_LOCK
        with PDFIUM_LOCK:
            document = pdfium.PdfDocument(str(self.root / 'document.pdf'))
            rendered_page = document[0]
            bitmap = rendered_page.render(scale=1)
            try:
                pixel = bitmap.to_pil().convert('RGB').getpixel((40, 40))
                self.assertEqual(pixel, (255, 238, 204))
            finally:
                bitmap.close()
                rendered_page.close()
                document.close()

    def test_multiple_pages_and_legacy_encoding(self):
        source = self.root / 'legacy.HTM'
        source.write_bytes(('<meta charset="windows-1251"><h1>Кириллица</h1>'
                            + '<p>Строка документа</p>' * 150).encode('cp1251'))
        self.assertEqual(detect_file_format(source), 'html')
        reader = PdfReader(self.convert([source])[0])
        self.assertGreater(len(reader.pages), 1)
        self.assertIn('Кириллица', reader.pages[0].extract_text())

    def test_blocks_http_images_scripts_fetch_and_websockets(self):
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'secret network resource')
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f'http://127.0.0.1:{server.server_port}'
            source = self.source(content=f'''<h1>Offline</h1>
<link rel="stylesheet" href="{origin}/style.css"><img src="{origin}/image.png">
<script src="{origin}/code.js"></script><script>
fetch("{origin}/fetch").catch(()=>{{}});
new WebSocket("ws://127.0.0.1:{server.server_port}/socket");
</script>''')
            reader = PdfReader(self.convert([source])[0])
            self.assertIn('Offline', unicodedata.normalize('NFKC', reader.pages[0].extract_text()))
            self.assertEqual(requests, [])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_batch_output_progress_and_existing_pdf_are_preserved(self):
        sources = [self.source('one.html'), self.source('two.htm')]
        destination = self.root / 'output'
        destination.mkdir()
        (destination / 'one.pdf').write_bytes(b'existing result')
        progress = []
        outputs = convert_html_files_to_pdf(sources, destination, lambda *v: progress.append(v))
        self.assertEqual([path.name for path in outputs], ['one_2.pdf', 'two.pdf'])
        self.assertEqual(progress, [(1, 2), (2, 2)])
        self.assertEqual((destination / 'one.pdf').read_bytes(), b'existing result')

    def test_failed_batch_rolls_back_new_outputs(self):
        source = self.source()
        with self.assertRaises(FileNotFoundError):
            self.convert([source, self.root / 'missing.html'])
        self.assertEqual(list(self.root.iterdir()), [source])

    def test_partial_renderer_output_is_removed(self):
        source = self.source()
        def fail(source, output):
            output.write_bytes(b'partial PDF')
            raise RuntimeError('render failure')
        with patch('offline_file_converter.conversion.html_to_pdf.render_html_to_pdf', side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, 'render failure'):
                self.convert([source])
        self.assertEqual(list(self.root.iterdir()), [source])

    def test_empty_input_is_rejected(self):
        with self.assertRaises(ValueError):
            self.convert([])

    def test_html_detection_checks_content_and_unicode_boms(self):
        for encoding in ('utf-8-sig', 'utf-16', 'utf-32'):
            source = self.root / 'unicode.HTML'
            source.write_bytes('<html><p>Привет</p></html>'.encode(encoding))
            self.assertEqual(detect_file_format(source), 'html')
        for data in (b'not html', b'<!-- <html> -->', b'\x00\x01<html>'):
            source.write_bytes(data)
            self.assertIsNone(detect_file_format(source))

    def test_bundled_runtime_manifest_points_to_real_executables(self):
        import json
        runtime = find_html_renderer()
        manifest = json.loads((runtime / 'runtime.json').read_text())
        self.assertTrue((runtime / manifest['node']).is_file())
        self.assertTrue((runtime / manifest['browser']).is_file())
