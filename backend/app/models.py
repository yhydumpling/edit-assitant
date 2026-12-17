from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Paragraph:
    idx: int
    page: int
    line_no: int
    rev_line_no: int
    line_label: str
    text: str
    para_hash: str
    bbox: list[float] | None = None


@dataclass
class IssueDraft:
    para_idx: int
    page: int
    line_label: str
    category: str
    severity: str  # "high" | "review"
    wrong_text: str
    suggest_text: str
    reason: str
    stage: str = "L1"
    source_url: str = ""
    source_title: str = ""
    source_excerpt: str = ""
    diff_html: str = ""
    context_fp: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
