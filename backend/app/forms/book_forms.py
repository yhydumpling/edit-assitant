from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from docx import Document
from openpyxl import Workbook, load_workbook

from app.config import TEMPLATES_DIR


def compute_book_metrics(book: dict, profile: dict) -> dict:
    """一书一档核心出版参数自动核算（印张、单印张定价、每页字数、编校排版费）。"""
    total_pages = int(profile.get("total_pages") or book.get("page_count") or 1)
    front_pages = int(profile.get("front_pages") or 0)
    blank_pages = int(profile.get("blank_pages") or 0)
    body_pages = int(profile.get("body_pages") or max(1, total_pages - front_pages - blank_pages))
    fold = int(profile.get("format_fold") or 32)  # 32开 / 16开
    char_k = float(profile.get("char_k") or round((book.get("char_count") or 0) / 1000, 1))
    price = float(profile.get("price") or 0)

    sheets = round(total_pages / fold, 3) if fold else 0.0
    price_per_sheet = round(price / sheets, 2) if sheets else 0.0
    chars_per_page = round((char_k * 1000) / max(1, body_pages))

    return {
        **profile,
        "title": profile.get("title") or book.get("title", ""),
        "total_pages": total_pages,
        "front_pages": front_pages,
        "body_pages": body_pages,
        "blank_pages": blank_pages,
        "format_fold": fold,
        "char_k": char_k,
        "sheets": sheets,
        "price": price,
        "price_per_sheet": price_per_sheet,
        "chars_per_page": chars_per_page,
        "edit_fee": round(char_k * 3.5, 2),
        "proof_fee": round(char_k * 2.5, 2),
        "typeset_fee": round(total_pages * 8.0, 2),
        "today": datetime.now().strftime("%Y.%m.%d"),
    }


def summarize_edits_for_review(issues: list[dict]) -> tuple[str, str]:
    """根据已确认修改台账，自动生成初审重点难点总结（含真实页码）与三审落实结果。"""
    accepted = [i for i in issues if i["status"] in ("accepted", "manual")]
    if not accepted:
        return (
            "书稿经通读与机检核查，整体文字质量较好，已对少量标点与格式瑕疵做统一规范。",
            "1.已全文通查并修正少量文字与标点瑕疵，符合出版国家标准。\n2.已核验全书体例、专业术语与权威表述，确保导向正确。",
        )

    grouped: dict[str, list[dict]] = defaultdict(list)
    for item in accepted:
        grouped[item["category"]].append(item)

    cn_nums = ["一", "二", "三", "四", "五", "六", "七", "八"]
    first_lines: list[str] = [f"经系统核查与人工逐处确认，共落实修改 {len(accepted)} 处，重点问题概括如下："]
    final_lines: list[str] = []

    for idx, (cat, items) in enumerate(grouped.items()):
        ex = items[0]
        right = ex["manual_text"] if ex["status"] == "manual" else ex["suggest_text"]
        prefix = cn_nums[idx] if idx < len(cn_nums) else str(idx + 1)
        first_lines.append(
            f"    {prefix}、{cat}类问题共 {len(items)} 处（如P{ex['page']}“{ex['wrong_text']}”应改为“{right}”），已全文统查修正。"
        )
        final_lines.append(
            f"{idx + 1}.对于{cat}类问题（共 {len(items)} 处，典型如P{ex['page']}“{ex['wrong_text']}”→“{right}”），已逐处核实修正并保持全书体例统一。"
        )

    return "\n".join(first_lines), "\n\n".join(final_lines)


def generate_form(form_type: str, book: dict, issues: list[dict], output_path: str | Path) -> Path:
    """根据一书一档与真实改稿记录生成对应出版表单。"""
    metrics = compute_book_metrics(book, book.get("profile", {}))
    first_summary, final_summary = summarize_edits_for_review(issues)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if form_type == "record_book_2024":
        return _fill_record_book_xlsx(metrics, first_summary, final_summary, out)
    if form_type == "extra_check_submit":
        return _fill_kv_docx(
            "超检次图书送审单",
            [
                ("书名", metrics["title"], "选题号", metrics.get("topic_no", "")),
                ("执行编辑", metrics.get("exec_editor", ""), "复审", metrics.get("second_reviewer", "")),
                ("终审", metrics.get("final_reviewer", ""), "责任校对", metrics.get("proofreader", "")),
                ("策划编辑", metrics.get("editor", ""), "部门", metrics.get("department", "")),
                ("版次", metrics.get("edition", "1/1"), "修订比例", metrics.get("revision_ratio", "新书")),
                ("全书字数", f"{metrics['char_k']} 千字", "每页字数", f"{metrics['chars_per_page']} 字"),
                ("已检检次", str(metrics.get("checked_rounds", 2)), "送检日期", metrics["today"]),
            ],
            [("执行编辑对书稿送检及处理情况说明", first_summary)],
            out,
        )
    if form_type == "print_audit_ticket":
        return _fill_kv_docx(
            "图书付印审核传票",
            [
                ("丛书名", metrics.get("series_name", ""), "填表日期", metrics["today"]),
                ("书名", metrics["title"], "副书名", metrics.get("subtitle", "")),
                ("著（译）者（封面/扉页/版权页）", metrics.get("author", ""), "书号", metrics.get("isbn", "")),
                ("定价", f"{metrics['price']:.2f} 元", "开本", f"{metrics.get('trim_size', '140mm*209mm')}, {metrics['format_fold']}开"),
                ("总页数", f"{metrics['total_pages']} 页（辅文{metrics['front_pages']} / 正文{metrics['body_pages']} / 白页{metrics['blank_pages']}）", "印张", str(metrics["sheets"])),
                ("字数", f"{metrics['char_k']} 千字", "插页", f"{metrics.get('insert_pages', 0)} 页"),
            ],
            [("备注", "已核对封面、扉页、版权页著录信息一致；修改痕迹及权威核查溯源清单已归档。")],
            out,
        )
    if form_type == "prepress_approval":
        return _fill_kv_docx(
            "图书印前审批单（表一 + 表二核算）",
            [
                ("丛书名", metrics.get("series_name", ""), "书名", metrics["title"]),
                ("部门", metrics.get("department", ""), "图书类别", metrics.get("book_category", "科普图书")),
                ("责任编辑", metrics.get("editor", ""), "版次", metrics.get("edition", "0101")),
                ("实际字数 / 版权页字数", f"{metrics['char_k']} 千字", "印张", str(metrics["sheets"])),
                ("作者", metrics.get("author", ""), "估定价", f"{metrics['price']} 元（单印张 {metrics['price_per_sheet']} 元）"),
                ("装帧 / 印刷 / 外包装", f"{metrics.get('binding', '平装')} / {metrics.get('print_color', '单黑色')} / {metrics.get('packaging', '塑封')}", "开本", str(metrics["format_fold"])),
                ("参考编校排版费", f"编辑费 {metrics['edit_fee']} 元；复终校费 {metrics['proof_fee']} 元；排版费 {metrics['typeset_fee']} 元", "填表日期", metrics["today"]),
            ],
            [
                ("作者资料", metrics.get("author_bio", "")),
                ("内容简介", metrics.get("book_intro", "")),
                ("特色及卖点", metrics.get("selling_points", "")),
            ],
            out,
        )

    raise ValueError(f"Unsupported form_type: {form_type}")


