from __future__ import annotations

import asyncio
import json

from app.config import settings
from app.db import get_conn, get_ignored_sets, now_iso
from app.llm.deepseek import call_tool_with_usage
from app.models import IssueDraft, Paragraph
from app.rules.l1_engine import make_fingerprint, run_l1_rules
from app.verify.authority import ExtractedClaim, build_char_diff_html, verify_claim_l3

# DeepSeek V4 支持 1M 上下文：9000字大切片 + 4路并发，速度提升 5~10 倍
CHUNK_CHAR_LIMIT = 9000
MAX_CONCURRENCY = 4

AUDIT_TOOL_SCHEMA = {
    "type": "object",
    "properties": {
        "issues": {
            "type": "array",
            "description": "经 Skills 核验并过滤误报后的最终编校问题列表",
            "items": {
                "type": "object",
                "properties": {
                    "para_idx": {"type": "integer", "description": "段落编号 [idx]"},
                    "category": {
                        "type": "string",
                        "description": "错别字/首选词/数字规范/法律全称/标点符号/语病/史实核验/导向核查/外文汉译/全书用词统一/整句重复/大段重复",
                    },
                    "severity": {"type": "string", "enum": ["high", "review"]},
                    "wrong_text": {"type": "string", "description": "段落中精确存在的原词句（尽量简短精确）"},
                    "suggest_text": {"type": "string", "description": "建议修改后的文本（若建议整句删除则填空字符串）"},
                    "reason": {"type": "string", "description": "简明修改理由与所依规范"},
                },
                "required": ["para_idx", "category", "severity", "wrong_text", "suggest_text", "reason"],
            },
        },
        "claims": {
            "type": "array",
            "description": "严格符合 authority-verify 准入范围、需要联网核验官方原文的声明（绝不包含基金项目号、作者头衔落款、泛泛套话）",
            "items": {
                "type": "object",
                "properties": {
                    "para_idx": {"type": "integer"},
                    "claim_type": {
                        "type": "string",
                        "enum": ["leader_speech", "policy_doc", "law_statute", "party_history", "agency_date", "macro_stats"],
                    },
                    "raw_text": {"type": "string", "description": "原句中需要核验的精准短语或引文"},
                    "decontextualized": {"type": "string", "description": "结合上下文补全主体与年份后的完整声明"},
                    "is_direct_quote": {"type": "boolean"},
                    "query": {"type": "string", "description": "用于官方库检索的精简关键词"},
                },
                "required": ["para_idx", "claim_type", "raw_text", "decontextualized", "is_direct_quote", "query"],
            },
        },
    },
    "required": ["issues", "claims"],
}


def split_chunks(paragraphs: list[Paragraph]) -> list[list[Paragraph]]:
    chunks: list[list[Paragraph]] = []
    cur: list[Paragraph] = []
    cur_len = 0
    for p in paragraphs:
        if cur and cur_len + len(p.text) > CHUNK_CHAR_LIMIT:
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append(p)
        cur_len += len(p.text)
    if cur:
        chunks.append(cur)
    return chunks


def _save_issues(conn, book_id: int, drafts: list[IssueDraft]) -> list[int]:
    ids: list[int] = []
    for d in drafts:
        cur = conn.execute(
            """
            INSERT INTO issues (
                book_id, para_idx, page, line_label, category, severity,
                wrong_text, suggest_text, reason, stage,
                source_url, source_title, source_excerpt, diff_html,
                status, manual_text, context_fp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', '', ?)
            """,
            (
                book_id, d.para_idx, d.page, d.line_label, d.category, d.severity,
                d.wrong_text, d.suggest_text, d.reason, d.stage,
                d.source_url, d.source_title, d.source_excerpt,
                d.diff_html or build_char_diff_html(d.wrong_text, d.suggest_text),
                d.context_fp,
            ),
        )
        ids.append(cur.lastrowid)
    return ids


