import codecs
from pathlib import Path


MARKDOWN_SUFFIXES = {".md", ".markdown"}


def _encoding(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return "utf-32"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    return "utf-8-sig"


def is_markdown_file(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            prefix = stream.read(65536)
        # A prefix may end halfway through a Unicode character.
        text = codecs.getincrementaldecoder(_encoding(prefix))().decode(prefix, final=False)
    except (OSError, UnicodeError):
        return False
    return not any((ord(char) < 32 and char not in "\t\n\r") or char == "\x7f" for char in text)


def read_markdown(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode(_encoding(data))
    except UnicodeError as error:
        raise ValueError(f"Не удалось прочитать {path.name}. Сохраните Markdown в UTF-8.") from error
