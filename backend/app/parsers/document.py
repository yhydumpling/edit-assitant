from __future__ import annotations

import hashlib
from pathlib import Path

from app.models import Paragraph


def hash_text(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:12]


def format_line_label(line_no: int, total_lines: int) -> tuple[int, str]:
    """出版社校对行号规范：上半页用正数行号，下半页用倒数负行号（如 -1、-4）。"""
    rev = -(total_lines - line_no + 1)
    label = str(line_no) if line_no <= (total_lines + 1) // 2 else str(rev)
    return rev, label


def parse_document(file_path: str | Path) -> tuple[list[Paragraph], int, int]:
    """统一解析 PDF / Word / TXT，返回 (paragraphs, page_count, char_count)。"""
    path = Path(file_path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _parse_pdf(path)
    if ext == ".docx":
        return _parse_docx(path)
    return _parse_txt(path)


def _parse_pdf(path: Path) -> tuple[list[Paragraph], int, int]:
    import fitz  # PyMuPDF

    doc = fitz.open(path)
    paragraphs: list[Paragraph] = []
    idx = 0
    total_chars = 0

    for page_idx, page in enumerate(doc, start=1):
        blocks = page.get_text("dict").get("blocks", [])
        raw_lines: list[tuple[str, list[float]]] = []
        for b in blocks:
            if b.get("type") != 0:
                continue
            for line in b.get("lines", []):
                text = "".join(span.get("text", "") for span in line.get("spans", "")).strip()
                if text:
                    raw_lines.append((text, list(line["bbox"])))

        total_lines = len(raw_lines)
        for line_no, (text, bbox) in enumerate(raw_lines, start=1):
            rev, label = format_line_label(line_no, total_lines)
            paragraphs.append(
                Paragraph(
                    idx=idx,
                    page=page_idx,
                    line_no=line_no,
                    rev_line_no=rev,
                    line_label=label,
                    text=text,
                    para_hash=hash_text(text),
                    bbox=bbox,
                )
            )
            total_chars += len(text)
            idx += 1

    page_count = len(doc)
    doc.close()
    return paragraphs, page_count, total_chars


def _parse_docx(path: Path) -> tuple[list[Paragraph], int, int]:
    from docx import Document

    doc = Document(path)
    paragraphs: list[Paragraph] = []
    total_chars = 0
    non_empty = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    est_per_page = 28

    for idx, text in enumerate(non_empty):
        page = idx // est_per_page + 1
        line_in_page = idx % est_per_page + 1
        rev, label = format_line_label(line_in_page, est_per_page)
        paragraphs.append(
            Paragraph(
                idx=idx,
                page=page,
                line_no=line_in_page,
                rev_line_no=rev,
                line_label=label,
                text=text,
                para_hash=hash_text(text),
            )
        )
        total_chars += len(text)

    page_count = max(1, (len(non_empty) + est_per_page - 1) // est_per_page)
    return paragraphs, page_count, total_chars


def _parse_txt(path: Path) -> tuple[list[Paragraph], int, int]:
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    paragraphs: list[Paragraph] = []
    total_chars = 0
    total = len(lines) or 1
    for idx, text in enumerate(lines):
        rev, label = format_line_label(idx + 1, total)
        paragraphs.append(
            Paragraph(
                idx=idx,
                page=1,
                line_no=idx + 1,
                rev_line_no=rev,
                line_label=label,
                text=text,
                para_hash=hash_text(text),
            )
        )
        total_chars += len(text)
    return paragraphs, 1, total_chars
