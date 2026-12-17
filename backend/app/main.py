from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import (
    APP_VERSION,
    CUSTOM_TEMPLATES_DIR,
    EXPORTS_DIR,
    FRONTEND_DIST_DIR,
    KNOWLEDGE_DIR,
    UPLOADS_DIR,
    is_offpeak_beijing,
    settings,
)
from app.updater import check_latest_release, get_update_progress, start_update_background
from app.db import get_conn, init_db, now_iso, row_to_dict
from app.exporters.ledger_export import export_proofread_log_docx, export_provenance_xlsx
from app.exporters.pdf_export import export_pdf_revised
from app.exporters.word_export import export_paragraphs_to_word, export_word_revised
from app.forms.book_forms import compute_book_metrics, generate_form
from app.forms.universal_filler import (
    extract_example_text,
    propose_template_values,
    render_filled_template,
    scan_template_slots,
)
from app.llm.deepseek import test_api_connection
from app.parsers.document import parse_document
from app.parsers.pdf_view import extract_text_in_rect, get_pdf_page_overlay, render_pdf_page_png
from app.pipeline.runner import run_book_pipeline
from app.skills_manager import (
    list_skills,
    propose_update_from_chat,
    propose_update_from_feedback,
    propose_update_from_review,
    save_skill,
)
from app.verify.authority import build_char_diff_html, load_authority_sources, save_authority_sources

init_db()

app = FastAPI(title="Editorial AI", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class IssueActionBody(BaseModel):
    action: str  # accept | reject | manual | pending
    manual_text: str = ""
    whitelist_scope: str = ""  # "" | "book" | "global"


class BatchAcceptBody(BaseModel):
    categories: list[str] = []
    severity: str = "high"


class ExtractRectBody(BaseModel):
    page: int
    rect: list[float]


class ManualIssueBody(BaseModel):
    page: int = 1
    line_label: str = "1"
    para_idx: int = 0
    wrong_text: str
    suggest_text: str
    reason: str = "人工编校修改"
    category: str = "人工修改"
    bbox: list[float] | None = None


class SettingsBody(BaseModel):
    deepseek_api_key: str | None = None
    deepseek_base_url: str | None = None
    deepseek_model: str | None = None
    deepseek_pro_model: str | None = None
    fast_no_thinking: bool | None = None
    prefer_offpeak: bool | None = None
    search_provider: str | None = None
    search_api_key: str | None = None
    update_mirror: str | None = None


class ApplyUpdateBody(BaseModel):
    download_url: str
    target_version: str


class WhitelistBody(BaseModel):
    scope: str = "global"
    book_id: int = 0
    term: str


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "version": APP_VERSION,
        "model": settings.deepseek_model,
        "has_api_key": bool(settings.deepseek_api_key),
        "is_offpeak_now": is_offpeak_beijing(),
        "exports_dir": str(EXPORTS_DIR),
    }


@app.get("/api/update/check")
async def api_check_update() -> dict[str, Any]:
    return await check_latest_release()


@app.get("/api/update/progress")
def api_update_progress() -> dict[str, Any]:
    return get_update_progress()


@app.post("/api/update/apply")
async def api_apply_update(body: ApplyUpdateBody) -> dict[str, Any]:
    return await start_update_background(body.download_url, body.target_version)


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return {
        "version": APP_VERSION,
        "has_api_key": bool(settings.deepseek_api_key),
        "deepseek_base_url": settings.deepseek_base_url,
        "deepseek_model": settings.deepseek_model,
        "deepseek_pro_model": settings.deepseek_pro_model,
        "fast_no_thinking": settings.fast_no_thinking,
        "prefer_offpeak": settings.prefer_offpeak,
        "search_provider": settings.search_provider,
        "update_mirror": settings.update_mirror,
        "is_offpeak_now": is_offpeak_beijing(),
        "exports_dir": str(EXPORTS_DIR),
    }


@app.post("/api/settings")
def update_settings(body: SettingsBody) -> dict[str, Any]:
    if body.deepseek_api_key is not None:
        settings.deepseek_api_key = body.deepseek_api_key.strip()
    if body.deepseek_base_url:
        settings.deepseek_base_url = body.deepseek_base_url.strip().rstrip("/")
    if body.deepseek_model:
        settings.deepseek_model = body.deepseek_model.strip()
    if body.deepseek_pro_model:
        settings.deepseek_pro_model = body.deepseek_pro_model.strip()
    if body.fast_no_thinking is not None:
        settings.fast_no_thinking = body.fast_no_thinking
    if body.prefer_offpeak is not None:
        settings.prefer_offpeak = body.prefer_offpeak
    if body.search_provider is not None:
        settings.search_provider = body.search_provider.strip()
    if body.search_api_key is not None:
        settings.search_api_key = body.search_api_key.strip()
    if body.update_mirror is not None:
        settings.update_mirror = body.update_mirror.strip()
    settings.save()
    return get_settings()


