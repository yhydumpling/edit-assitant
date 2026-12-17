from __future__ import annotations

import json
from pathlib import Path


def _find_highlight_rects(page, text: str) -> list:
    """在 PDF 原页定位目标文本；若跨行或太长搜不到，自动按短片段分段定位确保高亮命中。"""
    rects = page.search_for(text)
    if rects:
        return rects
    # 尝试去掉空格再搜，或取前/后短锚点（应对跨行断词）
    compact = text.replace(" ", "")
    if len(compact) > 12:
        for chunk in (compact[:12], compact[12:24], compact[-12:]):
            if len(chunk) >= 4:
                hits = page.search_for(chunk)
                if hits:
                    rects.extend(hits[:2])
    return rects


def export_pdf_revised(
    source_path: str | Path,
    issues: list[dict],
    output_path: str | Path,
) -> Path:
    """
    PDF 留痕稿导出（100% 保留原版面，绝不破坏正文排版）：
    - 在原 PDF 对应位置添加醒目高亮标注（支持跨行高亮）
    - 在高亮与侧边写入完整修改注释（原词、建议改为、理由、官方核验链接），WPS / Adobe / 浏览器打开直接可见
    """
    import fitz  # PyMuPDF

    doc = fitz.open(source_path)
    accepted = [i for i in issues if i["status"] in ("accepted", "manual")]

    for idx, item in enumerate(accepted, start=1):
        page_num = item["page"] - 1
        if page_num < 0 or page_num >= len(doc):
            continue
        page = doc[page_num]
        wrong = item["wrong_text"]
        right = item["manual_text"] if item["status"] == "manual" else item["suggest_text"]
        if not wrong:
            continue

        saved_bbox = json.loads(item.get("bbox_json") or "null") if isinstance(item.get("bbox_json"), str) else item.get("bbox")
        if isinstance(saved_bbox, list) and len(saved_bbox) == 4:
            rects = [fitz.Rect(*saved_bbox)]
        else:
            rects = _find_highlight_rects(page, wrong)
        note_lines = [
            f"#{idx}【{item['category']}】",
            f"原文：{wrong}",
            f"改为：{right or '（建议删除）'}",
            f"依据：{item['reason']}",
        ]
        if item.get("source_url"):
            note_lines.append(f"权威出处：{item['source_url']}")
        note = "\n".join(note_lines)

        if rects:
            hl = page.add_highlight_annot(rects)
            # 人工修改用柔绿、权威核验用柔橙、普通 AI 编校用醒目柔黄
            if item.get("stage") == "人工":
                color = (0.62, 0.94, 0.72)
            elif item["category"] == "权威在线核验":
                color = (1.0, 0.78, 0.35)
            else:
                color = (1.0, 0.94, 0.38)
            hl.set_colors(stroke=color)
            hl.set_info(title=f"Editorial-AI #{idx}", content=note)
            hl.update()
        else:
            # 若原页图片化导致无文字坐标，在页右上角按序挂便签注释避免漏掉修改记录
            annot = page.add_text_annot((page.rect.width - 36, 40 + (idx % 20) * 22), note, icon="Comment")
            annot.set_info(title=f"Editorial-AI #{idx}")
            annot.update()

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out
