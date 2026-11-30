from pathlib import Path
import re
from typing import Literal, TypeAlias
from zipfile import BadZipFile, ZipFile

from offline_file_converter.models.markdown_document import MARKDOWN_SUFFIXES, is_markdown_file


FileFormat: TypeAlias = Literal[
    "pdf",
    "png",
    "jpeg",
    "html",
    "markdown",
    "word",
    "powerpoint",
]

PDF_SIGNATURE = b"%PDF-"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
COMPOUND_DOCUMENT_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def detect_file_format(path: Path) -> FileFormat | None:
    try:
        with path.open("rb") as source:
            header = source.read(1024)
    except OSError:
        return None

    if header.startswith(PNG_SIGNATURE):
        return "png"
    if header.startswith(JPEG_SIGNATURE):
        return "jpeg"
    if path.suffix.lower() in MARKDOWN_SUFFIXES and not header.lstrip().startswith(PDF_SIGNATURE):
        return "markdown" if is_markdown_file(path) else None
    if PDF_SIGNATURE in header:
        return "pdf"
    if path.suffix.lower() in {".html", ".htm"}:
        try:
            with path.open("rb") as source:
                prefix = source.read(65536)
            encoding = "utf-8-sig"
            if prefix.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
                encoding = "utf-32"
            elif prefix.startswith((b"\xff\xfe", b"\xfe\xff")):
                encoding = "utf-16"
            text = prefix.decode(encoding, errors="replace")
        except OSError:
            return None
        text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        if "\x00" not in text and re.search(r"<(?:!doctype\s+html\b|[a-z][\w:-]*\b)", text, re.IGNORECASE):
            return "html"
        return None
    office_format = _detect_office_format(path, header)
    if office_format is not None:
        return office_format
    return None


def _detect_office_format(
    path: Path,
    header: bytes,
) -> FileFormat | None:
    suffix = path.suffix.lower()
    if header.startswith(b"PK\x03\x04"):
        try:
            with ZipFile(path) as package:
                package_entries = set(package.namelist())
        except (OSError, BadZipFile):
            return None
        if "word/document.xml" in package_entries:
            return "word"
        if "ppt/presentation.xml" in package_entries:
            return "powerpoint"
        return None

    if not header.startswith(COMPOUND_DOCUMENT_SIGNATURE):
        return None
    if suffix == ".doc":
        return "word"
    if suffix == ".ppt":
        return "powerpoint"
    return None
