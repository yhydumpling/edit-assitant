from __future__ import annotations

import asyncio
import json

from app.config import settings
from app.db import get_conn, get_ignored_sets, now_iso
from app.llm.deepseek import chat_json_with_usage
from app.models import IssueDraft, Paragraph
from app.rules.l1_engine import make_fingerprint, run_l1_rules
from app.verify.authority import build_char_diff_html, extract_claims_l2, verify_claim_l3

CHUNK_CHAR_LIMIT = 2800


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


async def _run_l3_proofread(
    chunk: list[Paragraph],
    ignored_fps: set[str],
    whitelist_terms: set[str],
) -> tuple[list[IssueDraft], int, int]:
    """L3 全文深度精校，返回 (issues, api_calls, tokens)。"""
    if not settings.deepseek_api_key:
        return [], 0, 0

    para_map = {p.idx: p for p in chunk}
    body = "\n".join(f"[{p.idx}] {p.text}" for p in chunk)
    prompt = (
        "请对以下书稿段落执行出版级四维精校（错别字与语境词、语病与并列残缺、史实与逻辑矛盾、十条导向红线、外文未译与标点、"
        "同一名词/术语/译名前后称呼不统一，以及明显整句或大段语义重复）。\n"
        "严守“可改可不改的不改”，仅输出确凿问题或高价值复核提醒。\n"
        "输出 JSON：{\"issues\": [{\"para_idx\": 0, \"category\": \"错别字/语病/导向核查/史实核验/外文汉译/全书用词统一/大段重复\", "
        "\"severity\": \"high或review\", \"wrong_text\": \"段落中精确存在的原词句\", "
        "\"suggest_text\": \"建议改为\", \"reason\": \"简明理由与依据\"}]}\n\n"
        f"{body}"
    )
    res, usage = await chat_json_with_usage(prompt, model=settings.deepseek_model)
    tokens = usage.get("total_tokens", 0)
    if not isinstance(res, dict):
        return [], 1, tokens

    out: list[IssueDraft] = []
    for item in res.get("issues", []):
        p = para_map.get(item.get("para_idx"))
        wrong = (item.get("wrong_text") or "").strip()
        suggest = (item.get("suggest_text") or "").strip()
        if not p or not wrong or wrong not in p.text or wrong in whitelist_terms:
            continue
        pos = p.text.find(wrong)
        fp = make_fingerprint(p.text, pos, pos + len(wrong), wrong)
        if fp in ignored_fps:
            continue
        out.append(
            IssueDraft(
                para_idx=p.idx,
                page=p.page,
                line_label=p.line_label,
                category=item.get("category", "AI精校"),
                severity=item.get("severity", "review"),
                wrong_text=wrong,
                suggest_text=suggest or wrong,
                reason=item.get("reason", ""),
                stage="L3",
                context_fp=fp,
            )
        )
    return out, 1, tokens


async def run_book_pipeline(book_id: int) -> None:
    """L1 → L2 → L3 全书串联异步流水线（记录 API 调用次数、Token 与异常信息，绝不静默吞错）。"""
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
        conn.execute(
            "DELETE FROM issues WHERE book_id = ? AND status = 'pending'", (book_id,)
        )
        conn.execute(
            "UPDATE books SET status = 'running', total_chunks = ?, done_chunks = 0, api_calls = 0, total_tokens = 0, last_error = '' WHERE id = ?",
            (len(chunks), book_id),
        )

    # 1. L1 全书规则与一致性检查（秒出结果，立刻可开始审）
    l1_issues = run_l1_rules(paragraphs, ignored_fps, whitelist_terms)
    with get_conn() as conn:
        _save_issues(conn, book_id, l1_issues)

    # 2. 按切片并发推进 L2（权威声明抽取）+ L3（权威库核验 + DeepSeek-Flash 精校）
    para_map = {p.idx: p for p in paragraphs}
    total_calls = 0
    total_tokens = 0
    errors: list[str] = []

    try:
        for done_idx, chunk in enumerate(chunks, start=1):
            claims = []
            l3_proof = []
            try:
                claims = await extract_claims_l2(chunk)
                if settings.deepseek_api_key:
                    total_calls += 1
            except Exception as e:
                errors.append(f"L2抽取失败: {e}")

            try:
                l3_proof, calls, toks = await _run_l3_proofread(chunk, ignored_fps, whitelist_terms)
                total_calls += calls
                total_tokens += toks
            except Exception as e:
                errors.append(f"L3精校失败: {e}")

            verify_results = []
            if claims:
                try:
                    verify_tasks = [
                        verify_claim_l3(c, para_map[c.para_idx], ignored_fps, whitelist_terms)
                        for c in claims
                        if c.para_idx in para_map
                    ]
                    verify_results = await asyncio.gather(*verify_tasks)
                except Exception as e:
                    errors.append(f"权威核验失败: {e}")

            with get_conn() as conn:
                _save_issues(conn, book_id, l3_proof)
                for v_issue, prov in verify_results:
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
                conn.execute(
                    "UPDATE books SET done_chunks = ?, api_calls = ?, total_tokens = ?, last_error = ? WHERE id = ?",
                    (done_idx, total_calls, total_tokens, " | ".join(errors[:2]), book_id),
                )

        with get_conn() as conn:
            conn.execute(
                "UPDATE books SET status = 'completed', api_calls = ?, total_tokens = ?, last_error = ? WHERE id = ?",
                (total_calls, total_tokens, " | ".join(errors[:2]), book_id),
            )
    except Exception as e:
        with get_conn() as conn:
            conn.execute(
                "UPDATE books SET status = 'error', last_error = ? WHERE id = ?",
                (str(e)[:400], book_id),
            )
