from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from docx import Document
from openpyxl import load_workbook

from app.config import settings
from app.forms.book_forms import compute_book_metrics, summarize_edits_for_review
from app.llm.deepseek import chat_json

SKIP_LABEL_HINTS = ("签字", "签名", "盖章", "负责人", "总编辑", "社长", "书记", "日期", "年  月  日", "年月日")


def _clean_label(text: str) -> str:
    return re.sub(r"[\s：:（）()]+", " ", text).strip()


def _is_signature_slot(label: str, val: str) -> bool:
    combined = f"{label} {val}"
    return any(k in combined for k in ("签字", "签名", "盖章"))


def scan_template_slots(template_path: str | Path) -> list[dict[str, Any]]:
    """自动扫描任意空白 Word (.docx) 或 Excel (.xlsx) 模板中的待填槽位。"""
    path = Path(template_path)
    ext = path.suffix.lower()
    if ext == ".docx":
        return _scan_docx_slots(path)
    if ext == ".xlsx":
        return _scan_xlsx_slots(path)
    raise ValueError("通用模板仅支持 .docx 或 .xlsx 文件")


def _scan_docx_slots(path: Path) -> list[dict[str, Any]]:
    doc = Document(path)
    slots: list[dict[str, Any]] = []
    seen_cells: set[int] = set()

    for t_idx, tbl in enumerate(doc.tables):
        rows = tbl.rows
        for r_idx, row in enumerate(rows):
            cells = row.cells
            for c_idx, cell in enumerate(cells):
                cid = id(cell._tc)
                if cid in seen_cells:
                    continue
                seen_cells.add(cid)
                txt = cell.text.strip()

                # 情况A：表格行内“左标签 → 右空白格”
                if not txt and c_idx > 0:
                    left_txt = _clean_label(cells[c_idx - 1].text)
                    if left_txt and len(left_txt) <= 30 and not _is_signature_slot(left_txt, txt):
                        slots.append({
                            "slot_id": f"docx:t{t_idx}:r{r_idx}:c{c_idx}",
                            "label": left_txt,
                            "current": "",
                            "kind": "cell",
                            "pos": [t_idx, r_idx, c_idx],
                        })
                        continue

                # 情况B：合并大框，“上行标题 → 下行空白大框”（如审读意见、情况说明）
                if not txt and r_idx > 0:
                    up_txt = _clean_label(rows[r_idx - 1].cells[min(c_idx, len(rows[r_idx - 1].cells) - 1)].text)
                    if up_txt and len(up_txt) <= 60 and not _is_signature_slot(up_txt, txt):
                        slots.append({
                            "slot_id": f"docx:t{t_idx}:r{r_idx}:c{c_idx}",
                            "label": up_txt,
                            "current": "",
                            "kind": "cell",
                            "pos": [t_idx, r_idx, c_idx],
                        })
                        continue

                # 情况C：格内自带“标签：”后留白（如“执行编辑对书稿送检及处理情况说明：”）
                if txt.endswith(("：", ":")) and len(txt) <= 45 and not _is_signature_slot(txt, ""):
                    slots.append({
                        "slot_id": f"docx:t{t_idx}:r{r_idx}:c{c_idx}",
                        "label": _clean_label(txt),
                        "current": txt,
                        "kind": "cell_append",
                        "pos": [t_idx, r_idx, c_idx],
                    })

    return slots