async def _audit_single_chunk(
    chunk: list[Paragraph],
    local_clues: list[IssueDraft],
    ignored_fps: set[str],
    whitelist_terms: set[str],
) -> tuple[list[IssueDraft], list[ExtractedClaim], int, int, float]:
    """单次合并调用（Tool Calling）：结合 Skills 交叉复核本地线索 + 深度精校 + 精准权威声明抽取。"""
    para_map = {p.idx: p for p in chunk}
    body = "\n".join(f"[{p.idx}] {p.text}" for p in chunk)

    clue_lines = [
        f"- 段落[{c.para_idx}] ({c.category}) 疑似「{c.wrong_text}」→「{c.suggest_text}」：{c.reason}"
        for c in local_clues
    ]
    clue_block = "\n".join(clue_lines[:80]) if clue_lines else "（本片无预检线索）"

    prompt = (
        "请阅读下方书稿段落与【本地预检线索】，结合系统 Skills 规范完成两件事，并调用 submit_editorial_audit 提交结果：\n"
        "1. 【交叉核验与深度精校】复核下方本地线索（确属错误的保留，语境合理误报的直接剔除，如“冶金精炼”“新闻通讯”等），"
        "同时补充检出深层错别字、语病、法律首次全称、史实/逻辑错误、社级十条导向红线与外文未译问题。"
        "注意：wrong_text 与 suggest_text 完全相同的无效条目（如符号未变）禁止输出！\n"
        "2. 【严选权威核验声明】仅抽取真正需要对照官方原文核验的领导人讲话引文、正式党政政策文件、法律条文或中央机构/历史会议时间点；"
        "严禁抽取作者基金项目号、作者头衔落款、泛泛套话！\n\n"
        f"【本地预检线索（请交叉复核过滤误报）】\n{clue_block}\n\n"
        f"【待审书稿段落】\n{body}"
    )

    res, usage = await call_tool_with_usage(
        prompt,
        "submit_editorial_audit",
        "提交经交叉核验后的编校问题列表与严格筛选的权威核验声明",
        AUDIT_TOOL_SCHEMA,
        model=settings.deepseek_model,
    )
    tokens = usage.get("total_tokens", 0)
    cost = float(usage.get("cost_rmb", 0.0))
    if not isinstance(res, dict):
        return [], [], 1, tokens, cost

    final_issues: list[IssueDraft] = []
    seen_keys: set[tuple[int, str]] = set()
    for item in res.get("issues", []):
        p = para_map.get(item.get("para_idx"))
        wrong = (item.get("wrong_text") or "").strip()
        suggest = (item.get("suggest_text") or "").strip()
        # 严格过滤空改或无意义同词替换（如 —— → ——）
        if not p or not wrong or wrong == suggest or wrong in whitelist_terms:
            continue
        if wrong not in p.text:
            continue
        if (p.idx, wrong) in seen_keys:
            continue
        seen_keys.add((p.idx, wrong))
        pos = p.text.find(wrong)
        fp = make_fingerprint(p.text, pos, pos + len(wrong), wrong)
        if fp in ignored_fps:
            continue
        final_issues.append(
            IssueDraft(
                para_idx=p.idx,
                page=p.page,
                line_label=p.line_label,
                category=item.get("category", "AI精校"),
                severity=item.get("severity", "review"),
                wrong_text=wrong,
                suggest_text=suggest,
                reason=item.get("reason", ""),
                stage="AI",
                context_fp=fp,
            )
        )

    claims: list[ExtractedClaim] = []
    for c in res.get("claims", []):
        p = para_map.get(c.get("para_idx"))
        raw = (c.get("raw_text") or "").strip()
        q = (c.get("query") or raw).strip()
        if not p or not raw or not q:
            continue
        # 再次兜底过滤基金编号、落款年月等明显噪音
        if any(noise in raw for noise in ("基金", "专项项目", "项目(", "项目（", "党委书记", "院士")):
            continue
        claims.append(
            ExtractedClaim(
                para_idx=p.idx,
                page=p.page,
                line_label=p.line_label,
                claim_type=c.get("claim_type", "policy_doc"),
                raw_text=raw[:160],
                decontextualized=(c.get("decontextualized") or raw)[:200],
                is_direct_quote=bool(c.get("is_direct_quote", "“" in raw)),
                query=q[:80],
            )
        )

    return final_issues, claims, 1, tokens, cost