@app.post("/api/settings/test")
async def test_settings_api() -> dict[str, Any]:
    return await test_api_connection()


@app.post("/api/exports/open-folder")
def open_exports_folder() -> dict[str, Any]:
    import os
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if hasattr(os, "startfile"):
        os.startfile(str(EXPORTS_DIR))
    return {"ok": True, "exports_dir": str(EXPORTS_DIR)}


@app.get("/api/books")
def list_books() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM books ORDER BY id DESC").fetchall()
        return [row_to_dict(r) for r in rows]


@app.post("/api/books/upload")
async def upload_book(file: UploadFile = File(...), auto_run: bool = True) -> dict[str, Any]:
    filename = Path(file.filename or "manuscript.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in (".pdf", ".docx", ".txt"):
        raise HTTPException(400, "仅支持 PDF / DOCX / TXT 文件")

    save_name = f"{datetime_stamp()}_{filename}"
    dest = UPLOADS_DIR / save_name
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    paragraphs, page_count, char_count = parse_document(dest)
    title = Path(filename).stem
    init_profile = {
        "title": title,
        "total_pages": page_count,
        "char_k": round(char_count / 1000, 1),
        "format_fold": 32,
        "trim_size": "140*209",
        "edition": "1版1次",
    }

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO books (title, filename, file_type, file_path, status, page_count, char_count, profile_json, created_at)
            VALUES (?, ?, ?, ?, 'uploaded', ?, ?, ?, ?)
            """,
            (title, filename, ext.lstrip("."), str(dest), page_count, char_count, json.dumps(init_profile, ensure_ascii=False), now_iso()),
        )
        book_id = cur.lastrowid
        conn.executemany(
            """
            INSERT INTO paragraphs (book_id, idx, page, line_no, rev_line_no, line_label, text, para_hash, bbox_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (book_id, p.idx, p.page, p.line_no, p.rev_line_no, p.line_label, p.text, p.para_hash, json.dumps(p.bbox))
                for p in paragraphs
            ],
        )
        book = row_to_dict(conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone())

    if auto_run:
        asyncio.create_task(run_book_pipeline(book_id))
    return book


@app.post("/api/books/{book_id}/run")
async def trigger_run(book_id: int) -> dict[str, Any]:
    asyncio.create_task(run_book_pipeline(book_id))
    return {"started": True, "book_id": book_id}


