from __future__ import annotations

import difflib
import html
import re
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.config import settings
from app.llm.deepseek import chat_json
from app.models import IssueDraft, Paragraph
from app.rules.l1_engine import make_fingerprint

# 分类路由官方权威数据源
AUTHORITY_ROUTES: dict[str, dict[str, str]] = {
    "leader_speech": {
        "name": "人民网《习近平系列重要讲话数据库》",
        "domain": "jhsjk.people.cn",
        "search_url": "https://jhsjk.people.cn/result?keywords={q}",
    },
    "policy_doc": {
        "name": "中国政府网政策文件库",
        "domain": "gov.cn",
        "search_url": "https://sousuo.www.gov.cn/sousuo/search.shtml?code=17da70961a7&searchWord={q}",
    },
    "law_statute": {
        "name": "国家法律法规数据库（全国人大）",
        "domain": "flk.npc.gov.cn",
        "search_url": "https://flk.npc.gov.cn/index.html?search={q}",
    },
    "party_history": {
        "name": "共产党员网 / 中央党史和文献研究院",
        "domain": "12371.cn",
        "search_url": "https://www.12371.cn/",
    },
    "agency_date": {
        "name": "中国政府网 / 中国机构编制网",
        "domain": "gov.cn",
        "search_url": "https://www.gov.cn/guowuyuan/zuzhi.htm",
    },
    "macro_stats": {
        "name": "国家统计局",
        "domain": "stats.gov.cn",
        "search_url": "https://www.stats.gov.cn/",
    },
}

OFFICIAL_WHITELIST_DOMAINS = (
    "jhsjk.people.cn",
    "gov.cn",
    "news.cn",
    "xinhuanet.com",
    "people.com.cn",
    "qstheory.cn",
    "flk.npc.gov.cn",
    "npc.gov.cn",
    "12371.cn",
    "dswxyjy.org.cn",
    "stats.gov.cn",
    "scopsr.gov.cn",
)

# L2 无 Key 时也可工作的轻量正则兜底（捕获领导人讲话/政策文件/机构/重要会议）
CLAIM_TRIGGER_PATTERNS = [
    ("leader_speech", re.compile(r"(?:总书记|习近平|主席)[^。；]{0,30}(?:指出|强调|提出|发表|讲话)[^。；]{0,80}")),
    ("policy_doc", re.compile(r"(?:国务院|中共中央|发改委|教育部|财政部|卫健委|科技部)[^。；]{0,25}《[^《》]{4,40}》")),
    ("law_statute", re.compile(r"《中华人民共和国[^《》]{2,30}》")),
    ("party_history", re.compile(r"(?:党的)?(?:十[七八九]|二十)[届大][^。；]{0,20}(?:全会|报告|公报)")),
]


@dataclass
class ExtractedClaim:
    para_idx: int
    page: int
    line_label: str
    claim_type: str
    raw_text: str
    decontextualized: str
    is_direct_quote: bool
    query: str


def build_char_diff_html(draft_text: str, official_text: str) -> str:
    """生成稿件原文与官方原文的逐字红绿 Diff HTML。"""
    sm = difflib.SequenceMatcher(None, draft_text, official_text)
    out: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        a = html.escape(draft_text[i1:i2])
        b = html.escape(official_text[j1:j2])
        if tag == "equal":
            out.append(a)
        elif tag == "delete":
            out.append(f'<del class="diff-del">{a}</del>')
        elif tag == "insert":
            out.append(f'<ins class="diff-ins">{b}</ins>')
        elif tag == "replace":
            out.append(f'<del class="diff-del">{a}</del><ins class="diff-ins">{b}</ins>')
    return "".join(out)


