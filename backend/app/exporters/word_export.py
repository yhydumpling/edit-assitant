from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_COLOR_INDEX


def _highlight_and_comment(doc: Document, paragraph, wrong: str, comment_text: str, author: str) -> bool:
    """在原 Word 段落中对目标词加黄色高亮并挂原生 Word 侧边批注（保留原稿正文与样式）。"""
    full = paragraph.text
    pos = full.find(wrong)
    if pos == -1:
        return False

    before = full[:pos]
    after = full[pos + len(wrong):]

    # 保留首 run 的基础字体属性（如有）
    base_font_name = paragraph.runs[0].font.name if paragraph.runs else None
    base_font_size = paragraph.runs[0].font.size if paragraph.runs else None

    paragraph.clear()
    if before:
        r0 = paragraph.add_run(before)
        if base_font_name:
            r0.font.name = base_font_name
        if base_font_size:
            r0.font.size = base_font_size

    target_run = paragraph.add_run(wrong)
    target_run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    if base_font_name:
        target_run.font.name = base_font_name
    if base_font_size:
        target_run.font.size = base_font_size

    if after:
        r2 = paragraph.add_run(after)
        if base_font_name:
            r2.font.name = base_font_name
        if base_font_size:
            r2.font.size = base_font_size

    if hasattr(doc, "add_comment"):
        doc.add_comment(runs=[target_run], text=comment_text, author=author, initials="AI")
    return True


def export_word_revised(
    source_path: str | Path,
    issues: list[dict],
    output_path: str | Path,
    *,
    track_changes: bool = True,
    author: str = "Editorial-AI",
) -> Path:
    """
    导出 Word：
    - track_changes=True（留痕稿）：在原稿基础上高亮标注 + 挂载 Word 原生侧边批注注释（写明建议改为、依据与官方出处）。
    - track_changes=False（改后净稿）：直接应用全部已确认修改，输出干净定稿。
    """
    doc = Document(source_path)
    non_empty_paras = [p for p in doc.paragraphs if p.text.strip()]

    for idx, item in enumerate(issues, start=1):
        if item["status"] not in ("accepted", "manual"):
            continue
        p_idx = item["para_idx"]
        if p_idx >= len(non_empty_paras):
            continue
        para = non_empty_paras[p_idx]
        wrong = item["wrong_text"]
        right = item["manual_text"] if item["status"] == "manual" else item["suggest_text"]
        if not wrong:
            continue

        if track_changes:
            note = f"【{item['category']}】建议改为：{right or '（建议删除）'}\n依据：{item['reason']}"
            if item.get("source_url"):
                note += f"\n权威出处：{item['source_url']}"
            _highlight_and_comment(doc, para, wrong, note, author)
        else:
            if wrong in para.text:
                para.text = para.text.replace(wrong, right, 1)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out


def export_paragraphs_to_word(
    paragraphs: list[dict],
    issues: list[dict],
    output_path: str | Path,
    *,
    track_changes: bool = True,
    author: str = "Editorial-AI",
) -> Path:
    """将纯文本/结构化段落导出为带高亮批注留痕或改后净稿的 Word 文件。"""
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p["text"])
    tmp_path = Path(output_path)
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(tmp_path)
    return export_word_revised(tmp_path, issues, tmp_path, track_changes=track_changes, author=author)
