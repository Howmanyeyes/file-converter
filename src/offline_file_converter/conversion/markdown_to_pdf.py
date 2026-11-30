from collections.abc import Callable, Sequence
from html import escape
from importlib.resources import files
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import uuid4

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin

from offline_file_converter.html_runtime import render_html_to_pdf
from offline_file_converter.models.markdown_document import read_markdown


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".avif", ".apng", ".ico"}


def _wiki_image(state: StateInline, silent: bool) -> bool:
    """Handle Obsidian image embeds without changing fenced or inline code."""
    start = state.pos
    if not state.src.startswith("![[", start):
        return False
    end = state.src.find("]]", start + 3)
    if end == -1:
        return False
    target, _, label = state.src[start + 3:end].partition("|")
    target = target.strip()
    if "\n" in target or Path(urlsplit(target).path).suffix.lower() not in IMAGE_SUFFIXES:
        return False
    if not silent:
        token = state.push("image", "img", 0)
        token.attrSet("src", state.md.normalizeLink(target))
        alt = Token("text", "", 0)
        alt.content = label or Path(target).name
        token.children = [alt]
        dimensions = re.fullmatch(r"(\d+)(?:x(\d+))?", label.strip())
        if dimensions:
            token.attrSet("width", dimensions[1])
            if dimensions[2]:
                token.attrSet("style", f"width:{dimensions[1]}px;height:{dimensions[2]}px;object-fit:contain")
    state.pos = end + 2
    return True


def markdown_to_html(text: str, source: Path) -> str:
    parser = (
        MarkdownIt("gfm-like2", {"html": True})
        .use(footnote_plugin)
        .use(anchors_plugin, min_level=1, max_level=6)
    )
    validate_link = parser.validateLink
    # Local file URLs are useful in a desktop converter; rendering stays offline.
    parser.validateLink = lambda url: urlsplit(url).scheme.lower() == "file" or validate_link(url)
    parser.inline.ruler.before("image", "wiki_image", _wiki_image)
    body = parser.render(text)
    stylesheet = files("offline_file_converter.resources.styles").joinpath("markdown.css").read_text(encoding="utf-8")
    return (
        '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        f'<title>{escape(source.stem)}</title>'
        f'<style>{stylesheet}</style></head><body><main class="markdown-body">{body}</main>'
        '</body></html>'
    )


def convert_markdown_files_to_pdf(
    paths: Sequence[Path],
    output_directory: Path | None,
    progress_callback: Callable[[int, int], None],
) -> list[Path]:
    if not paths:
        raise ValueError("Не выбраны Markdown-файлы.")
    outputs: list[Path] = []
    try:
        for index, source in enumerate(paths):
            destination = output_directory or source.parent
            output = _available_output_path(destination, source.stem)
            temporary = output.with_name(f".{output.name}.{uuid4().hex}.tmp")
            try:
                render_html_to_pdf(
                    source,
                    temporary,
                    html_content=markdown_to_html(read_markdown(source), source),
                    require_images=True,
                )
                temporary.replace(output)
            finally:
                temporary.unlink(missing_ok=True)
            outputs.append(output)
            progress_callback(index + 1, len(paths))
        return outputs
    except Exception:
        for output in outputs:
            output.unlink(missing_ok=True)
        raise


def _available_output_path(destination: Path, stem: str) -> Path:
    version = 1
    while True:
        suffix = "" if version == 1 else f"_{version}"
        candidate = destination / f"{stem}{suffix}.pdf"
        if not candidate.exists():
            return candidate
        version += 1