async def extract_claims_l2(paragraphs: list[Paragraph]) -> list[ExtractedClaim]:
    """L2 阶段：抽取涉及领导人讲话、政策文件、时间点、机构名称的声明并做去语境化与去重。"""
    claims: list[ExtractedClaim] = []
    seen_queries: set[str] = set()

    # 优先使用 deepseek-flash 做去语境化抽取
    if settings.deepseek_api_key:
        block_text = "\n".join(f"[{p.idx}] {p.text}" for p in paragraphs)
        prompt = (
            "请从下列书稿段落中抽取所有提及“领导人讲话/引文、党政政策文件/法律条文、重要会议时间点、中央/国家机构名称”的片段。\n"
            "要求：\n"
            "1. 结合上下文做“去语境化补全”（把“他”“该会议”“次年”补全为明确主体与年份）。\n"
            "2. claim_type 只能取：leader_speech / policy_doc / law_statute / party_history / agency_date / macro_stats。\n"
            "3. 输出 JSON：{\"claims\": [{\"para_idx\": 0, \"claim_type\": \"...\", \"raw_text\": \"原句片段\", "
            "\"decontextualized\": \"补全后的完整声明\", \"is_direct_quote\": true, \"query\": \"用于官方库检索的精准关键词\"}]}\n\n"
            f"{block_text}"
        )
        res = await chat_json(prompt, model=settings.deepseek_model)
        if isinstance(res, dict):
            para_map = {p.idx: p for p in paragraphs}
            for c in res.get("claims", []):
                p = para_map.get(c.get("para_idx"))
                q = (c.get("query") or c.get("raw_text") or "").strip()
                if not p or not q or q in seen_queries:
                    continue
                seen_queries.add(q)
                claims.append(
                    ExtractedClaim(
                        para_idx=p.idx,
                        page=p.page,
                        line_label=p.line_label,
                        claim_type=c.get("claim_type", "policy_doc"),
                        raw_text=c.get("raw_text", "")[:160],
                        decontextualized=c.get("decontextualized", q),
                        is_direct_quote=bool(c.get("is_direct_quote", "“" in c.get("raw_text", ""))),
                        query=q[:80],
                    )
                )
            return claims

    # 无 API Key 时走轻量正则抽取兜底
    for p in paragraphs:
        for ctype, pat in CLAIM_TRIGGER_PATTERNS:
            for m in pat.finditer(p.text):
                raw = m.group(0).strip()
                if raw in seen_queries:
                    continue
                seen_queries.add(raw)
                claims.append(
                    ExtractedClaim(
                        para_idx=p.idx,
                        page=p.page,
                        line_label=p.line_label,
                        claim_type=ctype,
                        raw_text=raw,
                        decontextualized=raw,
                        is_direct_quote=("“" in raw and "”" in raw),
                        query=re.sub(r"[“”《》]", "", raw)[:40],
                    )
                )
    return claims


async def search_official_source(claim: ExtractedClaim) -> dict[str, str]:
    """按声明类型路由至官方权威数据库或可插拔权威白名单搜索 API。"""
    route = AUTHORITY_ROUTES.get(claim.claim_type, AUTHORITY_ROUTES["policy_doc"])
    fallback_url = route["search_url"].format(q=quote(claim.query))

    # 1. 若配置了博查或 Tavily 搜索 API，限定权威白名单域精准检索
    if settings.search_provider == "bocha" and settings.search_api_key:
        hit = await _search_bocha(claim.query, route["domain"])
        if hit:
            return {"route_source": route["name"], **hit}
    elif settings.search_provider == "tavily" and settings.search_api_key:
        hit = await _search_tavily(claim.query, route["domain"])
        if hit:
            return {"route_source": route["name"], **hit}

    # 2. 尝试直查人民网讲话数据库公开接口（仅 leader_speech）
    if claim.claim_type == "leader_speech":
        hit = await _query_jhsjk(claim.query)
        if hit:
            return {"route_source": route["name"], **hit}

    return {
        "route_source": route["name"],
        "url": fallback_url,
        "title": f"请点击前往 {route['name']} 核验原话",
        "excerpt": "",
    }


async def _query_jhsjk(query: str) -> dict[str, str] | None:
    """直连人民网《习近平系列重要讲话数据库》检索入口（容错超时，不阻塞流水线）。"""
    api_url = f"https://jhsjk.people.cn/testnew/result?keywords={quote(query)}&page=1&size=3"
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(api_url, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200:
                return None
            data = resp.json()
            items = data.get("list") or []
            if not items:
                return None
            top = items[0]
            aid = top.get("article_id", "")
            return {
                "url": f"https://jhsjk.people.cn/article/{aid}" if aid else "https://jhsjk.people.cn/",
                "title": re.sub(r"<[^>]+>", "", top.get("title", "习近平系列重要讲话数据库")),
                "excerpt": re.sub(r"<[^>]+>", "", top.get("content", ""))[:260],
            }
    except Exception:
        return None


async def _search_bocha(query: str, prefer_domain: str) -> dict[str, str] | None:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.bochaai.com/v1/web-search",
                headers={"Authorization": f"Bearer {settings.search_api_key}"},
                json={"query": f"{query} site:{prefer_domain}", "count": 3},
            )
            resp.raise_for_status()
            pages = resp.json().get("data", {}).get("webPages", {}).get("value", [])
            for p in pages:
                url = p.get("url", "")
                if any(d in url for d in OFFICIAL_WHITELIST_DOMAINS):
                    return {"url": url, "title": p.get("name", ""), "excerpt": p.get("snippet", "")[:260]}
    except Exception:
        return None
    return None


