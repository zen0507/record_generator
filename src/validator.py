"""PDF page rendering helper for visual verification."""

from __future__ import annotations

from pathlib import Path
import fitz


def render_pdf_pages(pdf_path: str | Path, output_dir: str | Path, dpi: int = 150) -> list[Path]:
    """Render every page of `pdf_path` into PNG images inside `output_dir`."""
    pdf = Path(pdf_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    with fitz.open(pdf) as doc:
        for idx, page in enumerate(doc, start=1):
            img_path = out_dir / f"page_{idx:03d}.png"
            page.get_pixmap(dpi=dpi).save(str(img_path))
            saved.append(img_path)
    return saved