async def run_book_pipeline(book_id: int) -> None:
    """
    轻量高速流水线（Skill 驱动 + 本地线索交叉核验 + 4 路并发）：
    - 有 DeepSeek API Key：本地先秒扫全书线索（跨页重复、词频混用、高置信词表），再按 9000 字大切片 4 路并发交给大模型结合 SKILL.md 交叉比对过滤后统一输出，最后对严选的权威声明并发核验。
    - 无 API Key：直接输出本地预检线索，离线也能试用。
    """
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM paragraphs WHERE book_id = ? ORDER BY idx", (book_id,)
        ).fetchall()
        paragraphs = [
            Paragraph(
                idx=r["idx"], page=r["page"], line_no=r["line_no"],
                rev_line_no=r["rev_line_no"], line_label=r["line_label"],
                text=r["text"], para_hash=r["para_hash"],
                bbox=json.loads(r["bbox_json"] or "null"),
            )
            for r in rows
        ]
        ignored_fps, whitelist_terms = get_ignored_sets(conn, book_id)
        chunks = split_chunks(paragraphs)
        conn.execute("DELETE FROM issues WHERE book_id = ? AND status = 'pending'", (book_id,))
        conn.execute(
            "UPDATE books SET status = 'running', total_chunks = ?, done_chunks = 0, api_calls = 0, total_tokens = 0, est_cost_rmb = 0, last_error = '' WHERE id = ?",
            (len(chunks), book_id),
        )

    # 1. 本地秒扫全书线索（跨页重复、词频前后统一、社级基础词表）
    local_clues = run_l1_rules(paragraphs, ignored_fps, whitelist_terms)

    # 无 API Key 时退化为本地预检输出
    if not settings.deepseek_api_key:
        with get_conn() as conn:
            _save_issues(conn, book_id, local_clues)
            conn.execute(
                "UPDATE books SET status = 'completed', done_chunks = ? WHERE id = ?",
                (len(chunks), book_id),
            )
        return

    # 2. 有 API Key：按切片分组本地线索，4 路并发交由 DeepSeek 结合 SKILL.md 交叉核验并合并抽取权威声明
    para_map = {p.idx: p for p in paragraphs}
    clues_by_para: dict[int, list[IssueDraft]] = {}
    for c in local_clues:
        clues_by_para.setdefault(c.para_idx, []).append(c)

    sem = asyncio.Semaphore(MAX_CONCURRENCY)
    done_count = 0
    total_calls = 0
    total_tokens = 0
    total_cost = 0.0
    errors: list[str] = []
    all_claims: list[ExtractedClaim] = []

    async def process_chunk(chunk: list[Paragraph]) -> None:
        nonlocal done_count, total_calls, total_tokens, total_cost
        chunk_clues = [c for p in chunk for c in clues_by_para.get(p.idx, [])]
        async with sem:
            try:
                issues, claims, calls, toks, cost = await _audit_single_chunk(
                    chunk, chunk_clues, ignored_fps, whitelist_terms
                )
                total_calls += calls
                total_tokens += toks
                total_cost = round(total_cost + cost, 4)
                all_claims.extend(claims)
                with get_conn() as conn:
                    _save_issues(conn, book_id, issues)
                    done_count += 1
                    conn.execute(
                        "UPDATE books SET done_chunks = ?, api_calls = ?, total_tokens = ?, est_cost_rmb = ? WHERE id = ?",
                        (done_count, total_calls, total_tokens, total_cost, book_id),
                    )
            except Exception as e:
                # 单片 API 异常时，保留该片高置信本地线索兜底并记录错误
                errors.append(str(e))
                with get_conn() as conn:
                    _save_issues(conn, book_id, [c for c in chunk_clues if c.severity == "high"])
                    done_count += 1
                    conn.execute(
                        "UPDATE books SET done_chunks = ?, last_error = ? WHERE id = ?",
                        (done_count, " | ".join(errors[:2]), book_id),
                    )

    try:
        await asyncio.gather(*(process_chunk(ch) for ch in chunks))

        # 3. 对全书去重后的严选权威声明并发核验官方原文
        seen_q: set[str] = set()
        unique_claims: list[ExtractedClaim] = []
        for c in all_claims:
            if c.query not in seen_q and c.para_idx in para_map:
                seen_q.add(c.query)
                unique_claims.append(c)

        if unique_claims:
            async def verify_one(cl: ExtractedClaim):
                async with sem:
                    return await verify_claim_l3(cl, para_map[cl.para_idx], ignored_fps, whitelist_terms)

            v_results = await asyncio.gather(*(verify_one(c) for c in unique_claims), return_exceptions=True)
            with get_conn() as conn:
                for r in v_results:
                    if isinstance(r, Exception):
                        errors.append(f"权威核验异常: {r}")
                        continue
                    v_issue, prov = r
                    issue_id = 0
                    if v_issue:
                        issue_id = _save_issues(conn, book_id, [v_issue])[0]
                    conn.execute(
                        """
                        INSERT INTO provenance_logs (
                            book_id, issue_id, claim_type, claim_text, decontextualized,
                            route_source, source_url, source_title, official_excerpt, verdict, verified_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            book_id, issue_id, prov["claim_type"], prov["claim_text"],
                            prov["decontextualized"], prov["route_source"], prov["source_url"],
                            prov["source_title"], prov["official_excerpt"], prov["verdict"], now_iso(),
                        ),
                    )

        with get_conn() as conn:
            conn.execute(
                "UPDATE books SET status = 'completed', api_calls = ?, total_tokens = ?, est_cost_rmb = ?, last_error = ? WHERE id = ?",
                (total_calls, total_tokens, total_cost, " | ".join(errors[:2]), book_id),
            )
    except Exception as e:
        with get_conn() as conn:
            conn.execute(
                "UPDATE books SET status = 'error', last_error = ? WHERE id = ?",
                (str(e)[:400], book_id),
            )
