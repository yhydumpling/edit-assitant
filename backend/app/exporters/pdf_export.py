from __future__ import annotations

from pathlib import Path


def export_pdf_revised(
    source_path: str | Path,
    issues: list[dict],
    output_path: str | Path,
    *,
    direct_edit: bool = True,
) -> Path:
    """
    导出改后并保留审核痕迹的 PDF：
    - direct_edit=True：对长度接近的修改直接在原位覆盖写入新文字并加绿底高亮+弹框批注（保留完整修改前后痕迹与出处）；
      遇到增删字较多的溢出情况，自动在原位标红删改高亮+清晰批注（避免跨页串版），后续如安装 BabelDOC 可直接切换 IR 盒内重排。
    - 始终写入标准 PDF 批注（记录：原为 XX → 改为 YY、修改理由、官方核验链接），方便二审/三审人工复核。
    """
    import fitz  # PyMuPDF

    doc = fitz.open(source_path)
    accepted = [i for i in issues if i["status"] in ("accepted", "manual")]

    for item in accepted:
        page_num = item["page"] - 1
        if page_num < 0 or page_num >= len(doc):
            continue
        page = doc[page_num]
        wrong = item["wrong_text"]
        right = item["manual_text"] if item["status"] == "manual" else item["suggest_text"]
        if not wrong:
            continue

        rects = page.search_for(wrong)
        if not rects:
            continue
        rect = rects[0]

        note = f"【{item['category']}】\n原：{wrong}\n改：{right}\n依据：{item['reason']}"
        if item.get("source_url"):
            note += f"\n权威出处：{item['source_url']}"

        # 等长或极短差值（<=1字）支持安全原位覆盖直改 + 留痕高亮；长增删走高亮批注防串版
        if direct_edit and wrong != right and abs(len(right) - len(wrong)) <= 1:
            page.add_redact_annot(
                rect,
                text=right,
                fontname="china-s",
                fontsize=max(7, min(11, rect.height * 0.78)),
                fill=(0.91, 0.99, 0.93),  # 淡绿底色直观保留已改痕迹
                text_color=(0.06, 0.42, 0.18),
            )
            page.apply_redactions()
            annot = page.add_text_annot((rect.x1 + 2, rect.y0), note, icon="Note")
            annot.set_info(title="Editorial-AI 已直改留痕")
            annot.update()
        else:
            hl = page.add_highlight_annot(rect)
            hl.set_colors(stroke=(1.0, 0.85, 0.25))
            hl.set_info(title="Editorial-AI 修改建议", content=note)
            hl.update()

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out
