from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.exporters.pdf_export import _find_highlight_rects
from app.parsers.document import format_line_label


def render_pdf_page_png(pdf_path: str | Path, page_num: int, scale: float = 1.6) -> bytes:
    """将原 PDF 指定页按给定倍率渲染为高清 PNG（完全还原中文字体、竖排标题、公式与插图）。"""
    import fitz

    doc = fitz.open(pdf_path)
    try:
        idx = max(0, min(len(doc) - 1, page_num - 1))
        page = doc[idx]
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


def get_pdf_page_overlay(pdf_path: str | Path, page_num: int, page_issues: list[dict]) -> dict[str, Any]:
    """返回指定 PDF 页的逻辑尺寸与该页所有问题的高亮坐标框（PDF point 坐标系）。"""
    import fitz

    doc = fitz.open(pdf_path)
    try:
        idx = max(0, min(len(doc) - 1, page_num - 1))
        page = doc[idx]
        width, height = float(page.rect.width), float(page.rect.height)
        highlights: list[dict[str, Any]] = []

        for iss in page_issues:
            rects_out: list[list[float]] = []
            # 1) 优先使用人工框选保存的精确坐标（甚至支持图片内错字！）
            saved_bbox = json.loads(iss.get("bbox_json") or "null")
            if isinstance(saved_bbox, list) and len(saved_bbox) == 4:
                rects_out = [[float(x) for x in saved_bbox]]
            elif iss.get("wrong_text"):
                found = _find_highlight_rects(page, iss["wrong_text"])
                rects_out = [[round(r.x0, 2), round(r.y0, 2), round(r.x1, 2), round(r.y1, 2)] for r in found]

            if rects_out:
                highlights.append({
                    "issue_id": iss["id"],
                    "status": iss["status"],
                    "severity": iss["severity"],
                    "category": iss["category"],
                    "stage": iss.get("stage", "AI"),
                    "rects": rects_out,
                })

        return {"page": page_num, "width": width, "height": height, "highlights": highlights}
    finally:
        doc.close()


def extract_text_in_rect(pdf_path: str | Path, page_num: int, rect: list[float]) -> dict[str, Any]:
    """根据用户在原版 PDF 上框选的矩形坐标，自动抓取框内原稿文字并计算所在行号。"""
    import fitz

    doc = fitz.open(pdf_path)
    try:
        idx = max(0, min(len(doc) - 1, page_num - 1))
        page = doc[idx]
        clip = fitz.Rect(*rect)
        raw = page.get_text("text", clip=clip) or ""
        # 清理 PDF 框选中的多余换行
        text = "".join(ln.strip() for ln in raw.splitlines() if ln.strip())

        # 估算该框对应的当页正/倒数行号
        blocks = page.get_text("dict").get("blocks", [])
        ys: list[float] = []
        for b in blocks:
            if b.get("type") != 0:
                continue
            for ln in b.get("lines", []):
                ys.append((ln["bbox"][1] + ln["bbox"][3]) / 2.0)
        ys.sort()
        mid_y = (clip.y0 + clip.y1) / 2.0
        total_lines = max(1, len(ys))
        line_no = 1
        if ys:
            line_no = min(range(len(ys)), key=lambda i: abs(ys[i] - mid_y)) + 1
        _, line_label = format_line_label(line_no, total_lines)

        return {
            "text": text,
            "page": page_num,
            "line_label": line_label,
            "bbox": [round(float(x), 2) for x in rect],
        }
    finally:
        doc.close()
