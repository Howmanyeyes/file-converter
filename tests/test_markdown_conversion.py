import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from PIL import Image
from pypdf import PdfReader

from offline_file_converter.conversion.markdown_to_pdf import (
    convert_markdown_files_to_pdf,
    markdown_to_html,
)
from offline_file_converter.models.file_format import detect_file_format


class MarkdownConversionTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def source(self, name='document.md', content='# Отчёт\n\nТекст документа.'):
        path = self.root / name
        path.write_text(content, encoding='utf-8')
        return path

    def image(self, name, color, size=(180, 80)):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', size, color).save(path)
        return path

    def convert(self, paths, destination=None):
        return convert_markdown_files_to_pdf(paths, destination, lambda *_: None)

    def test_all_image_forms_survive_in_pdf_from_another_directory(self):
        folder = 'картинки с пробелами'
        colors = ['#ff0000', '#00ff00', '#0000ff', '#ffff00', '#00ffff', '#ff00ff']
        images = [self.image(f'{folder}/Скрин {i}.png', color) for i, color in enumerate(colors)]
        embedded = base64.b64encode(images[4].read_bytes()).decode()
        source = self.source('Заметка с картинками.md', content=f'''# Документ со скриншотами

![Обычный](<{folder}/Скрин 0.png>)

![Изображение по ссылке][shot]

[shot]: <{folder}/Скрин 1.png>

<img src="{folder}/Скрин 2.png" alt="HTML-изображение">

![[{folder}/Скрин 3.png|180]]

![Встроенный](data:image/png;base64,{embedded})

![Абсолютный]({images[5].as_uri()})
''')
        source_bytes = source.read_bytes()
        destination = self.root / 'результаты'
        destination.mkdir()
        output, = self.convert([source], destination)
        reader = PdfReader(output)
        actual_colors = {
            image.image.convert('RGB').getpixel((0, 0))
            for page in reader.pages for image in page.images
        }
        self.assertEqual(actual_colors, {
            (255, 0, 0), (0, 255, 0), (0, 0, 255),
            (255, 255, 0), (0, 255, 255), (255, 0, 255),
        })
        self.assertEqual(source.read_bytes(), source_bytes)
        self.assertEqual(output.parent, destination)
        self.assertEqual(list(self.root.glob('*.html')), [])

    def test_formatting_code_lists_tables_links_and_footnotes(self):
        source = self.source(content='''# Заголовок

Текст с **выделением**, *курсивом*, ~~зачёркиванием~~ и [ссылкой](https://example.com).

1. Первый пункт
2. Второй пункт

- [x] Готовая задача
- [ ] Следующая задача

| Колонка A | Колонка B |
| --- | --- |
| Значение | Результат |

```python
print("Блок кода")
![[not-an-image.png]]
```

Пример `![[also-not-an-image.png]]` в строке.

Текст со сноской[^note].

[^note]: Содержимое сноски.
''')
        reader = PdfReader(self.convert([source])[0])
        text = ' '.join(' '.join(page.extract_text() for page in reader.pages).split())
        for expected in ('Заголовок', 'Готовая задача', 'Колонка A', 'Результат',
                         'Блок кода', 'not-an-image.png', 'Содержимое сноски'):
            self.assertIn(expected, text)
        annotations = [annotation.get_object() for page in reader.pages for annotation in page.get('/Annots', [])]
        urls = [annotation.get('/A', {}).get('/URI') for annotation in annotations]
        self.assertIn('https://example.com/', urls)
        # Footnotes must link inside the PDF instead of the temporary HTML file.
        self.assertTrue(any('/Dest' in annotation or annotation.get('/A', {}).get('/S') == '/GoTo'
                            for annotation in annotations))

    def test_long_screenshot_is_scaled_inside_page_without_clipping(self):
        import pypdfium2 as pdfium
        import pypdfium2.raw as pdfium_c
        from offline_file_converter.pdfium_runtime import PDFIUM_LOCK
        self.image('long.png', '#167ac6', size=(900, 6000))
        source = self.source(content='# Длинный скриншот\n\n![Скриншот](long.png)')
        output, = self.convert([source])
        with PDFIUM_LOCK:
            document = pdfium.PdfDocument(str(output))
            try:
                found = 0
                for index in range(len(document)):
                    page = document[index]
                    try:
                        width, height = page.get_size()
                        for image in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
                            left, bottom, right, top = image.get_bounds()
                            self.assertGreaterEqual(left, -1)
                            self.assertGreaterEqual(bottom, -1)
                            self.assertLessEqual(right, width + 1)
                            self.assertLessEqual(top, height + 1)
                            found += 1
                    finally:
                        page.close()
                self.assertEqual(found, 1)
            finally:
                document.close()

    def test_missing_image_is_an_error_and_batch_outputs_are_removed(self):
        good = self.source('good.md')
        broken = self.source('broken.md', '# Скриншот\n\n![Нет файла](missing.png)')
        with self.assertRaisesRegex(RuntimeError, 'missing.png'):
            self.convert([good, broken])
        self.assertEqual(list(self.root.glob('*.pdf')), [])
        self.assertEqual(list(self.root.glob('.*.tmp')), [])

    def test_remote_images_are_not_downloaded(self):
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(200)
                self.end_headers()
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            source = self.source(content=f'![Скрин](http://127.0.0.1:{server.server_port}/screen.png)')
            with self.assertRaisesRegex(RuntimeError, 'screen.png'):
                self.convert([source])
            self.assertEqual(requests, [])
            self.assertEqual(list(self.root.glob('*.pdf')), [])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_plain_text_unicode_boms_and_binary_detection(self):
        for encoding in ('utf-8', 'utf-8-sig', 'utf-16', 'utf-32'):
            source = self.root / 'Заметка.MD'
            source.write_bytes('Обычный текст без специальной разметки.'.encode(encoding))
            self.assertEqual(detect_file_format(source), 'markdown')
        for data in (b'\x00\x01binary', b'bad\x1btext', b'\xffinvalid UTF-8'):
            source.write_bytes(data)
            self.assertIsNone(detect_file_format(source))
        source = self.source(content='# О PDF\n\n```\n%PDF-1.7\n```')
        self.assertEqual(detect_file_format(source), 'markdown')
        self.assertEqual(detect_file_format(self.source('empty.markdown', '')), 'markdown')

    def test_batch_names_progress_and_existing_results(self):
        first = self.source('first.md')
        second = self.source('second.markdown')
        existing = self.root / 'first.pdf'
        existing.write_bytes(b'keep existing PDF')
        progress = []
        outputs = convert_markdown_files_to_pdf([first, second], None, lambda *value: progress.append(value))
        self.assertEqual([path.name for path in outputs], ['first_2.pdf', 'second.pdf'])
        self.assertEqual(progress, [(1, 2), (2, 2)])
        self.assertEqual(existing.read_bytes(), b'keep existing PDF')

    def test_read_only_source_folder_with_custom_destination(self):
        import os
        source_folder = self.root / 'source'
        source_folder.mkdir()
        source = source_folder / 'document.md'
        source.write_text('# Документ\n\n![Скрин](screen.png)', encoding='utf-8')
        Image.new('RGB', (100, 60), 'green').save(source_folder / 'screen.png')
        destination = self.root / 'output'
        destination.mkdir()
        try:
            if os.name != 'nt':
                source_folder.chmod(0o555)
            output, = self.convert([source], destination)
            self.assertTrue(output.is_file())
            self.assertEqual({path.name for path in source_folder.iterdir()}, {'document.md', 'screen.png'})
        finally:
            source_folder.chmod(0o755)

    def test_wiki_images_inside_code_remain_literal(self):
        html = markdown_to_html('`![[inline.png]]`\n\n```\n![[code.png]]\n```', self.root / 'example.md')
        self.assertNotIn('<img ', html)
        self.assertIn('![[inline.png]]', html)
        self.assertIn('![[code.png]]', html)

    def test_empty_batch_and_invalid_encoding_are_errors(self):
        with self.assertRaises(ValueError):
            self.convert([])
        source = self.root / 'invalid.md'
        source.write_bytes(b'\xffinvalid')
        with self.assertRaisesRegex(ValueError, 'UTF-8'):
            self.convert([source])
