"""Bounded inputs and locally checked output for AI-generated handout notes."""
from __future__ import annotations

import re

from .ai_json import parse_ai_json
from .pdf_vision_request import completion_content
from .source_comments import strip_source_attribution_comment


MAX_HANDOUT_ITEM_CHARS = 3000
MAX_HANDOUT_TEXT_CHARS = 60000
MAX_HANDOUT_NOTE_CHARS = 12000
MAX_HANDOUT_RESPONSE_CHARS = 40000


def _excerpt(value: str, budget: int) -> tuple[str, bool]:
    text = str(value or "")
    if len(text) <= budget:
        return text, False
    half = (budget - 22) // 2
    return text[:half] + "\n[中间内容未提供]\n" + text[-half:], True


def handout_note_items(questions_data: list[dict]) -> list[dict]:
    """Freeze a bounded, per-question view for the model without rewriting stems."""
    budget = min(MAX_HANDOUT_ITEM_CHARS, max(900, 36000 // max(1, len(questions_data))))
    items = []
    remaining = MAX_HANDOUT_TEXT_CHARS
    for entry in questions_data:
        question = entry.get("question", {})
        if not isinstance(question, dict):
            continue
        content = strip_source_attribution_comment(str(question.get("content") or ""))
        if not content.strip():
            continue
        if len(content) > remaining:
            continue
        remaining -= len(content)
        stem, truncated = _excerpt(content, budget)
        items.append({
            "id": question.get("id"),
            "question_type": question.get("question_type", "single_choice"),
            "difficulty": question.get("difficulty", ""),
            "score": entry.get("score", 5),
            "chapter_hint": str(question.get("category_chapter") or "")[:120],
            "knowledge_hint": str(question.get("category_knowledge") or "")[:120],
            "stem": stem,
            "stem_truncated": truncated,
        })
    return items


def parse_handout_notes_response(body: dict) -> dict[str, str]:
    """Return {knowledge, summary} only when both fields are present and bounded."""
    raw = completion_content(
        body, "讲义要点", max_chars=MAX_HANDOUT_RESPONSE_CHARS,
    )
    parsed = parse_ai_json(raw)
    if not isinstance(parsed, dict):
        raise ValueError("讲义要点未返回有效 JSON 对象。")
    knowledge = parsed.get("knowledge")
    summary = parsed.get("summary")
    if not isinstance(knowledge, str) or not knowledge.strip():
        raise ValueError("讲义要点未返回知识要点。")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("讲义要点未返回方法小结。")

    def clip(value: str) -> str:
        value = re.sub(r"```[a-zA-Z]*\n?|```", "", value)
        return value.strip()[:MAX_HANDOUT_NOTE_CHARS]

    return {"knowledge": clip(knowledge), "summary": clip(summary)}
