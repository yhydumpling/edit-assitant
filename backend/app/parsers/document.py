from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.models import Paragraph

SENTENCE_END = ("。", "！", "？", "：", "；", "”", "』", "」", "）", ".", "!", "?")
HEADING_RE = re.compile(r"^(第[一二三四五六七八九十百千0-9]+[章节篇部]|前言|序言|目录|参考文献|后记|附录|\d+(?:\.\d+){0,3}\s+[\u4e00-\u9fa5A-Za-z])")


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
    if not lines:
        return ""
    out = lines[0]
    for nxt in lines[1:]:
        if not nxt:
            continue
        if out[-1].isascii() and out[-1].isalnum() and nxt[0].isascii() and nxt[0].isalnum():
            out += " " + nxt
        else:
            out += nxt
    return out


def _should_merge_lines(
    prev_text: str,
    prev_bbox: list[float],
    cur_text: str,
    cur_bbox: list[float],
    body_left: float,
    body_right: float,
) -> bool:
    """
    判断排版 PDF 相邻两行是否属于同一自然段（解决方正/InDesign 每行各自独立成块导致的断句）：
    - 标题、页眉页脚纯数字、明显大段间距或首行缩进（新段开头）不合并；
    - 垂直间距正常、上一行接近版心右边界或行尾未以句末标点结束时合并。
    """
    if not prev_text or not cur_text:
        return False
    if prev_text.isdigit() or cur_text.isdigit():
        return False
    if HEADING_RE.match(prev_text) or HEADING_RE.match(cur_text):
        return False

    line_h = max(8.0, prev_bbox[3] - prev_bbox[1])
    v_gap = cur_bbox[1] - prev_bbox[3]
    # 垂直行距过大（超过 1.35 倍行高）或倒退（跨栏）说明换段
    if v_gap < -line_h * 0.5 or v_gap > line_h * 1.35:
        return False

    # 新行有明显首行缩进（右移超过 1.3 个字宽）说明是新自然段开头
    if cur_bbox[0] - body_left > line_h * 1.25:
        return False

    # 若上一行显著短于版心宽度且已以句号/问号/感叹号结尾，说明上一段已自然结束
    body_w = max(100.0, body_right - body_left)
    prev_near_right = (body_right - prev_bbox[2]) < body_w * 0.14
    if not prev_near_right and prev_text.endswith(SENTENCE_END):
        return False

    return True


def _parse_pdf(path: Path) -> tuple[list[Paragraph], int, int]:
    """智能跨行/跨页拼段解析 PDF，同时保留每段首行在原页的正/倒数行号。"""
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
                txt = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if txt:
                    raw_lines.append((txt, list(line["bbox"])))

        if not raw_lines:
            continue

        # 按 Y 坐标主序、X 坐标次序排序（保持单栏自然阅读流）
        raw_lines.sort(key=lambda it: (round(it[1][1] / 4), it[1][0]))
        total_lines = len(raw_lines)
        xs_left = sorted(it[1][0] for it in raw_lines)
        xs_right = sorted(it[1][2] for it in raw_lines)
        body_left = xs_left[max(0, int(len(xs_left) * 0.15))]
        body_right = xs_right[min(len(xs_right) - 1, int(len(xs_right) * 0.85))]

        # 按排版几何与标点规则合并为完整自然段
        groups: list[tuple[int, list[str], list[float]]] = []
        for line_no, (txt, bbox) in enumerate(raw_lines, start=1):
            if groups and _should_merge_lines(groups[-1][1][-1], groups[-1][2], txt, bbox, body_left, body_right):
                groups[-1][1].append(txt)
                # 用最新一行的 bbox 供下一行测距
                groups[-1] = (groups[-1][0], groups[-1][1], bbox)
            else:
                groups.append((line_no, [txt], bbox))

        for start_line, line_texts, last_bbox in groups:
            merged = _join_cjk_lines(line_texts)
            if not merged:
                continue
            rev, label = format_line_label(start_line, total_lines)
            paragraphs.append(
                Paragraph(
                    idx=idx,
                    page=page_idx,
                    line_no=start_line,
                    rev_line_no=rev,
                    line_label=label,
                    text=merged,
                    para_hash=hash_text(merged),
                    bbox=last_bbox,
                )
            )
            total_chars += len(merged)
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
