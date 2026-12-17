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


def _join_cjk_lines(lines: list[str]) -> str:
    """将同一 PDF 段落内的多行自然拼接，中文之间不插入多余空格，英文词间保留空格。"""
    if not lines:
        return ""
    out = lines[0]
    for nxt in lines[1:]:
        if not nxt:
            continue
        # 英文/数字跨行拼接补空格，中文直接无缝拼接
        if out[-1].isascii() and out[-1].isalnum() and nxt[0].isascii() and nxt[0].isalnum():
            out += " " + nxt
        else:
            out += nxt
    return out


def _parse_pdf(path: Path) -> tuple[list[Paragraph], int, int]:
    """按 PDF 文本块合并完整段落，同时保留首行在当页的正/倒数行号，避免句子被行尾劈断。"""
    import fitz  # PyMuPDF

    doc = fitz.open(path)
    paragraphs: list[Paragraph] = []
    idx = 0
    total_chars = 0

    for page_idx, page in enumerate(doc, start=1):
        blocks = page.get_text("dict").get("blocks", [])
        # 先统计当页总可视行数，并记录每个文本块的起始行号
        page_blocks: list[tuple[int, str, list[float]]] = []
        cursor_line = 0
        for b in blocks:
            if b.get("type") != 0:
                continue
            block_lines: list[str] = []
            for line in b.get("lines", []):
                txt = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if txt:
                    block_lines.append(txt)
            if not block_lines:
                continue
            start_line = cursor_line + 1
            cursor_line += len(block_lines)
            merged = _join_cjk_lines(block_lines)
            page_blocks.append((start_line, merged, list(b["bbox"])))

        total_lines = max(1, cursor_line)
        for start_line, text, bbox in page_blocks:
            rev, label = format_line_label(start_line, total_lines)
            paragraphs.append(
                Paragraph(
                    idx=idx,
                    page=page_idx,
                    line_no=start_line,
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
