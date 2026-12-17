from __future__ import annotations

import json
import re
import time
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


async def chat_json_with_usage(
    user_prompt: str,
    *,
    model: str | None = None,
    system_prompt: str = CACHED_SYSTEM_PREFIX,
    timeout: float = 120.0,
) -> tuple[Any, dict[str, int]]:
    """调用 DeepSeek OpenAI 兼容接口，返回 (解析后的JSON, usage字典)。未配置 Key 返回 (None, {})。"""
    if not settings.deepseek_api_key:
        return None, {}

    base = settings.deepseek_base_url.rstrip("/")
    url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
    target_model = model or settings.deepseek_model
    payload: dict[str, Any] = {
        "model": target_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    # 仅非思考/常规模型加 response_format，避免部分端点在默认思考模式下 400 报错
    if "reasoner" not in target_model:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code == 400 and "response_format" in payload:
            # 某些兼容端点/思考模式不支持 response_format，自动降级重发一次
            payload.pop("response_format", None)
            resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"DeepSeek API HTTP {resp.status_code}: {resp.text[:300]}")
        body = resp.json()

    content = body["choices"][0]["message"].get("content") or ""
    usage = body.get("usage") or {}
    return _parse_json_loose(content), {
        "total_tokens": int(usage.get("total_tokens", 0)),
        "prompt_tokens": int(usage.get("prompt_tokens", 0)),
        "completion_tokens": int(usage.get("completion_tokens", 0)),
    }


async def chat_json(
    user_prompt: str,
    *,
    model: str | None = None,
    system_prompt: str = CACHED_SYSTEM_PREFIX,
    timeout: float = 120.0,
) -> Any:
    data, _ = await chat_json_with_usage(
        user_prompt, model=model, system_prompt=system_prompt, timeout=timeout
    )
    return data


async def test_api_connection() -> dict[str, Any]:
    """发一条极短测试请求，2秒确认 API Key、Base URL 与模型 ID 是否可用。"""
    if not settings.deepseek_api_key:
        return {"ok": False, "error": "尚未填写 DeepSeek API Key"}
    t0 = time.perf_counter()
    try:
        data, usage = await chat_json_with_usage(
            '请直接返回 JSON：{"pong": true}',
            system_prompt="只返回合法 JSON。",
            timeout=25.0,
        )
        ms = round((time.perf_counter() - t0) * 1000)
        return {
            "ok": True,
            "model": settings.deepseek_model,
            "latency_ms": ms,
            "usage": usage,
            "reply": data,
        }
    except Exception as e:
        return {"ok": False, "model": settings.deepseek_model, "error": str(e)}


def _parse_json_loose(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    # 兜底提取最外层 JSON 对象
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        text = m.group(0)
    return json.loads(text)