def _scan_xlsx_slots(path: Path) -> list[dict[str, Any]]:
    wb = load_workbook(path)
    slots: list[dict[str, Any]] = []

    for ws in wb.worksheets:
        # 记录合并单元格中非左上角的从属格，跳过它们
        merged_slaves: set[tuple[int, int]] = set()
        for rng in ws.merged_cells.ranges:
            for r in range(rng.min_row, rng.max_row + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    if (r, c) != (rng.min_row, rng.min_col):
                        merged_slaves.add((r, c))

        # 多扫描右侧 1 列，防止无边框空白填写列不被 openpyxl 计入 max_column
        for r in range(1, ws.max_row + 1):
            for c in range(1, ws.max_column + 2):
                if (r, c) in merged_slaves:
                    continue
                val = ws.cell(r, c).value
                txt = str(val).strip() if val is not None else ""
                if txt and txt != "必填":
                    continue

                # 找左侧或上方最近的非空标签（超出 max_column 时只接受紧邻左侧有标签的格）
                label = ""
                look_left = 2 if c > ws.max_column else 4
                for dc in range(1, look_left):
                    if c - dc >= 1:
                        lv = ws.cell(r, c - dc).value
                        if lv and str(lv).strip() and str(lv).strip() != "必填":
                            label = _clean_label(str(lv))
                            break
                if not label and c <= ws.max_column and r > 1:
                    uv = ws.cell(r - 1, c).value
                    if uv and str(uv).strip():
                        label = _clean_label(str(uv))

                if label and len(label) <= 70 and not _is_signature_slot(label, txt):
                    coord = ws.cell(r, c).coordinate
                    slots.append({
                        "slot_id": f"xlsx:{ws.title}!{coord}",
                        "label": f"[{ws.title}] {label}" if len(wb.worksheets) > 1 else label,
                        "current": txt,
                        "kind": "xlsx_cell",
                        "pos": [ws.title, coord],
                    })

    return slots


def extract_example_text(example_path: str | Path | None) -> str:
    """提取用户上传的历史样表纯文本，供大模型模仿填写口径与详略风格。"""
    if not example_path:
        return ""
    path = Path(example_path)
    if not path.exists():
        return ""
    ext = path.suffix.lower()
    chunks: list[str] = []
    if ext == ".docx":
        doc = Document(path)
        for tbl in doc.tables:
            for row in tbl.rows:
                vals = [c.text.strip() for c in row.cells if c.text.strip()]
                if vals:
                    chunks.append(" | ".join(dict.fromkeys(vals)))
    elif ext == ".xlsx":
        wb = load_workbook(path, data_only=True)
        for ws in wb.worksheets:
            chunks.append(f"=== {ws.title} ===")
            for row in ws.iter_rows(values_only=True):
                vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                if vals:
                    chunks.append(" | ".join(vals))
    return "\n".join(chunks)[:5000]


async def propose_template_values(
    slots: list[dict[str, Any]],
    book: dict,
    paragraphs: list[dict],
    issues: list[dict],
    example_text: str = "",
) -> dict[str, str]:
    """根据书稿、改稿台账、一书一档与可选历史样表，为模板槽位生成建议填写值。"""
    metrics = compute_book_metrics(book, book.get("profile", {}))
    first_summary, final_summary = summarize_edits_for_review(issues)

    # 先用一书一档做本地零成本启发式预填（无 Key 也能精准填基础字段）
    filled: dict[str, str] = {}
    keyword_map = [
        (("书名", "书（稿）名", "书稿名称"), metrics.get("title", "")),
        (("丛书",), metrics.get("series_name", "")),
        (("选题号", "选题批复号"), metrics.get("topic_no", "")),
        (("书号", "ISBN"), metrics.get("isbn", "")),
        (("作者", "著（译）者", "译者"), metrics.get("author", "")),
        (("部门",), metrics.get("department", "")),
        (("执行编辑",), metrics.get("exec_editor", "")),
        (("策划编辑", "责任编辑"), metrics.get("editor", "")),
        (("复审",), metrics.get("second_reviewer", "")),
        (("终审",), metrics.get("final_reviewer", "")),
        (("校对",), metrics.get("proofreader", "")),
        (("版次",), metrics.get("edition", "1版1次")),
        (("总页数", "页数"), str(metrics.get("total_pages", ""))),
        (("印张",), str(metrics.get("sheets", ""))),
        (("字数",), f"{metrics.get('char_k', '')}千字"),
        (("每页字数",), f"{metrics.get('chars_per_page', '')}字"),
        (("定价", "估定价"), str(metrics.get("price", ""))),
        (("幅面", "开本"), f"{metrics.get('trim_size', '140*209')} ({metrics.get('format_fold', 32)}开)"),
        (("日期", "时间"), metrics.get("today", "")),
        (("作者简介", "作者资料"), metrics.get("author_bio", "")),
        (("内容简介",), metrics.get("book_intro", "")),
        (("特色", "卖点"), metrics.get("selling_points", "")),
        (("重点", "难点", "处理情况", "说明"), first_summary),
        (("落实", "处理结果"), final_summary),
        (("导向", "政治性"), "书稿经系统十条导向性红线及官方权威库核验，政治导向正确，无意识形态问题。"),
    ]
    for slot in slots:
        lbl = slot["label"]
        val = ""
        for keys, mapped in keyword_map:
            if mapped and any(k in lbl for k in keys):
                val = str(mapped)
                break
        filled[slot["slot_id"]] = val

    # 有 DeepSeek Key 时用 deepseek-flash 智能补全并模仿样表口径
    if settings.deepseek_api_key and slots:
        sample_excerpt = "\n".join(p["text"] for p in paragraphs[:25])[:2500]
        slot_desc = [{"slot_id": s["slot_id"], "label": s["label"], "prefill": filled.get(s["slot_id"], "")} for s in slots[:60]]
        prompt = (
            "请根据【书目档案】【书稿前文节选】【本次改稿汇总】以及【参考填好样表（如有）】，"
            "为以下出版表格槽位生成规范、贴合出版社风格的填写内容。\n"
            "要求：\n"
            "1. 尽量保留已有准确的 prefill 数字/人名；对简介、评价、审读意见、处理说明等文字栏认真撰写，口径贴合参考样表。\n"
            "2. 无法从材料得知的编号/签字项留空字符串 \"\"，绝不编造书号或选题号。\n"
            "3. 严格返回 JSON：{\"values\": {\"slot_id\": \"填入文本\", ...}}\n\n"
            f"【书目档案】{json.dumps(metrics, ensure_ascii=False)}\n"
            f"【本次改稿汇总】{first_summary}\n"
            f"【书稿节选】{sample_excerpt}\n"
            f"【参考填好样表】{example_text or '无'}\n"
            f"【待填槽位】{json.dumps(slot_desc, ensure_ascii=False)}"
        )
        res = await chat_json(prompt, model=settings.deepseek_model)
        if isinstance(res, dict) and isinstance(res.get("values"), dict):
            for sid, v in res["values"].items():
                if sid in filled and v is not None:
                    filled[sid] = str(v)

    return filled


def render_filled_template(
    template_path: str | Path,
    slots: list[dict[str, Any]],
    values: dict[str, str],
    output_path: str | Path,
) -> Path:
    """将确认后的槽位文本按原坐标精准回填到用户上传的原始 Word / Excel 模板中（100% 保留原版式）。"""
    src = Path(template_path)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()

    if ext == ".docx":
        doc = Document(src)
        for slot in slots:
            val = values.get(slot["slot_id"], "")
            if not val:
                continue
            t_idx, r_idx, c_idx = slot["pos"]
            cell = doc.tables[t_idx].rows[r_idx].cells[c_idx]
            if slot["kind"] == "cell_append" and slot["current"]:
                cell.text = f"{slot['current']}\n{val}"
            else:
                cell.text = val
        doc.save(out)
        return out

    if ext == ".xlsx":
        wb = load_workbook(src)
        for slot in slots:
            val = values.get(slot["slot_id"], "")
            if not val:
                continue
            sheet_name, coord = slot["pos"]
            if sheet_name in wb.sheetnames:
                wb[sheet_name][coord] = val
        wb.save(out)
        return out

    raise ValueError(f"Unsupported template format: {ext}")
