from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from app.config import SKILLS_DIR, is_offpeak_beijing, settings


def estimate_cost_rmb(model: str, usage: dict[str, Any]) -> float:
    """按 DeepSeek V4 官方峰谷 + 缓存命中单价估算人民币花费。"""
    offpeak = 0.5 if is_offpeak_beijing() else 1.0
    is_pro = "pro" in (model or "").lower()
    in_miss_rate = (9.0 if is_pro else 2.0) * offpeak
    in_hit_rate = (0.30 if is_pro else 0.04) * offpeak
    out_rate = (27.0 if is_pro else 8.0) * offpeak

    hit = int(usage.get("prompt_cache_hit_tokens", 0))
    miss = int(usage.get("prompt_cache_miss_tokens", 0))
    if hit == 0 and miss == 0:
        miss = int(usage.get("prompt_tokens", 0))
    comp = int(usage.get("completion_tokens", 0))
    cost = (miss * in_miss_rate + hit * in_hit_rate + comp * out_rate) / 1_000_000
    return round(cost, 4)


def load_skills_prompt() -> str:
    """加载 skills/*/SKILL.md 作为固定缓存前缀（与 dsh 规范兼容，改 Markdown 即生效）。"""
    parts = [
        "你是资深出版社高级审读与编校专家。请严格依据下方社级 Skills 规范执行审校与核验，"
        "严守“可改可不改的坚决不改”，严禁输出原文与建议完全相同的无效修改。\n"
    ]
    if SKILLS_DIR.exists():
        for md in sorted(SKILLS_DIR.glob("*/SKILL.md")):
            text = md.read_text(encoding="utf-8").strip()
            # 去掉 YAML frontmatter，保留正文规范
            text = re.sub(r"^---\s*\n[\s\S]*?\n---\s*\n?", "", text)
            parts.append(f"\n---\n{text}\n")
    return "\n".join(parts)


def _api_url() -> str:
    base = settings.deepseek_base_url.rstrip("/")
    return f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"


async def call_tool_with_usage(
    user_prompt: str,
    tool_name: str,
    tool_description: str,
    parameters_schema: dict[str, Any],
    *,
    model: str | None = None,
    system_prompt: str | None = None,
    timeout: float = 120.0,
) -> tuple[dict[str, Any] | None, dict[str, int]]:
    """
    通过原生 Function/Tool Calling 获取强结构化 JSON（彻底避免原文含双引号导致的 JSON 解析报错）。
    若遇到不支持 tool_choice 的中转接口，自动降级为普通对话 + 容错 JSON 解析。
    """
    if not settings.deepseek_api_key:
        return None, {}

    sys_prompt = system_prompt if system_prompt is not None else load_skills_prompt()
    target_model = model or settings.deepseek_model
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": target_model,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": tool_description,
                    "parameters": parameters_schema,
                },
            }
        ],
        "tool_choice": {"type": "function", "function": {"name": tool_name}},
    }
    if settings.fast_no_thinking and "flash" in target_model:
        payload["thinking"] = {"type": "disabled"}

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(_api_url(), json=payload, headers=headers)
        if resp.status_code == 400 and "thinking" in payload:
            # 某些兼容端点不识别 thinking 参数，自动去掉重试
            payload.pop("thinking", None)
            resp = await client.post(_api_url(), json=payload, headers=headers)
        if resp.status_code == 400:
            # 兼容不支持强制 tool_choice 的第三方端点：降级为纯文本 JSON
            return await chat_json_with_usage(
                user_prompt + "\n\n请仅输出严格合法的单个 JSON 对象，字符串内的英文双引号必须转义为 \\\"。",
                model=target_model,
                system_prompt=sys_prompt,
                timeout=timeout,
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"DeepSeek API HTTP {resp.status_code}: {resp.text[:300]}")
        body = resp.json()

    usage_raw = body.get("usage") or {}
    usage = {
        "total_tokens": int(usage_raw.get("total_tokens", 0)),
        "prompt_tokens": int(usage_raw.get("prompt_tokens", 0)),
        "completion_tokens": int(usage_raw.get("completion_tokens", 0)),
        "cost_rmb": estimate_cost_rmb(target_model, usage_raw),
    }
    msg = body["choices"][0]["message"]
    tool_calls = msg.get("tool_calls") or []
    if tool_calls:
        raw_args = tool_calls[0]["function"].get("arguments", "{}")
        return _parse_json_safe(raw_args), usage
    return _parse_json_safe(msg.get("content") or "{}"), usage