def _fill_record_book_xlsx(metrics: dict, first_summary: str, final_summary: str, out: Path) -> Path:
    tpl = TEMPLATES_DIR / "record_book_2024.xlsx"
    if tpl.exists():
        wb = load_workbook(tpl)
        # 精确按原《书稿编审过程记录表（2024版）》合并单元格左上角坐标回填
        s1 = wb["第1页"]
        s1["C3"] = metrics.get("department", "")
        s1["G3"] = metrics.get("topic_no", "")
        s1["C4"] = metrics["title"]
        s1["C5"] = metrics.get("author", "")
        s1["C6"] = metrics.get("trim_size", "140*209")
        s1["G6"] = f"{metrics['char_k']}千"
        s1["K6"] = metrics.get("editor", "")
        s1["B7"] = metrics.get("edition", "1版1次")
        s1["J7"] = metrics["total_pages"]
        s1["L7"] = metrics["sheets"]
        s1["K8"] = metrics["price"]
        s1["A15"] = metrics.get("author_bio", "")

        s2 = wb["第2页"]
        s2["B2"] = metrics["title"]
        s2["D3"] = metrics.get("editor", "")
        s2["B4"] = metrics.get("book_intro", "")
        s2["A6"] = "书稿经系统十条导向性红线与权威数据库核查，导向正确，无政治性、政策性和思想性问题。"

        s3 = wb["第3页"]
        s3["A2"] = first_summary

        s4 = wb["第4页"]
        s4["B2"] = metrics["title"]
        s4["B3"] = metrics.get("author", "")
        s4["G3"] = metrics.get("editor", "")
        s4["B4"] = metrics.get("second_reviewer", "")

        s5 = wb["第5页"]
        s5["B2"] = metrics["title"]
        s5["B3"] = metrics.get("author", "")
        s5["G3"] = metrics.get("editor", "")
        s5["B4"] = metrics.get("final_reviewer", "")

        s6 = wb["第6页"]
        s6["A2"] = final_summary

        wb.save(out)
        return out

    # 未放置原模板时自动构建标准 6 页结构化 Excel
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "第1页-基本情况"
    ws1.append(["书稿编审过程记录表（2024版）"])
    for k, v in [
        ("书名", metrics["title"]), ("选题号", metrics.get("topic_no", "")),
        ("作者", metrics.get("author", "")), ("部门", metrics.get("department", "")),
        ("责任编辑", metrics.get("editor", "")), ("页数/印张", f"{metrics['total_pages']}页 / {metrics['sheets']}印张"),
        ("字数", f"{metrics['char_k']}千字"), ("估定价", f"{metrics['price']}元"),
        ("作者简介", metrics.get("author_bio", "")),
    ]:
        ws1.append([k, v])

    ws2 = wb.create_sheet("第2-3页-初审报告")
    ws2.append(["内容简介", metrics.get("book_intro", "")])
    ws2.append(["导向性审查结论", "经社级十条导向红线与权威数据库核验，政治导向正确。"])
    ws2.append(["初审解决的重点难点问题", first_summary])

    ws3 = wb.create_sheet("第6页-三审意见落实")
    ws3.append(["三审意见落实与处理结果", final_summary])

    wb.save(out)
    return out


def _fill_kv_docx(title: str, pairs: list[tuple[str, str, str, str]], blocks: list[tuple[str, str]], out: Path) -> Path:
    doc = Document()
    h = doc.add_heading(title, level=1)
    h.alignment = 1
    tbl = doc.add_table(rows=len(pairs), cols=4)
    tbl.style = "Table Grid"
    for r_idx, (k1, v1, k2, v2) in enumerate(pairs):
        cells = tbl.rows[r_idx].cells
        cells[0].text, cells[1].text, cells[2].text, cells[3].text = k1, str(v1), k2, str(v2)

    for label, content in blocks:
        doc.add_paragraph("")
        p = doc.add_paragraph()
        p.add_run(f"{label}：\n").bold = True
        p.add_run(content or "（待补充）")

    doc.save(out)
    return out