async def _search_tavily(query: str, prefer_domain: str) -> dict[str, str] | None:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.search_api_key,
                    "query": query,
                    "include_domains": [prefer_domain, *OFFICIAL_WHITELIST_DOMAINS[:6]],
                    "max_results": 3,
                },
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if results:
                r = results[0]
                return {"url": r.get("url", ""), "title": r.get("title", ""), "excerpt": r.get("content", "")[:260]}
    except Exception:
        return None
    return None


async def verify_claim_l3(
    claim: ExtractedClaim,
    para: Paragraph,
    ignored_fps: set[str],
    whitelist_terms: set[str],
) -> tuple[IssueDraft | None, dict]:
    """L3 权威核验裁决：返回 (可选 IssueDraft, 必存的溯源证据记录)。"""
    evidence = await search_official_source(claim)
    excerpt = evidence.get("excerpt", "")
    verdict = "unverified_manual_check"
    issue: IssueDraft | None = None

    if excerpt and settings.deepseek_api_key:
        prompt = (
            "请严格比对【稿件原句】与【官方权威原文】是否完全一致。\n"
            f"【稿件原句】{claim.raw_text}\n"
            f"【是否直接引号】{claim.is_direct_quote}\n"
            f"【官方权威原文】{excerpt}\n"
            "输出 JSON：{\"consistent\": true/false, \"severity\": \"high\"或\"review\", "
            "\"wrong_text\": \"稿件中有出入的精确子串\", \"suggest_text\": \"官方一致表述\", \"reason\": \"简明依据\"}"
        )
        res = await chat_json(prompt, model=settings.deepseek_pro_model)
        if isinstance(res, dict):
            if res.get("consistent"):
                verdict = "consistent"
            else:
                verdict = "mismatch"
                wrong = (res.get("wrong_text") or claim.raw_text).strip()
                suggest = (res.get("suggest_text") or wrong).strip()
                if wrong not in whitelist_terms:
                    pos = para.text.find(wrong)
                    fp = make_fingerprint(para.text, max(0, pos), max(0, pos) + len(wrong), wrong)
                    if fp not in ignored_fps:
                        sev = "high" if claim.is_direct_quote else "review"
                        issue = IssueDraft(
                            para_idx=para.idx,
                            page=para.page,
                            line_label=para.line_label,
                            category="权威在线核验",
                            severity=res.get("severity", sev),
                            wrong_text=wrong,
                            suggest_text=suggest,
                            reason=res.get("reason", "与官方权威发布原文存在出入，请对照核查"),
                            stage="L3",
                            source_url=evidence["url"],
                            source_title=evidence["title"],
                            source_excerpt=excerpt,
                            diff_html=build_char_diff_html(wrong, suggest),
                            context_fp=fp,
                        )
    else:
        # 未检索到官方全文切片时，绝不编造，标黄提醒编辑一键直达官方库复核
        pos = para.text.find(claim.raw_text)
        fp = make_fingerprint(para.text, max(0, pos), max(0, pos) + len(claim.raw_text), claim.raw_text)
        if claim.raw_text not in whitelist_terms and fp not in ignored_fps:
            issue = IssueDraft(
                para_idx=para.idx,
                page=para.page,
                line_label=para.line_label,
                category="权威在线核验",
                severity="review",
                wrong_text=claim.raw_text,
                suggest_text=claim.raw_text,
                reason=f"涉及权威表述，已定位至【{evidence['route_source']}】，请点击链接对照官方原文复核",
                stage="L3",
                source_url=evidence["url"],
                source_title=evidence["title"],
                source_excerpt=excerpt or "（权威库未返回全文摘要，已提供官方直查入口）",
                diff_html=build_char_diff_html(claim.raw_text, claim.raw_text),
                context_fp=fp,
            )

    provenance = {
        "claim_type": claim.claim_type,
        "claim_text": claim.raw_text,
        "decontextualized": claim.decontextualized,
        "route_source": evidence["route_source"],
        "source_url": evidence["url"],
        "source_title": evidence["title"],
        "official_excerpt": excerpt,
        "verdict": verdict,
    }
    return issue, provenance
