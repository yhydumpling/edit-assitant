from __future__ import annotations

import json
import re
from typing import Any

from app.config import SKILLS_DIR, settings
from app.llm.deepseek import call_tool_with_usage

SKILL_UPDATE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "本次增删改的简明摘要（1~3句）"},
        "changes": {
            "type": "array",
            "items": {"type": "string"},
            "description": "逐条列出的新增、修改或删减说明",
        },
        "updated_content": {"type": "string", "description": "合并优化后的完整 SKILL.md 正文（保留 YAML frontmatter）"},
    },
    "required": ["summary", "changes", "updated_content"],
}


def list_skills() -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not SKILLS_DIR.exists():
        return out
    for md in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        name = md.parent.name
        content = md.read_text(encoding="utf-8")
        desc_m = re.search(r"^description:\s*(.+)$", content, flags=re.M)
        out.append({
            "name": name,
            "description": desc_m.group(1).strip() if desc_m else name,
            "content": content,
        })
    return out


def save_skill(name: str, content: str) -> dict[str, str]:
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "", name)
    target_dir = SKILLS_DIR / safe_name
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "SKILL.md"
    target.write_text(content, encoding="utf-8")
    return {"name": safe_name, "content": content}


async def propose_update_from_review(skill_name: str, review_text: str) -> dict[str, Any]:
    """上传新的审阅意见文档，由大模型对比现有 SKILL.md 提炼增量规则并去重整理。"""
    md_path = SKILLS_DIR / skill_name / "SKILL.md"
    current = md_path.read_text(encoding="utf-8") if md_path.exists() else f"---\nname: {skill_name}\ndescription: 自定义规范\n---\n"
    if not settings.deepseek_api_key:
        return {
            "ok": False,
            "error": "请先在“白名单与配置”中配置 DeepSeek API Key，即可自动从审阅意见提炼更新 Skill",
        }

    prompt = (
        f"以下是出版社当前的 `{skill_name}/SKILL.md` 规范，以及编辑最新上传的一份【真实审阅意见】。\n"
        "请完成：\n"
        "1. 从审阅意见中提炼出具备通用复用价值的新编校规则、词表、译名或政策红线（去掉只针对单本书个案的废话）；\n"
        "2. 与现有 SKILL.md 合并去重，保持结构精简克制（避免冗长堆砌）；\n"
        "3. 调用 submit_skill_update 返回完整更新后的 SKILL.md 内容与改动说明。\n\n"
        f"【现有 SKILL.md】\n{current}\n\n"
        f"【新上传的审阅意见】\n{review_text[:12000]}"
    )
    res, _ = await call_tool_with_usage(
        prompt,
        "submit_skill_update",
        "提交优化合并后的完整 SKILL.md 与改动说明",
        SKILL_UPDATE_SCHEMA,
        system_prompt="你是出版编校规范架构师，擅长将零散审读意见提炼为简洁、低误报、高复用的 SKILL.md 规则。",
    )
    if not isinstance(res, dict) or not res.get("updated_content"):
        return {"ok": False, "error": "模型未返回有效更新内容，请重试"}
    return {"ok": True, "skill_name": skill_name, **res}


async def propose_update_from_feedback(
    skill_name: str,
    manual_edits: list[dict],
    rejected_issues: list[dict],
) -> dict[str, Any]:
    """根据人工修改记录（补漏）与高频点“否”记录（删减误报规则）持续优化 SKILL.md。"""
    md_path = SKILLS_DIR / skill_name / "SKILL.md"
    current = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
    if not settings.deepseek_api_key:
        return {"ok": False, "error": "请先配置 DeepSeek API Key 再执行自动进化优化"}
    if not manual_edits and not rejected_issues:
        return {"ok": False, "error": "暂无足够的人工修改或拒绝记录可供分析"}

    manual_lines = [
        f"- 原「{m['wrong_text']}」→ 改「{m['manual_text'] or m['suggest_text']}」（说明：{m['reason']}）"
        for m in manual_edits[:50]
    ]
    reject_lines = [
        f"- AI 原报「{r['wrong_text']}」→「{r['suggest_text']}」（{r['category']}），被编辑拒绝"
        for r in rejected_issues[:50]
    ]
    prompt = (
        f"请结合编辑的真实操作反馈，持续优化和精简 `{skill_name}/SKILL.md`：\n"
        "1. 观察【编辑人工修改记录】：找出 AI 漏掉且具共性的规律，增补到 SKILL.md；\n"
        "2. 观察【被编辑拒绝的 AI 误报】：如果现有规则过于死板导致误报，请删减或补充豁免语境；\n"
        "3. 保持 Markdown 精炼整洁，调用 submit_skill_update 返回完整更新稿。\n\n"
        f"【现有 SKILL.md】\n{current}\n\n"
        f"【编辑人工修改记录（共 {len(manual_lines)} 条）】\n" + ("\n".join(manual_lines) or "无") + "\n\n"
        f"【被编辑拒绝的误报记录（共 {len(reject_lines)} 条）】\n" + ("\n".join(reject_lines) or "无")
    )
    res, _ = await call_tool_with_usage(
        prompt,
        "submit_skill_update",
        "提交根据人工反馈优化后的完整 SKILL.md",
        SKILL_UPDATE_SCHEMA,
        system_prompt="你是出版编校规范架构师，负责基于编辑真实修改和拒改反馈迭代优化 SKILL.md。",
    )
    if not isinstance(res, dict) or not res.get("updated_content"):
        return {"ok": False, "error": "模型未返回有效优化建议，请重试"}
    return {"ok": True, "skill_name": skill_name, **res}


async def propose_update_from_chat(
    skill_name: str,
    instruction: str,
    draft_content: str = "",
) -> dict[str, Any]:
    """通过自然语言与大模型对话来增删改 SKILL.md，编辑无需手工编辑 Markdown。"""
    md_path = SKILLS_DIR / skill_name / "SKILL.md"
    base_content = draft_content.strip() or (
        md_path.read_text(encoding="utf-8")
        if md_path.exists()
        else f"---\nname: {skill_name}\ndescription: 社级编校规范\n---\n"
    )
    if not settings.deepseek_api_key:
        return {"ok": False, "error": "请先在“白名单与配置”中配置 DeepSeek API Key"}

    prompt = (
        f"编辑希望通过自然语言修改 `{skill_name}/SKILL.md` 规范，请严格按其意图精准增删改：\n"
        f"【编辑的要求】\n{instruction}\n\n"
        f"【当前规范内容】\n{base_content}\n\n"
        "请保持规范简洁清晰、保留 YAML frontmatter，并调用 submit_skill_update 返回修改说明与更新后的完整内容。"
    )
    res, _ = await call_tool_with_usage(
        prompt,
        "submit_skill_update",
        "提交按编辑对话要求修改后的完整 SKILL.md 与改动清单",
        SKILL_UPDATE_SCHEMA,
        system_prompt="你是出版编校规范助手，专门根据编辑的自然语言指令精准增删改 SKILL.md，绝不擅自改动未提及的规则。",
    )
    if not isinstance(res, dict) or not res.get("updated_content"):
        return {"ok": False, "error": "模型未返回有效修改结果，请换种说法重试"}
    return {"ok": True, "skill_name": skill_name, **res}
