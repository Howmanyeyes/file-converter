from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import uuid4

from offline_file_converter.html_runtime import render_html_to_pdf


def convert_html_files_to_pdf(
    paths: Sequence[Path],
    output_directory: Path | None,
    progress_callback: Callable[[int, int], None],
) -> list[Path]:
    if not paths:
        raise ValueError("Не выбраны HTML-файлы.")
    outputs: list[Path] = []
    try:
        for index, source in enumerate(paths):
            destination = output_directory or source.parent
            output = _available_output_path(destination, source.stem)
            temporary = output.with_name(f".{output.name}.{uuid4().hex}.tmp")
            try:
                render_html_to_pdf(source, temporary)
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