async def chat_json_with_usage(
    user_prompt: str,
    *,
    model: str | None = None,
    system_prompt: str | None = None,
    timeout: float = 120.0,
) -> tuple[Any, dict[str, int]]:
    """普通对话 JSON 调用（兼容兜底与填表使用）。"""
    if not settings.deepseek_api_key:
        return None, {}

    sys_prompt = system_prompt if system_prompt is not None else load_skills_prompt()
    target_model = model or settings.deepseek_model
    payload: dict[str, Any] = {
        "model": target_model,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if "reasoner" not in target_model:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(_api_url(), json=payload, headers=headers)
        if resp.status_code == 400 and "response_format" in payload:
            payload.pop("response_format", None)
            resp = await client.post(_api_url(), json=payload, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"DeepSeek API HTTP {resp.status_code}: {resp.text[:300]}")
        body = resp.json()

    content = body["choices"][0]["message"].get("content") or "{}"
    usage_raw = body.get("usage") or {}
    return _parse_json_safe(content), {
        "total_tokens": int(usage_raw.get("total_tokens", 0)),
        "prompt_tokens": int(usage_raw.get("prompt_tokens", 0)),
        "completion_tokens": int(usage_raw.get("completion_tokens", 0)),
    }


async def chat_json(
    user_prompt: str,
    *,
    model: str | None = None,
    system_prompt: str | None = None,
    timeout: float = 120.0,
) -> Any:
    data, _ = await chat_json_with_usage(
        user_prompt, model=model, system_prompt=system_prompt, timeout=timeout
    )
    return data


async def test_api_connection() -> dict[str, Any]:
    """发一条极短 Tool Calling 测试请求，2秒确认 Key、Base URL 与模型均正常。"""
    if not settings.deepseek_api_key:
        return {"ok": False, "error": "尚未填写 DeepSeek API Key"}
    t0 = time.perf_counter()
    try:
        data, usage = await call_tool_with_usage(
            "请调用 ping_reply 返回 ok=true。",
            "ping_reply",
            "返回连通性确认",
            {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
            system_prompt="你只负责调用工具回复。",
            timeout=25.0,
        )
        ms = round((time.perf_counter() - t0) * 1000)
        return {"ok": True, "model": settings.deepseek_model, "latency_ms": ms, "usage": usage, "reply": data}
    except Exception as e:
        return {"ok": False, "model": settings.deepseek_model, "error": str(e)}


def _parse_json_safe(text: str) -> Any:
    """强容错 JSON 解析：处理代码块、中文引号混入、截断尾部或轻度非法转义。"""
    if isinstance(text, (dict, list)):
        return text
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.S)
    m = re.search(r"\{[\s\S]*\}", s)
    if m:
        s = m.group(0)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        # 清理尾逗号与控制字符后再试
        cleaned = re.sub(r",\s*([}\]])", r"\1", s)
        cleaned = re.sub(r"[\x00-\x1f]", " ", cleaned)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # 逐条抢救合法的 JSON 子对象，避免整片失败丢弃结果
            recovered_issues = []
            for obj_m in re.finditer(r"\{[^{}]*\"wrong_text\"[^{}]*\}", cleaned):
                try:
                    recovered_issues.append(json.loads(obj_m.group(0)))
                except Exception:
                    continue
            if recovered_issues:
                return {"issues": recovered_issues, "claims": []}
            return {"issues": [], "claims": []}
