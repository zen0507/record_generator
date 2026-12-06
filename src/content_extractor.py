"""Document extraction (.docx, .pdf, images via OCR) and intelligent question structure analysis."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import fitz
from PIL import Image


def _detect_line_role(line: str) -> str:
    s = line.strip()
    if not s:
        return "blank"
    if re.match(r"^(?:Note|NOTE|Hint|Instruction|Important)\s*:", s):
        return "note"
    if re.match(r"^\d+[.)]\s+", s):
        return "numbered"
    if re.match(r"^(?:\([a-zA-Z]\)|[a-zA-Z][.)])\s+", s):
        return "sub_alpha"
    if re.match(r"^(?:\([ivxIVX]+\)|[ivxIVX]+[.)])\s+", s):
        return "sub_roman"
    if re.match(r"^[-*•●◦▪➢–—]\s+", s):
        return "bullet"
    if len(s) < 70 and (s.endswith(":") or (s.isupper() and len(s.split()) <= 6)):
        return "heading"
    return "paragraph"


def extract_from_docx(file_bytes: bytes) -> dict[str, Any]:
    """Extract paragraphs, list items, headings, and tables from a .docx file."""
    import docx

    doc = docx.Document(io.BytesIO(file_bytes))
    blocks: list[dict[str, Any]] = []
    text_lines: list[str] = []

    # Iterate document body elements in order so tables stay in position
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in doc.element.body:
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            txt = para.text.strip()
            if not txt:
                continue
            style_name = (para.style.name or "").lower() if para.style else ""
            if "heading" in style_name or "title" in style_name:
                blocks.append({"type": "heading", "text": txt})
                text_lines.append(txt)
            elif "list" in style_name or _detect_line_role(txt) in ("numbered", "bullet"):
                clean = re.sub(r"^(?:\d+[.)]\s+|[-*•●◦▪]\s+)", "", txt).strip()
                if "bullet" in style_name or _detect_line_role(txt) == "bullet":
                    if blocks and blocks[-1]["type"] == "bullet_list":
                        blocks[-1]["items"].append(clean)
                    else:
                        blocks.append({"type": "bullet_list", "items": [clean]})
                    text_lines.append(f"- {clean}")
                else:
                    if blocks and blocks[-1]["type"] == "numbered_list":
                        blocks[-1]["items"].append(clean)
                    else:
                        blocks.append({"type": "numbered_list", "items": [clean]})
                    idx = len(blocks[-1]["items"])
                    text_lines.append(f"{idx}. {clean}")
            else:
                blocks.append({"type": "paragraph", "text": txt})
                text_lines.append(txt)
        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc)
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            if rows:
                blocks.append({"type": "table", "rows": rows, "has_header": len(rows) > 1})
                for r in rows:
                    text_lines.append(" | ".join(r))

    return {
        "text": "\n".join(text_lines),
        "blocks": blocks,
        "source_type": "docx",
    }


def _ocr_pil_image(img: Image.Image) -> tuple[str, str]:
    """Run OCR on a PIL image using pytesseract, falling back to easyocr."""
    # Try pytesseract first (fast when Tesseract binary is installed)
    try:
        import pytesseract
        txt = pytesseract.image_to_string(img)
        if txt and txt.strip():
            return txt.strip(), "tesseract"
    except Exception:
        pass

    # Fallback to easyocr
    try:
        import easyocr
        import numpy as np

        reader = easyocr.Reader(["en"], gpu=False, verbose=False)
        results = reader.readtext(np.array(img.convert("RGB")), detail=0, paragraph=True)
        txt = "\n".join(str(r).strip() for r in results if str(r).strip())
        if txt:
            return txt, "easyocr"
    except Exception as exc:
        return "", f"OCR unavailable ({exc}). You can still paste or type text directly."

    return "", "No text detected in image."


def extract_from_pdf(file_bytes: bytes) -> dict[str, Any]:
    """Extract text from PDF via PyMuPDF, falling back to OCR for scanned pages."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    page_texts: list[str] = []
    used_ocr = False
    try:
        for page in doc:
            txt = (page.get_text("text") or "").strip()
            if not txt:
                # Scanned page fallback: render at 200 DPI and OCR
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_txt, _ = _ocr_pil_image(img)
                if ocr_txt:
                    txt = ocr_txt
                    used_ocr = True
            if txt:
                page_texts.append(txt)
    finally:
        doc.close()

    full_text = "\n\n".join(page_texts).strip()
    analysis = analyze_and_suggest_structure(full_text)
    return {
        "text": full_text,
        "blocks": analysis["suggested_blocks"],
        "source_type": "pdf_ocr" if used_ocr else "pdf",
    }


