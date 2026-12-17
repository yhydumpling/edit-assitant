from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache

from app.config import KNOWLEDGE_DIR
from app.models import IssueDraft, Paragraph

CN_DIGITS = "零一二三四五六七八九"


def int_to_cn(n: int) -> str:
    if n <= 0:
        return "零"
    if n < 10:
        return CN_DIGITS[n]
    if n < 20:
        return "十" + ("" if n == 10 else CN_DIGITS[n % 10])
    if n < 100:
        tens, ones = divmod(n, 10)
        return CN_DIGITS[tens] + "十" + ("" if ones == 0 else CN_DIGITS[ones])
    if n < 1000:
        hundreds, rem = divmod(n, 100)
        if rem == 0:
            return CN_DIGITS[hundreds] + "百"
        if rem < 10:
            return CN_DIGITS[hundreds] + "百零" + CN_DIGITS[rem]
        if rem < 20:
            return CN_DIGITS[hundreds] + "百一十" + ("" if rem == 10 else CN_DIGITS[rem % 10])
        return CN_DIGITS[hundreds] + "百" + int_to_cn(rem)
    return str(n)


def make_fingerprint(para_text: str, start: int, end: int, wrong: str) -> str:
    """上下文内容指纹：重排或换页后依然精准识别已否决项。"""
    norm = lambda s: re.sub(r"\s+", "", s)
    prev = norm(para_text[max(0, start - 20):start])
    nxt = norm(para_text[end:end + 20])
    raw = f"{prev}|{wrong}|{nxt}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


