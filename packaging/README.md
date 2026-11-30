# Сборка и выпуск

Используется Python 3.13. Установите `requirements.txt`, затем выполните
`python packaging/prepare_browser.py`. Скрипт загружает Chromium Headless Shell
и копирует Node/Playwright в `vendor/html-renderer`. Сборщики приложений запускают
этот шаг автоматически и включают весь runtime в Full и Lite.

При обычном запуске приложение ничего не загружает. HTML открывается в отдельном
изолированном браузерном контексте: сетевые запросы, WebSocket и service workers
отключены; локальные CSS, изображения, шрифты и JavaScript доступны.
Используются экранные стили и фоновые цвета, страницы PDF — A4 либо размер,
заданный в CSS `@page`.

Markdown (`.md`, `.markdown`) разбирается `markdown-it-py` с GitHub-подобной
разметкой и сносками, затем печатается тем же Chromium. HTML подставляется под
URL исходного Markdown-файла: картинки с относительными путями, в том числе
в соседних папках, и внутренние ссылки сохраняют правильные адреса.
Поддерживаются также HTML-изображения и `![[путь/изображение.png]]`.
Markdown требует успешной загрузки всех изображений; отсутствующие и сетевые
ресурсы приводят к понятной ошибке, без частичного PDF.

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python main.py --smoke-test
./packaging/macos/build_installer_full.sh
./packaging/macos/build_installer_lite.sh
```

`--smoke-test` доступен и в собранном приложении: он проверяет встроенный браузер,
JavaScript, Markdown со скриншотом и создание двухстраничного PDF из буфера обмена, затем завершает
процесс с кодом 0 при успехе. Используется отдельный offscreen-буфер Qt.

Windows-сборки запускаются workflow `Build Windows installers`. На Windows
ARM64 Node и приложение нативные; Chromium AMD64 работает через встроенную
совместимость Windows 11.

Для выпуска обновите `packaging/version.txt`, версию пакета и `RELEASE_NOTES.md`.
Отправка тега `v<версия>` запускает workflow `Release all installers`:

1. Тесты Full/Lite на macOS ARM64, Windows AMD64 и ARM64.
2. Сборка шести установщиков и проверка собранных приложений.
3. Проверка полного набора файлов и расчёт SHA-256.
4. Публикация GitHub Release с установщиками, суммами и описанием.

Релиз публикуется только при успешном завершении всех сборок и проверок.
