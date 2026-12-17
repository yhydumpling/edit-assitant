from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


def export_proofread_log_docx(book: dict, issues: list[dict], output_path: str | Path) -> Path:
    """按出版社《校对工作记录表》规范导出（核心列：页 | 行(正/倒数) | 误 | 正 | 责编确认）。"""
    profile = book.get("profile", {})
    doc = Document()
    title = doc.add_heading("校对工作记录表", level=1)
    title.alignment = 1

    meta_table = doc.add_table(rows=3, cols=6)
    meta_table.style = "Table Grid"
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_rows = [
        ("书名", book["title"], "选题号", profile.get("topic_no", ""), "部门", profile.get("department", "")),
        ("责任编辑", profile.get("editor", ""), "校次", str(profile.get("proof_round", 1)), "校对页码", f"1-{book['page_count']}"),
        ("单位", profile.get("publisher", "出版社"), "校对人员", profile.get("proofreader", "Editorial-AI 辅助"), "字数", f"{round(book['char_count']/1000, 1)}千字"),
    ]
    for r_idx, row_vals in enumerate(meta_rows):
        for c_idx, val in enumerate(row_vals):
            meta_table.cell(r_idx, c_idx).text = str(val)

    doc.add_paragraph("")

    accepted = [i for i in issues if i["status"] in ("accepted", "manual")]
    tbl = doc.add_table(rows=1, cols=5)
    tbl.style = "Table Grid"
    headers = ["页", "（行）", "误", "正", "责编确认"]
    for idx, h in enumerate(headers):
        tbl.rows[0].cells[idx].text = h

    for item in accepted:
        row = tbl.add_row().cells
        row[0].text = str(item["page"])
        row[1].text = str(item["line_label"])
        row[2].text = item["wrong_text"]
        row[3].text = item["manual_text"] if item["status"] == "manual" else item["suggest_text"]
        row[4].text = "已确认"

    # 底部校对质疑与校对意见（自动汇总未确认的高风险复核项）
    pending_review = [i for i in issues if i["status"] == "pending" and i["severity"] == "review"]
    doc.add_paragraph("")
    p_doubt = doc.add_paragraph()
    r1 = p_doubt.add_run("校对质疑：\n")
    r1.bold = True
    r1.font.size = Pt(10.5)
    if pending_review:
        sample = "；".join(f"P{x['page']}“{x['wrong_text']}”（{x['category']}）" for x in pending_review[:8])
        p_doubt.add_run(f"以下处存疑提请责编/作者复核：{sample}。")
    else:
        p_doubt.add_run("所有重点存疑处已在书稿中标注确认。")

    p_op = doc.add_paragraph()
    r2 = p_op.add_run("校对意见：\n")
    r2.bold = True
    p_op.add_run(f"本次共确认修改 {len(accepted)} 处，涵盖错别字、数字与标点规范及权威表述核查。")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out


def export_provenance_xlsx(book: dict, logs: list[dict], output_path: str | Path) -> Path:
    """导出《涉政与权威表述核查溯源清单》（三审归档留底）。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "权威核查溯源清单"

    headers = [
        "序号", "声明类型", "稿件原文片段", "去语境化完整声明",
        "路由官方权威库", "核验结论", "官方出处标题", "官方原文摘录", "官方验证链接", "核验时间",
    ]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="1F2937")
    header_font = Font(color="FFFFFF", bold=True)
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    verdict_map = {
        "consistent": "与官方一致",
        "mismatch": "存在出入（已提示纠错）",
        "unverified_manual_check": "待人工点击官方库复核",
    }
    for idx, log in enumerate(logs, start=1):
        ws.append([
            idx,
            log["claim_type"],
            log["claim_text"],
            log["decontextualized"],
            log["route_source"],
            verdict_map.get(log["verdict"], log["verdict"]),
            log["source_title"],
            log["official_excerpt"],
            log["source_url"],
            log["verified_at"],
        ])

    widths = [6, 15, 32, 36, 26, 20, 28, 40, 38, 19]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