@lru_cache(maxsize=1)
def load_house_rules() -> dict:
    return json.loads((KNOWLEDGE_DIR / "house_rules.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_agency_history() -> list[dict]:
    return json.loads((KNOWLEDGE_DIR / "agency_history.json").read_text(encoding="utf-8"))


def reload_rules_cache() -> None:
    load_house_rules.cache_clear()
    load_agency_history.cache_clear()


def run_l1_rules(
    paragraphs: list[Paragraph],
    ignored_fps: set[str] | None = None,
    whitelist_terms: set[str] | None = None,
) -> list[IssueDraft]:
    """L1 本机零成本规则机检（词表 + 正则 + 法律首次全称 + 历史机构年份冲突 + 全书一致性）。"""
    ignored_fps = ignored_fps or set()
    whitelist_terms = whitelist_terms or set()
    rules = load_house_rules()
    agencies = load_agency_history()

    issues: list[IssueDraft] = []
    seen_laws: set[str] = set()

    def add_issue(
        p: Paragraph,
        start: int,
        end: int,
        category: str,
        severity: str,
        wrong: str,
        suggest: str,
        reason: str,
    ) -> None:
        if wrong in whitelist_terms:
            return
        fp = make_fingerprint(p.text, start, end, wrong)
        if fp in ignored_fps:
            return
        issues.append(
            IssueDraft(
                para_idx=p.idx,
                page=p.page,
                line_label=p.line_label,
                category=category,
                severity=severity,
                wrong_text=wrong,
                suggest_text=suggest,
                reason=reason,
                stage="L1",
                context_fp=fp,
            )
        )

    for p in paragraphs:
        text = p.text

        # 1. 社级精确词表（首选词/旧称/俗称/标准译名/不简化人名）
        for item in rules["exact_replacements"]:
            wrong = item["wrong"]
            # 避免“南加州大学”与“加州”重复命中
            for m in re.finditer(re.escape(wrong), text):
                if wrong == "加州" and m.start() > 0 and text[m.start() - 1] == "南":
                    continue
                add_issue(
                    p, m.start(), m.end(),
                    item["category"], item["severity"],
                    wrong, item["right"], item["reason"],
                )

        # 2. 语境敏感词提醒
        for item in rules["context_sensitive_terms"]:
            term = item["term"]
            for m in re.finditer(re.escape(term), text):
                add_issue(
                    p, m.start(), m.end(),
                    "社级语境核查", "review",
                    term, item["suggest"], item["reason"],
                )

        # 3. 国家法律法规首次出现必须用全称
        for m in re.finditer(r"《([^《》]{2,20}(?:法|民法典|刑法修正案（[^）]+）))》", text):
            law_name = m.group(1)
            full_match = m.group(0)
            if law_name in seen_laws:
                continue
            seen_laws.add(law_name)
            if not law_name.startswith("中华人民共和国"):
                base = law_name.split("（")[0]
                if base in rules["known_short_laws"] or law_name.startswith("刑法修正案"):
                    add_issue(
                        p, m.start(), m.end(),
                        "法律全称规范", "high",
                        full_match, f"《中华人民共和国{law_name}》",
                        "国家法律法规首次出现须写全称，若后文拟用简称须加括注说明",
                    )

        # 4. 禁止“汉阿混用”数字单位（百、千不可作数字单位，如 4千万 → 4000万）
        for m in re.finditer(r"(\d+)([百千])([万亿])", text):
            num = int(m.group(1))
            mul = 100 if m.group(2) == "百" else 1000
            add_issue(
                p, m.start(), m.end(),
                "数字规范", "high",
                m.group(0), f"{num * mul}{m.group(3)}",
                "不可汉阿混用，“万”“亿”可作数字单位，“百”“千”不能作数字单位",
            )

        # 5. 百分数范围漏前 %（20-30% → 20%—30%）
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*[-—~～]\s*(\d+(?:\.\d+)?)%", text):
            add_issue(
                p, m.start(), m.end(),
                "数字与符号规范", "high",
                m.group(0), f"{m.group(1)}%—{m.group(2)}%",
                "百分数范围前一个数值的百分号不可省略（GB/T 15835）",
            )

        # 6. 表次序/届次/部队番号/等级/刑期/学制/五百强用汉字数字
        for m in re.finditer(r"第(\d{1,3})([届大团师旅军]|掌骨|卷)", text):
            n = int(m.group(1))
            add_issue(
                p, m.start(), m.end(),
                "数字规范", "review",
                m.group(0), f"第{int_to_cn(n)}{m.group(2)}",
                "表次序、届次、部队番号等按出版规范宜用汉字数字",
            )

        for m in re.finditer(r"学制(\d{1,2})年", text):
            n = int(m.group(1))
            add_issue(
                p, m.start(), m.end(),
                "数字规范", "high",
                m.group(0), f"学制{int_to_cn(n)}年",
                "学制年限按出版规范用汉字数字",
            )

        for m in re.finditer(r"(有期徒刑|拘役)(\d{1,2})(个月|年)", text):
            n = int(m.group(2))
            add_issue(
                p, m.start(), m.end(),
                "数字规范", "high",
                m.group(0), f"{m.group(1)}{int_to_cn(n)}{m.group(3)}",
                "法定刑期须对齐《中华人民共和国刑法》使用汉字数字",
            )

        for m in re.finditer(r"世界500强", text):
            add_issue(
                p, m.start(), m.end(),
                "数字规范", "high",
                "世界500强", "世界五百强",
                "“五百强”同“十强”“百强”，按出版规范用汉字数字",
            )

        # 7. 日韩“兆”货币单位防歧义
        for m in re.finditer(r"(\d+(?:\.\d+)?)兆(韩元|日元)", text):
            add_issue(
                p, m.start(), m.end(),
                "单位换算规范", "high",
                m.group(0), f"{m.group(1)}万亿{m.group(2)}",
                "日韩语境中“兆”为一万亿，改用“万亿”避免中国读者误解为百万",
            )

        # 8. 重要政治局会议口语缩写日期（如 2021年730政治局会议）
        for m in re.finditer(r"(\d{4})年(\d{1,2})(\d{2})政治局会议", text):
            month, day = int(m.group(2)), int(m.group(3))
            if 1 <= month <= 12 and 1 <= day <= 31:
                add_issue(
                    p, m.start(), m.end(),
                    "涉政与官方表述", "high",
                    m.group(0), f"{m.group(1)}年{month}月{day}日政治局会议",
                    "重要中央会议日期须规范全写，不可口语缩写",
                )

        # 9. 省级政府不可称“制定...政策”
        for m in re.finditer(r"([\u4e00-\u9fa5]{2,5}省政府[^。；，]{0,12}制定[^。；，]{0,12})政策(?!措施)", text):
            add_issue(
                p, m.end() - 2, m.end(),
                "涉政与官方表述", "review",
                "政策", "政策措施",
                "“政策”由党和国家制定，省政府宜表述为制定落实政策的“政策措施”",
            )

        # 10. 历史机构名称与年份冲突检查（如 1983年误写“原卫生部”）
        year_match = re.search(r"(19\d{2}|20\d{2})年", text)
        event_year = int(year_match.group(1)) if year_match else None
        if event_year:
            for ag in agencies:
                names = [ag["name"], *ag.get("aliases", [])]
                for name in names:
                    # 情况A：当年机构尚存在却加了“原”字
                    pat_orig = f"原{name}"
                    for m in re.finditer(re.escape(pat_orig), text):
                        if ag["start_year"] <= event_year <= ag["end_year"]:
                            add_issue(
                                p, m.start(), m.end(),
                                "机构名称与年份", "high",
                                pat_orig, name,
                                f"{event_year}年“{name}”尚存（{ag['start_year']}—{ag['end_year']}年），叙述当年事件不可加“原”字。{ag['note']}",
                            )
                    # 情况B：机构成立前就误用新名称
                    for m in re.finditer(re.escape(name), text):
                        if m.start() > 0 and text[m.start() - 1] == "原":
                            continue
                        if event_year < ag["start_year"]:
                            add_issue(
                                p, m.start(), m.end(),
                                "机构名称与年份", "review",
                                name, name,
                                f"上下文年份为{event_year}年，但“{name}”于{ag['start_year']}年才组建，请核对历史同期规范机构名",
                            )

        # 11. 模糊相对时间词提醒（去年/今年）
        for m in re.finditer(r"(去年|今年)(?!（\d{4}年）)", text):
            add_issue(
                p, m.start(), m.end(),
                "时间表述规范", "review",
                m.group(1), f"{m.group(1)}（请补写具体年份）",
                "图书出版后“去年/今年”易产生时间歧义，建议括注具体年份",
            )

    # 12. 全书高频混淆词一致性扫描（做出/作出、制定/制订、塌缩/坍缩等）
    _check_book_consistency(paragraphs, add_issue)
    # 13. 全书整句重复与大段高度重复检测（防止粘贴遗留或跨章重复）
    _check_duplicate_content(paragraphs, add_issue)
    return issues


def _check_book_consistency(paragraphs: list[Paragraph], add_issue) -> None:
    variant_pairs = [
        ("做出", "作出"),
        ("制定", "制订"),
        ("塌缩", "坍缩"),
        ("账目", "帐目"),
        ("图像", "图象"),
        ("连接", "联接"),
        ("登录", "登陆"),
        ("必须", "必需"),
        ("其他", "其它"),
        ("标志", "标识"),
    ]
    full_text = "\n".join(p.text for p in paragraphs)
    for a, b in variant_pairs:
        cnt_a, cnt_b = full_text.count(a), full_text.count(b)
        if cnt_a > 0 and cnt_b > 0:
            minority, majority = (a, b) if cnt_a < cnt_b else (b, a)
            for p in paragraphs:
                for m in re.finditer(re.escape(minority), p.text):
                    add_issue(
                        p, m.start(), m.end(),
                        "全书用词统一", "review",
                        minority, majority,
                        f"全书混用“{a}”({cnt_a}次)与“{b}”({cnt_b}次)，请核查语境并保持前后说法统一",
                    )


def _check_duplicate_content(paragraphs: list[Paragraph], add_issue) -> None:
    """零成本检测全书整句重复（>=18字）与大段高相似重复（>=40字，8-gram重叠>=65%）。"""
    seen_sentences: dict[str, tuple[int, str]] = {}
    seen_shingles: list[tuple[int, str, set[str]]] = []

    for p in paragraphs:
        # 1) 整句重复
        for m in re.finditer(r"[^。！？；\n]{18,}[。！？]?", p.text):
            sent = m.group(0).strip()
            norm = re.sub(r"[\s，、；：。！？“”\"'（）()]", "", sent)
            if len(norm) < 16:
                continue
            if norm in seen_sentences:
                first_page, first_line = seen_sentences[norm]
                snippet = sent[:36] + ("…" if len(sent) > 36 else "")
                add_issue(
                    p, m.start(), m.end(),
                    "整句重复", "high",
                    sent, "",
                    f"与第 {first_page} 页（第 {first_line} 行）存在整句重复（“{snippet}”），建议删改避免冗余",
                )
            else:
                seen_sentences[norm] = (p.page, p.line_label)

        # 2) 大段高度重复（用 6-gram 集合 Jaccard 相似度，纯标准库极速）
        norm_para = re.sub(r"\s+", "", p.text)
        if len(norm_para) >= 40:
            shingles = {norm_para[i:i + 6] for i in range(len(norm_para) - 5)}
            matched = None
            for prev_page, prev_line, prev_set in seen_shingles:
                inter = len(shingles & prev_set)
                union = len(shingles | prev_set)
                sim = inter / union if union else 0.0
                if sim >= 0.65:
                    matched = (prev_page, prev_line, round(sim * 100))
                    break
            if matched:
                add_issue(
                    p, 0, min(len(p.text), 48),
                    "大段重复", "high",
                    p.text[:48], "",
                    f"本段与第 {matched[0]} 页（第 {matched[1]} 行）大段高度重复（相似度约 {matched[2]}%），请核查是否重复粘贴",
                )
            else:
                seen_shingles.append((p.page, p.line_label, shingles))
