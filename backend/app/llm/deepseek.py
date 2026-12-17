from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import KNOWLEDGE_DIR, settings


def _load_static_prefix() -> str:
    """固定系统提示词前缀，最大化命中 DeepSeek V4 上下文缓存（1/50 价格）。"""
    redlines = json.loads((KNOWLEDGE_DIR / "ideology_redlines.json").read_text(encoding="utf-8"))
    cases = json.loads((KNOWLEDGE_DIR / "review_cases.json").read_text(encoding="utf-8"))
    redline_text = "\n".join(f"{r['id']}. {r['name']}：{r['desc']}" for r in redlines["press_ten_redlines"])
    extra_text = "\n".join(f"- {x}" for x in redlines["extra_policy_checks"])
    case_text = "\n".join(f"- [{c['type']}] 误：{c['wrong']} → 正：{c['right']}（{c['reason']}）" for c in cases)

    return (
        "你是资深出版社高级审读与编校专家，负责学术专著和科普图书的四维精校。"
        "坚持“可改可不改的坚决不改”，严禁越界重写作者文风。\n\n"
        "【社级十条导向性红线】\n"
        f"{redline_text}\n\n"
        "【附加政策与引进版红线】\n"
        f"{extra_text}\n\n"
        "【本社历史审读示范案例】\n"
        f"{case_text}\n\n"
        "严格输出合法 JSON，不要附加任何解释性文字。"
    )


CACHED_SYSTEM_PREFIX = _load_static_prefix()


async def chat_json(
    user_prompt: str,
    *,
    model: str | None = None,
    system_prompt: str = CACHED_SYSTEM_PREFIX,
    timeout: float = 90.0,
) -> Any:
    """调用 DeepSeek V4 OpenAI 兼容接口并解析 JSON。未配置 Key 时返回 None。"""
    if not settings.deepseek_api_key:
        return None

    url = f"{settings.deepseek_base_url}/v1/chat/completions"
    payload = {
        "model": model or settings.deepseek_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

    return _parse_json_loose(content)


def _parse_json_loose(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    return json.loads(text)
