from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.forms.book_forms import compute_book_metrics, generate_form
from app.models import Paragraph
from app.parsers.document import format_line_label, hash_text
from app.rules.l1_engine import run_l1_rules
from app.verify.authority import build_char_diff_html


class TestEditorialCore(unittest.TestCase):
    def _para(self, idx: int, text: str, page: int = 1) -> Paragraph:
        return Paragraph(
            idx=idx, page=page, line_no=idx + 1, rev_line_no=-(idx + 1),
            line_label=str(idx + 1), text=text, para_hash=hash_text(text),
        )

    def test_reverse_line_numbers(self) -> None:
        # 20行一页：第3行顺数 "3"，第17行倒数 "-4"，最后一行 "-1"
        self.assertEqual(format_line_label(3, 20), (-18, "3"))
        self.assertEqual(format_line_label(17, 20), (-4, "-4"))
        self.assertEqual(format_line_label(20, 20), (-1, "-1"))

    def test_l1_rules_from_real_press_reviews(self) -> None:
        paras = [
            self._para(0, "我国《刑事诉讼法》规定，约4千万人参与，比例达20-30%，本科一般学制5年。"),
            self._para(1, "1983年10月26日，原卫生部和最高人民法医召开会议，2021年730政治局会议强调。"),
            self._para(2, "这叫做杀手锏，不要用噪音、几率、新冠肺炎、1.26兆韩元，约翰霍普金斯大学和南加州大学。"),
            self._para(3, "辽宁省政府制定了一系列政策，世界500强企业包括第118届国会案例。"),
            self._para(4, "第一段提到量子塌缩，第二段又写量子坍缩，第三段也写量子坍缩。"),
        ]
        issues = run_l1_rules(paras)
        found = {(i.wrong_text, i.suggest_text) for i in issues}

        self.assertIn(("《刑事诉讼法》", "《中华人民共和国刑事诉讼法》"), found)
        self.assertIn(("4千万", "4000万"), found)
        self.assertIn(("20-30%", "20%—30%"), found)
        self.assertIn(("学制5年", "学制五年"), found)
        self.assertIn(("原卫生部", "卫生部"), found)
        self.assertIn(("最高人民法医", "最高人民法院"), found)
        self.assertIn(("2021年730政治局会议", "2021年7月30日政治局会议"), found)
        self.assertIn(("叫做", "叫作"), found)
        self.assertIn(("杀手锏", "撒手锏"), found)
        self.assertIn(("噪音", "噪声"), found)
        self.assertIn(("几率", "概率"), found)
        self.assertIn(("新冠肺炎", "新冠病毒感染"), found)
        self.assertIn(("1.26兆韩元", "1.26万亿韩元"), found)
        self.assertIn(("约翰霍普金斯大学", "约翰·霍普金斯大学"), found)
        self.assertIn(("南加州大学", "南加利福尼亚大学"), found)
        self.assertIn(("政策", "政策措施"), found)
        self.assertIn(("世界500强", "世界五百强"), found)
        self.assertIn(("第118届", "第一百一十八届"), found)
        self.assertIn(("塌缩", "坍缩"), found)

    def test_consistency_and_duplicates(self) -> None:
        dup_sent = "加快建设以实体经济为支撑的现代化产业体系是高质量发展的关键路径。"
        long_p1 = "现代宏观经济学研究经济增长、通货膨胀、失业率与货币政策之间的内在传导机制，为国家宏观调控提供理论支撑与实证框架。"
        long_p2 = "现代宏观经济学研究经济增长、通货膨胀、失业率与货币政策之间的内在传导机制，为国家宏观调控提供理论支撑与实证分析框架。"
        paras = [
            self._para(0, "我们在第一章做出努力，并在第二章做出总结，但第三章写了作出调整。", page=1),
            self._para(1, dup_sent + "另外参考蒙特卡罗法和藉此说明。", page=2),
            self._para(2, dup_sent, page=18),
            self._para(3, long_p1, page=5),
            self._para(4, long_p2, page=42),
        ]
        issues = run_l1_rules(paras)
        cats = {i.category for i in issues}
        found = {(i.wrong_text, i.suggest_text) for i in issues}

        self.assertIn("全书用词统一", cats)
        self.assertIn("整句重复", cats)
        self.assertIn("大段重复", cats)
        self.assertIn(("作出", "做出"), found)
        self.assertIn(("蒙特卡罗", "蒙特卡洛"), found)
        self.assertIn(("藉此", "借此"), found)

    def test_double_level_ignore_memory(self) -> None:
        p = self._para(0, "林几是现代法医学先驱，这项技术叫做光量子。")
        first_run = run_l1_rules([p])
        lin_issue = next(i for i in first_run if i.wrong_text == "林几")

        # 级1：通过上下文指纹忽略（哪怕重传后页码从1变为5）
        p_shifted = self._para(0, "林几是现代法医学先驱，这项技术叫做光量子。", page=5)
        second_run = run_l1_rules([p_shifted], ignored_fps={lin_issue.context_fp})
        self.assertFalse(any(i.wrong_text == "林几" for i in second_run))
        self.assertTrue(any(i.wrong_text == "叫做" for i in second_run))

        # 级2：通过词条白名单忽略
        third_run = run_l1_rules([p_shifted], whitelist_terms={"叫做"})
        self.assertFalse(any(i.wrong_text == "叫做" for i in third_run))

    def test_char_diff_and_book_metrics(self) -> None:
        diff = build_char_diff_html("以经济为支撑", "以实体经济为支撑")
        self.assertIn('<ins class="diff-ins">实体</ins>', diff)

        metrics = compute_book_metrics(
            {"title": "量子光学", "page_count": 188, "char_count": 152000},
            {"total_pages": 188, "format_fold": 32, "price": 59.0, "char_k": 152},
        )
        self.assertEqual(metrics["sheets"], 5.875)
        self.assertEqual(metrics["price_per_sheet"], 10.04)

    def test_form_generation(self) -> None:
        book = {"title": "测试专著", "page_count": 160, "char_count": 100000, "profile": {"price": 50}}
        issues = [{"status": "accepted", "category": "首选词", "page": 9, "wrong_text": "叫做", "suggest_text": "叫作", "manual_text": ""}]
        with tempfile.TemporaryDirectory() as tmp:
            p1 = generate_form("record_book_2024", book, issues, Path(tmp) / "record.xlsx")
            p2 = generate_form("prepress_approval", book, issues, Path(tmp) / "approval.docx")
            self.assertTrue(p1.exists() and p1.stat().st_size > 0)
            self.assertTrue(p2.exists() and p2.stat().st_size > 0)

    def test_word_track_changes_and_ledger_export(self) -> None:
        from docx import Document
        from app.exporters.ledger_export import export_proofread_log_docx, export_provenance_xlsx
        from app.exporters.word_export import export_word_revised

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "sample.docx"
            doc = Document()
            doc.add_paragraph("这叫做杀手锏，约4千万人参与。")
            doc.save(src)

            issues = [
                {"para_idx": 0, "page": 3, "line_label": "-2", "status": "accepted", "category": "首选词",
                 "severity": "high", "wrong_text": "叫做", "suggest_text": "叫作", "manual_text": "", "reason": "现汉首选词"},
            ]
            out_docx = export_word_revised(src, issues, Path(tmp) / "revised.docx", track_changes=True)
            doc_out = Document(out_docx)
            xml = doc_out.paragraphs[0]._p.xml
            self.assertIn("w:highlight", xml)
            self.assertIn("commentRangeStart", xml)

            clean_docx = export_word_revised(src, issues, Path(tmp) / "clean.docx", track_changes=False)
            self.assertIn("这叫作杀手锏", Document(clean_docx).paragraphs[0].text)

            book = {"title": "测试书稿", "page_count": 120, "char_count": 80000, "profile": {"topic_no": "2026Z001"}}
            log_docx = export_proofread_log_docx(book, issues, Path(tmp) / "log.docx")
            prov_xlsx = export_provenance_xlsx(book, [{
                "claim_type": "leader_speech", "claim_text": "加快建设以经济为支撑",
                "decontextualized": "2023年二十届中央财经委会议讲话", "route_source": "人民网讲话库",
                "verdict": "mismatch", "source_title": "官方原话", "official_excerpt": "以实体经济为支撑",
                "source_url": "https://jhsjk.people.cn/", "verified_at": "2026-12-17 10:00:00",
            }], Path(tmp) / "prov.xlsx")
            self.assertTrue(log_docx.exists() and log_docx.stat().st_size > 0)
            self.assertTrue(prov_xlsx.exists() and prov_xlsx.stat().st_size > 0)

    def test_universal_template_scan_and_fill(self) -> None:
        import asyncio
        from docx import Document
        from openpyxl import Workbook, load_workbook
        from app.forms.universal_filler import propose_template_values, render_filled_template, scan_template_slots

        with tempfile.TemporaryDirectory() as tmp:
            # 1) 任意 Word 空白表格
            docx_tpl = Path(tmp) / "custom_form.docx"
            doc = Document()
            tbl = doc.add_table(rows=2, cols=2)
            tbl.cell(0, 0).text = "书名"
            tbl.cell(0, 1).text = ""
            tbl.cell(1, 0).text = "重点难点处理说明："
            tbl.cell(1, 1).text = ""
            doc.save(docx_tpl)

            slots = scan_template_slots(docx_tpl)
            self.assertGreaterEqual(len(slots), 2)
            book = {"title": "量子光学", "page_count": 180, "char_count": 150000, "profile": {"title": "量子光学"}}
            vals = asyncio.run(propose_template_values(slots, book, [], []))
            out_docx = render_filled_template(docx_tpl, slots, vals, Path(tmp) / "filled.docx")
            self.assertEqual(Document(out_docx).tables[0].cell(0, 1).text, "量子光学")

            # 2) 任意 Excel 空白表格
            xlsx_tpl = Path(tmp) / "custom_sheet.xlsx"
            wb = Workbook()
            ws = wb.active
            ws["A1"] = "书名"
            ws["B1"] = None
            ws["A2"] = "印张"
            ws["B2"] = None
            wb.save(xlsx_tpl)

            x_slots = scan_template_slots(xlsx_tpl)
            x_vals = asyncio.run(propose_template_values(x_slots, book, [], []))
            out_xlsx = render_filled_template(xlsx_tpl, x_slots, x_vals, Path(tmp) / "filled.xlsx")
            wb2 = load_workbook(out_xlsx)
            self.assertEqual(wb2.active["B1"].value, "量子光学")

    def test_pdf_line_merge_and_cost_estimate(self) -> None:
        from app.llm.deepseek import estimate_cost_rmb
        from app.parsers.document import _should_merge_lines

        # 同一自然段跨行断句：上一行未到句号且接近右边距 -> 应合并
        self.assertTrue(
            _should_merge_lines(
                "2024年7月，党的二十届三中全会正式通过《中共中央",
                [50, 100, 480, 114],
                "关于进一步全面深化改革、推进中国式现代化的决定》。",
                [50, 120, 410, 134],
                50, 490,
            )
        )
        # 下一行有首行缩进（新自然段）-> 不合并
        self.assertFalse(
            _should_merge_lines(
                "上一段正常结束。",
                [50, 100, 220, 114],
                "新一段开头文字。",
                [78, 120, 480, 134],
                50, 490,
            )
        )
        cost = estimate_cost_rmb(
            "deepseek-flash",
            {"prompt_cache_hit_tokens": 100000, "prompt_cache_miss_tokens": 200000, "completion_tokens": 50000},
        )
        self.assertGreater(cost, 0.0)
        self.assertLess(cost, 2.0)

    def test_pdf_view_extract_rect_and_manual_export(self) -> None:
        import json
        import fitz
        from app.exporters.pdf_export import export_pdf_revised
        from app.parsers.pdf_view import extract_text_in_rect, get_pdf_page_overlay, render_pdf_page_png

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "book.pdf"
            doc = fitz.open()
            page = doc.new_page(width=400, height=600)
            page.insert_text((50, 100), "Hello Editorial AI Manual Check", fontsize=14)
            doc.save(pdf_path)
            doc.close()

            png = render_pdf_page_png(pdf_path, 1, scale=1.2)
            self.assertTrue(png.startswith(b"\x89PNG"))

            ext = extract_text_in_rect(pdf_path, 1, [45, 80, 280, 115])
            self.assertIn("Editorial", ext["text"])

            manual_issue = {
                "id": 99, "page": 1, "line_label": ext["line_label"], "status": "manual",
                "severity": "high", "category": "人工修改", "stage": "人工",
                "wrong_text": "Manual", "suggest_text": "Human", "manual_text": "Human",
                "reason": "编辑手动修改", "bbox_json": json.dumps(ext["bbox"]),
            }
            overlay = get_pdf_page_overlay(pdf_path, 1, [manual_issue])
            self.assertEqual(len(overlay["highlights"]), 1)

            out_pdf = export_pdf_revised(pdf_path, [manual_issue], Path(tmp) / "traced.pdf")
            out_doc = fitz.open(out_pdf)
            annots = list(out_doc[0].annots() or [])
            content = annots[0].info.get("content", "")
            out_doc.close()
            self.assertEqual(len(annots), 1)
            self.assertEqual(content, "原：Manual\n改：Human")

    def test_skills_and_authority_sources(self) -> None:
        from app.skills_manager import list_skills
        from app.verify.authority import load_authority_sources

        skills = list_skills()
        self.assertGreaterEqual(len(skills), 4)
        sources = load_authority_sources()
        self.assertTrue(any("jhsjk.people.cn" in s.get("domain", "") for s in sources))


if __name__ == "__main__":
    unittest.main()