def extract_from_image(file_bytes: bytes) -> dict[str, Any]:
    """Extract text from an uploaded image (JPG, PNG, etc.) via OCR."""
    img = Image.open(io.BytesIO(file_bytes))
    txt, engine = _ocr_pil_image(img)
    analysis = analyze_and_suggest_structure(txt) if txt else {"suggested_blocks": []}
    return {
        "text": txt,
        "blocks": analysis["suggested_blocks"],
        "source_type": f"image ({engine})",
        "warning": "" if txt else engine,
    }


def analyze_and_suggest_structure(text: str) -> dict[str, Any]:
    """Analyze raw AIM/question text and suggest structured content blocks without altering meaning."""
    if not text or not text.strip():
        return {
            "original_text": "",
            "suggested_blocks": [],
            "detected_features": [],
            "recommended_format": "normal_paragraph",
            "suggestion_summary": "No text provided.",
        }

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[dict[str, Any]] = []
    detected: set[str] = set()
    table_buf: list[list[str]] = []

    def flush_table() -> None:
        if table_buf:
            blocks.append({"type": "table", "rows": list(table_buf), "has_header": len(table_buf) > 1})
            detected.add("tables")
            table_buf.clear()

    for raw in lines:
        s = raw.strip()
        if not s:
            flush_table()
            continue

        # Markdown/pipe table detection
        if "|" in s and s.count("|") >= 2:
            if re.match(r"^[\|\s:-]+$", s):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            table_buf.append(cells)
            continue
        flush_table()

        role = _detect_line_role(raw)
        if role == "heading":
            detected.add("headings")
            blocks.append({"type": "heading", "text": s})
        elif role == "note":
            detected.add("instructions")
            blocks.append({"type": "note", "text": s})
        elif role == "numbered":
            detected.add("numbered_lists")
            body = re.sub(r"^\s*\d+[.)]\s+", "", raw).strip()
            blocks.append({"type": "question", "text": body, "subquestions": [], "keep_together": True})
        elif role in ("sub_alpha", "sub_roman", "bullet"):
            detected.add("subquestions" if role != "bullet" else "bullet_lists")
            body = re.sub(r"^\s*(?:\([a-zA-Z0-9]+\)|[a-zA-Z0-9]+[.)]|[-*•●◦▪➢–—])\s+", "", raw).strip()
            if blocks and blocks[-1]["type"] == "question":
                blocks[-1]["subquestions"].append(body)
            elif blocks and blocks[-1]["type"] == "bullet_list":
                blocks[-1]["items"].append(body)
            else:
                blocks.append({"type": "bullet_list", "items": [body]})
        else:
            detected.add("paragraphs")
            blocks.append({"type": "paragraph", "text": s})

    flush_table()

    # Convert standalone single-question blocks without subquestions into a clean numbered_list
    # if there are multiple consecutive questions without subquestions
    has_subq = any(b["type"] == "question" and b.get("subquestions") for b in blocks)
    if not has_subq:
        consolidated: list[dict[str, Any]] = []
        for b in blocks:
            if b["type"] == "question":
                if consolidated and consolidated[-1]["type"] == "numbered_list":
                    consolidated[-1]["items"].append(b["text"])
                else:
                    consolidated.append({"type": "numbered_list", "items": [b["text"]]})
            else:
                consolidated.append(b)
        blocks = consolidated

    # If it's a single long paragraph with multiple sentences/tasks, suggest splitting into bullet points
    if len(blocks) == 1 and blocks[0]["type"] == "paragraph":
        para = blocks[0]["text"]
        sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", para) if x.strip()]
        if len(sentences) >= 3:
            detected.add("multiple_tasks")
            if sentences[0].endswith(":"):
                blocks = [
                    {"type": "paragraph", "text": sentences[0]},
                    {"type": "bullet_list", "items": sentences[1:]},
                ]
            else:
                blocks = [
                    {"type": "paragraph", "text": sentences[0]},
                    {"type": "bullet_list", "items": sentences[1:]},
                ]

    rec_fmt = "nested_qa" if has_subq else ("numbered" if "numbered_lists" in detected else ("bulleted" if "bullet_lists" in detected else "normal_paragraph"))
    summary_parts = []
    if "headings" in detected:
        summary_parts.append("headings")
    if "paragraphs" in detected:
        summary_parts.append("intro/body paragraphs")
    if "numbered_lists" in detected:
        summary_parts.append("numbered tasks")
    if "subquestions" in detected:
        summary_parts.append("nested subquestions")
    if "bullet_lists" in detected:
        summary_parts.append("bullet lists")
    if "tables" in detected:
        summary_parts.append("tables")
    if "instructions" in detected:
        summary_parts.append("notes/instructions")
    if "multiple_tasks" in detected:
        summary_parts.append("multi-sentence tasks split into bullets")

    summary = (
        "Detected: " + ", ".join(summary_parts) + "."
        if summary_parts
        else "Detected single paragraph."
    )

    return {
        "original_text": text.strip(),
        "suggested_blocks": blocks,
        "detected_features": sorted(detected),
        "recommended_format": rec_fmt,
        "suggestion_summary": summary,
    }
