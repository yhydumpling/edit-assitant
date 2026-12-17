from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


def _make_run(text: str, is_del: bool = False) -> OxmlElement:
    r = OxmlElement("w:r")
    t = OxmlElement("w:delText" if is_del else "w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    return r


def _apply_tracked_replace(paragraph, wrong: str, right: str, rev_id: int, author: str, date_iso: str) -> bool:
    """在 Word 段落中写入原生 Track Changes（<w:del> + <w:ins>），保持其余文本原样。"""
    full = paragraph.text
    pos = full.find(wrong)
    if pos == -1:
        return False

    before = full[:pos]
    after = full[pos + len(wrong):]

    # 清除旧文本节点（保留 pPr 段落样式）
    p_el = paragraph._p
    for child in list(p_el):
        if child.tag != qn("w:pPr"):
            p_el.remove(child)

    if before:
        p_el.append(_make_run(before))

    del_el = OxmlElement("w:del")
    del_el.set(qn("w:id"), str(rev_id))
    del_el.set(qn("w:author"), author)
    del_el.set(qn("w:date"), date_iso)
    del_el.append(_make_run(wrong, is_del=True))
    p_el.append(del_el)

    ins_el = OxmlElement("w:ins")
    ins_el.set(qn("w:id"), str(rev_id + 1))
    ins_el.set(qn("w:author"), author)
    ins_el.set(qn("w:date"), date_iso)
    ins_el.append(_make_run(right, is_del=False))
    p_el.append(ins_el)

    if after:
        p_el.append(_make_run(after))
    return True


def export_word_revised(
    source_path: str | Path,
    issues: list[dict],
    output_path: str | Path,
    *,
    track_changes: bool = True,
    author: str = "Editorial-AI",
) -> Path:
    """导出改后 Word：默认启用原生红线修订模式，也可一键导出干净定稿。"""
    doc = Document(source_path)
    non_empty_paras = [p for p in doc.paragraphs if p.text.strip()]
    date_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
    rev_id = 1

    # 按 para_idx 映射应用全部已采纳 / 手动修改项
    for item in issues:
        if item["status"] not in ("accepted", "manual"):
            continue
        p_idx = item["para_idx"]
        if p_idx >= len(non_empty_paras):
            continue
        para = non_empty_paras[p_idx]
        wrong = item["wrong_text"]
        right = item["manual_text"] if item["status"] == "manual" else item["suggest_text"]
        if not wrong or wrong == right:
            continue

        if track_changes:
            if _apply_tracked_replace(para, wrong, right, rev_id, author, date_iso):
                rev_id += 2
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
    """将纯文本/结构化段落导出为带原生红线修订或净稿的 Word 文件。"""
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p["text"])
    tmp_path = Path(output_path)
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(tmp_path)
    return export_word_revised(tmp_path, issues, tmp_path, track_changes=track_changes, author=author)