@app.delete("/api/books/{book_id}")
def delete_book(book_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        for tbl in ("paragraphs", "issues", "provenance_logs", "ignore_fingerprints"):
            conn.execute(f"DELETE FROM {tbl} WHERE book_id = ?", (book_id,))
        conn.execute("DELETE FROM whitelist_terms WHERE scope = 'book' AND book_id = ?", (book_id,))
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
    return {"ok": True}


@app.get("/api/books/{book_id}")
def get_book_detail(book_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        book = row_to_dict(conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone())
        if not book:
            raise HTTPException(404, "书目不存在")
        paras = [dict(r) for r in conn.execute("SELECT * FROM paragraphs WHERE book_id = ? ORDER BY idx", (book_id,))]
        issues = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE book_id = ? ORDER BY para_idx, id", (book_id,))]
        logs = [dict(r) for r in conn.execute("SELECT * FROM provenance_logs WHERE book_id = ? ORDER BY id", (book_id,))]
    book["metrics"] = compute_book_metrics(book, book.get("profile", {}))
    return {"book": book, "paragraphs": paras, "issues": issues, "provenance_logs": logs}


@app.post("/api/issues/{issue_id}/action")
def act_on_issue(issue_id: int, body: IssueActionBody) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM issues WHERE id = ?", (issue_id,)).fetchone()
        if not row:
            raise HTTPException(404, "问题条目不存在")

        status_map = {"accept": "accepted", "reject": "rejected", "manual": "manual", "pending": "pending"}
        new_status = status_map[body.action]
        conn.execute(
            "UPDATE issues SET status = ?, manual_text = ? WHERE id = ?",
            (new_status, body.manual_text, issue_id),
        )

        # 点“否”自动写入双级免打扰记忆
        if new_status == "rejected":
            conn.execute(
                "INSERT OR IGNORE INTO ignore_fingerprints (book_id, context_fp, wrong_text, created_at) VALUES (?, ?, ?, ?)",
                (row["book_id"], row["context_fp"], row["wrong_text"], now_iso()),
            )
            if body.whitelist_scope in ("book", "global"):
                bid = row["book_id"] if body.whitelist_scope == "book" else 0
                conn.execute(
                    "INSERT OR IGNORE INTO whitelist_terms (scope, book_id, term, created_at) VALUES (?, ?, ?, ?)",
                    (body.whitelist_scope, bid, row["wrong_text"], now_iso()),
                )
                # 同步将本书其余同词 pending 条目标记为 rejected
                conn.execute(
                    "UPDATE issues SET status = 'rejected' WHERE book_id = ? AND wrong_text = ? AND status = 'pending'",
                    (row["book_id"], row["wrong_text"]),
                )

        updated = dict(conn.execute("SELECT * FROM issues WHERE id = ?", (issue_id,)).fetchone())
    return updated


@app.post("/api/books/{book_id}/batch-accept")
def batch_accept(book_id: int, body: BatchAcceptBody) -> dict[str, Any]:
    with get_conn() as conn:
        if body.categories:
            placeholders = ",".join("?" * len(body.categories))
            cur = conn.execute(
                f"UPDATE issues SET status = 'accepted' WHERE book_id = ? AND status = 'pending' AND severity = ? AND category IN ({placeholders})",
                [book_id, body.severity, *body.categories],
            )
        else:
            cur = conn.execute(
                "UPDATE issues SET status = 'accepted' WHERE book_id = ? AND status = 'pending' AND severity = ? AND category != '权威在线核验'",
                (book_id, body.severity),
            )
        return {"updated": cur.rowcount}


@app.post("/api/books/{book_id}/issues/manual")
def create_manual_issue(book_id: int, body: ManualIssueBody) -> dict[str, Any]:
    """人工新增非 AI 检出的修改标注（自动归入已通过，并完整包含在留痕稿与校对记录表中）。"""
    with get_conn() as conn:
        book = conn.execute("SELECT id FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book:
            raise HTTPException(404, "书目不存在")

        para_idx = body.para_idx
        if para_idx == 0 and body.wrong_text:
            # 尽量自动匹配所属段落索引（便于 Word 净稿与全文视图定位）
            row_p = conn.execute(
                "SELECT idx FROM paragraphs WHERE book_id = ? AND page = ? AND instr(text, ?) > 0 LIMIT 1",
                (book_id, body.page, body.wrong_text[:20]),
            ).fetchone()
            if row_p:
                para_idx = row_p["idx"]

        cur = conn.execute(
            """
            INSERT INTO issues (
                book_id, para_idx, page, line_label, category, severity,
                wrong_text, suggest_text, reason, stage,
                source_url, source_title, source_excerpt, diff_html,
                status, manual_text, context_fp, bbox_json
            ) VALUES (?, ?, ?, ?, ?, 'high', ?, ?, ?, '人工', '', '', '', ?, 'manual', ?, '', ?)
            """,
            (
                book_id, para_idx, body.page, body.line_label, body.category,
                body.wrong_text, body.suggest_text, body.reason or "人工编校修改",
                build_char_diff_html(body.wrong_text, body.suggest_text),
                body.suggest_text, json.dumps(body.bbox),
            ),
        )
        created = dict(conn.execute("SELECT * FROM issues WHERE id = ?", (cur.lastrowid,)).fetchone())
    return created


@app.delete("/api/issues/{issue_id}")
def delete_issue(issue_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM issues WHERE id = ?", (issue_id,))
    return {"ok": True}


@app.get("/api/books/{book_id}/pdf/page/{page_num}")
def get_pdf_page_image(book_id: int, page_num: int, scale: float = 1.6):
    with get_conn() as conn:
        book = conn.execute("SELECT file_type, file_path FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book or book["file_type"] != "pdf":
        raise HTTPException(404, "仅 PDF 书稿支持原版页面视图")
    png = render_pdf_page_png(book["file_path"], page_num, scale=max(1.0, min(2.5, scale)))
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/books/{book_id}/pdf/page/{page_num}/overlay")
def get_pdf_overlay(book_id: int, page_num: int) -> dict[str, Any]:
    with get_conn() as conn:
        book = conn.execute("SELECT file_type, file_path FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book or book["file_type"] != "pdf":
            raise HTTPException(404, "仅 PDF 书稿支持原版叠层")
        page_issues = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM issues WHERE book_id = ? AND page = ? ORDER BY id",
                (book_id, page_num),
            )
        ]
    return get_pdf_page_overlay(book["file_path"], page_num, page_issues)


@app.post("/api/books/{book_id}/pdf/extract-rect")
def api_extract_pdf_rect(book_id: int, body: ExtractRectBody) -> dict[str, Any]:
    with get_conn() as conn:
        book = conn.execute("SELECT file_type, file_path FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book or book["file_type"] != "pdf":
        raise HTTPException(404, "仅 PDF 书稿支持框选抓取")
    return extract_text_in_rect(book["file_path"], body.page, body.rect)


@app.put("/api/books/{book_id}/profile")
def update_profile(book_id: int, profile: dict[str, Any]) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not row:
            raise HTTPException(404, "书目不存在")
        title = profile.get("title") or row["title"]
        conn.execute(
            "UPDATE books SET title = ?, profile_json = ? WHERE id = ?",
            (title, json.dumps(profile, ensure_ascii=False), book_id),
        )
        book = row_to_dict(conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone())
    book["metrics"] = compute_book_metrics(book, profile)
    return book


@app.get("/api/books/{book_id}/export/{export_kind}")
def export_artifact(book_id: int, export_kind: str, track_changes: bool = True):
    with get_conn() as conn:
        book = row_to_dict(conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone())
        if not book:
            raise HTTPException(404, "书目不存在")
        paras = [dict(r) for r in conn.execute("SELECT * FROM paragraphs WHERE book_id = ? ORDER BY idx", (book_id,))]
        issues = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE book_id = ? ORDER BY para_idx, id", (book_id,))]
        logs = [dict(r) for r in conn.execute("SELECT * FROM provenance_logs WHERE book_id = ? ORDER BY id", (book_id,))]

    stem = book["title"]
    if export_kind in ("revised", "revised_clean"):
        use_track = export_kind == "revised" and track_changes
        suffix = "留痕修订" if use_track else "改后净稿"
        if book["file_type"] == "docx":
            out = export_word_revised(book["file_path"], issues, EXPORTS_DIR / f"{book_id}_{stem}_{suffix}.docx", track_changes=use_track)
        elif book["file_type"] == "pdf" and use_track:
            out = export_pdf_revised(book["file_path"], issues, EXPORTS_DIR / f"{book_id}_{stem}_直改留痕.pdf")
        else:
            out = export_paragraphs_to_word(paras, issues, EXPORTS_DIR / f"{book_id}_{stem}_{suffix}.docx", track_changes=use_track)
    elif export_kind == "proofread_log":
        out = export_proofread_log_docx(book, issues, EXPORTS_DIR / f"{book_id}_{stem}_校对工作记录表.docx")
    elif export_kind == "provenance":
        out = export_provenance_xlsx(book, logs, EXPORTS_DIR / f"{book_id}_{stem}_权威核查溯源清单.xlsx")
    elif export_kind in ("record_book_2024", "extra_check_submit", "print_audit_ticket", "prepress_approval"):
        ext = "xlsx" if export_kind == "record_book_2024" else "docx"
        out = generate_form(export_kind, book, issues, EXPORTS_DIR / f"{book_id}_{stem}_{export_kind}.{ext}")
    else:
        raise HTTPException(400, f"未知导出类型: {export_kind}")

    return FileResponse(out, filename=out.name)


@app.get("/api/whitelist")
def list_whitelist() -> dict[str, Any]:
    with get_conn() as conn:
        terms = [dict(r) for r in conn.execute("SELECT * FROM whitelist_terms ORDER BY id DESC")]
        fps = [dict(r) for r in conn.execute("SELECT * FROM ignore_fingerprints ORDER BY id DESC LIMIT 100")]
    rules = json.loads((KNOWLEDGE_DIR / "house_rules.json").read_text(encoding="utf-8"))
    return {"whitelist_terms": terms, "ignore_fingerprints": fps, "house_rules_count": len(rules["exact_replacements"])}


@app.post("/api/whitelist")
def add_whitelist(body: WhitelistBody) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO whitelist_terms (scope, book_id, term, created_at) VALUES (?, ?, ?, ?)",
            (body.scope, body.book_id, body.term.strip(), now_iso()),
        )
    return {"ok": True}


@app.delete("/api/whitelist/{item_id}")
def delete_whitelist(item_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM whitelist_terms WHERE id = ?", (item_id,))
    return {"ok": True}


# --- Skill 维护与自进化 ---

class SkillSaveBody(BaseModel):
    content: str


class SkillChatBody(BaseModel):
    instruction: str
    draft_content: str = ""


class AuthoritySourceBody(BaseModel):
    name: str
    search_url: str
    domain: str = ""
    category: str = "all"
    priority: int = 10
    enabled: bool = True
    note: str = ""


class AuthorityImportBody(BaseModel):
    text: str  # 每行支持 “名称,网址” 或 “网址”


@app.get("/api/skills")
def api_list_skills() -> list[dict[str, str]]:
    return list_skills()


@app.put("/api/skills/{skill_name}")
def api_save_skill(skill_name: str, body: SkillSaveBody) -> dict[str, str]:
    return save_skill(skill_name, body.content)


@app.post("/api/skills/{skill_name}/chat-edit")
async def api_chat_edit_skill(skill_name: str, body: SkillChatBody) -> dict[str, Any]:
    return await propose_update_from_chat(skill_name, body.instruction, body.draft_content)


@app.post("/api/skills/{skill_name}/learn-review")
async def api_learn_skill_from_review(skill_name: str, file: UploadFile = File(...)) -> dict[str, Any]:
    fname = Path(file.filename or "review.txt").name
    tmp = UPLOADS_DIR / f"review_{datetime_stamp()}_{fname}"
    with tmp.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    paras, _, _ = parse_document(tmp)
    text = "\n".join(p.text for p in paras)
    return await propose_update_from_review(skill_name, text)


@app.post("/api/skills/{skill_name}/learn-feedback")
async def api_learn_skill_from_feedback(skill_name: str, book_id: int = 0) -> dict[str, Any]:
    with get_conn() as conn:
        if book_id:
            manuals = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE book_id = ? AND (stage = '人工' OR status = 'manual') ORDER BY id DESC LIMIT 60", (book_id,))]
            rejects = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE book_id = ? AND status = 'rejected' ORDER BY id DESC LIMIT 60", (book_id,))]
        else:
            manuals = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE stage = '人工' OR status = 'manual' ORDER BY id DESC LIMIT 60")]
            rejects = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE status = 'rejected' ORDER BY id DESC LIMIT 60")]
    return await propose_update_from_feedback(skill_name, manuals, rejects)


# --- 自定义权威检索网站库维护 ---

@app.get("/api/authority-sources")
def api_list_authority_sources() -> list[dict[str, Any]]:
    return load_authority_sources()


@app.post("/api/authority-sources")
def api_add_authority_source(body: AuthoritySourceBody) -> list[dict[str, Any]]:
    from urllib.parse import urlparse
    items = load_authority_sources()
    url = body.search_url.strip()
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url
    domain = body.domain.strip() or urlparse(url).netloc
    items.append({
        "id": f"src_{datetime_stamp()}_{len(items)}",
        "name": body.name.strip() or domain,
        "domain": domain,
        "search_url": url,
        "category": body.category or "all",
        "priority": body.priority,
        "enabled": body.enabled,
        "note": body.note.strip(),
    })
    return save_authority_sources(items)


@app.post("/api/authority-sources/import")
async def api_import_authority_sources(
    file: UploadFile | None = File(None),
    text: str = Form(""),
) -> list[dict[str, Any]]:
    """支持直接粘贴多行或上传 .txt/.csv 批量导入权威网站（每行：名称,网址 或 网址）。"""
    from urllib.parse import urlparse
    raw = text
    if file and file.filename:
        raw = (await file.read()).decode("utf-8", errors="ignore")
    items = load_authority_sources()
    existing_urls = {i.get("search_url") for i in items}
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = [p.strip() for p in re.split(r"[,，\t|]+", s) if p.strip()]
        if len(parts) >= 2:
            name, url = parts[0], parts[1]
        else:
            url = parts[0]
            name = ""
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if url in existing_urls:
            continue
        existing_urls.add(url)
        domain = urlparse(url).netloc
        items.append({
            "id": f"src_{datetime_stamp()}_{len(items)}",
            "name": name or domain,
            "domain": domain,
            "search_url": url,
            "category": "all",
            "priority": len(items) + 1,
            "enabled": True,
            "note": "批量导入",
        })
    return save_authority_sources(items)


@app.put("/api/authority-sources/{source_id}/toggle")
def api_toggle_authority_source(source_id: str) -> list[dict[str, Any]]:
    items = load_authority_sources()
    for it in items:
        if it.get("id") == source_id:
            it["enabled"] = not it.get("enabled", True)
    return save_authority_sources(items)


@app.delete("/api/authority-sources/{source_id}")
def api_delete_authority_source(source_id: str) -> list[dict[str, Any]]:
    items = [it for it in load_authority_sources() if it.get("id") != source_id]
    return save_authority_sources(items)


# --- 通用任意 Word / Excel 模板上传与智能填表 ---

class RenderTemplateBody(BaseModel):
    values: dict[str, str]


@app.get("/api/templates")
def list_templates() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM custom_templates ORDER BY id DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["slots"] = json.loads(d.pop("slots_json") or "[]")
            out.append(d)
        return out


@app.post("/api/templates/upload")
async def upload_custom_template(
    template: UploadFile = File(...),
    example: UploadFile | None = File(None),
    name: str = Form(""),
) -> dict[str, Any]:
    tpl_name = Path(template.filename or "template.docx").name
    ext = Path(tpl_name).suffix.lower()
    if ext not in (".docx", ".xlsx"):
        raise HTTPException(400, "模板文件仅支持 .docx 或 .xlsx")

    stamp = datetime_stamp()
    tpl_path = CUSTOM_TEMPLATES_DIR / f"{stamp}_{tpl_name}"
    with tpl_path.open("wb") as f:
        shutil.copyfileobj(template.file, f)

    ex_path_str = ""
    if example and example.filename:
        ex_name = Path(example.filename).name
        ex_path = CUSTOM_TEMPLATES_DIR / f"{stamp}_example_{ex_name}"
        with ex_path.open("wb") as f:
            shutil.copyfileobj(example.file, f)
        ex_path_str = str(ex_path)

    slots = scan_template_slots(tpl_path)
    display_name = name.strip() or Path(tpl_name).stem

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO custom_templates (name, file_type, template_path, example_path, slots_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (display_name, ext.lstrip("."), str(tpl_path), ex_path_str, json.dumps(slots, ensure_ascii=False), now_iso()),
        )
        tid = cur.lastrowid
    return {"id": tid, "name": display_name, "file_type": ext.lstrip("."), "slots": slots, "has_example": bool(ex_path_str)}


@app.delete("/api/templates/{template_id}")
def delete_custom_template(template_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM custom_templates WHERE id = ?", (template_id,))
    return {"ok": True}


@app.post("/api/books/{book_id}/fill-template/{template_id}")
async def fill_custom_template(book_id: int, template_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        book = row_to_dict(conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone())
        tpl = conn.execute("SELECT * FROM custom_templates WHERE id = ?", (template_id,)).fetchone()
        if not book or not tpl:
            raise HTTPException(404, "书目或模板不存在")
        paras = [dict(r) for r in conn.execute("SELECT * FROM paragraphs WHERE book_id = ? ORDER BY idx", (book_id,))]
        issues = [dict(r) for r in conn.execute("SELECT * FROM issues WHERE book_id = ? ORDER BY para_idx, id", (book_id,))]

    slots = json.loads(tpl["slots_json"] or "[]")
    ex_text = extract_example_text(tpl["example_path"])
    values = await propose_template_values(slots, book, paras, issues, ex_text)
    return {"template_id": template_id, "template_name": tpl["name"], "file_type": tpl["file_type"], "slots": slots, "values": values}


@app.post("/api/books/{book_id}/export-filled/{template_id}")
def export_filled_template(book_id: int, template_id: int, body: RenderTemplateBody):
    with get_conn() as conn:
        book = row_to_dict(conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone())
        tpl = conn.execute("SELECT * FROM custom_templates WHERE id = ?", (template_id,)).fetchone()
        if not book or not tpl:
            raise HTTPException(404, "书目或模板不存在")

    slots = json.loads(tpl["slots_json"] or "[]")
    ext = tpl["file_type"]
    out = EXPORTS_DIR / f"{book_id}_{book['title']}_{tpl['name']}_已填.{ext}"
    render_filled_template(tpl["template_path"], slots, body.values, out)
    return FileResponse(out, filename=out.name)


def datetime_stamp() -> str:
    from datetime import datetime
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# Release 模式：FastAPI 直接托管编译好的前端静态包（单进程单端口，无需 Node.js）
if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        candidate = FRONTEND_DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST_DIR / "index.html")
