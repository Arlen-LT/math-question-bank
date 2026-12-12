"""Regression for the 试听讲义 (handout) paper template."""

import io
import re
import shutil
import subprocess
from pathlib import Path

from docx import Document

from mathbank.paper_helper import build_latex_document
from mathbank.question_types import lecture_section_of_type
from mathbank.word_export_helper import build_word_document
from mathbank.handout_notes import handout_note_items, parse_handout_notes_response
from mathbank.prompts import build_handout_notes_prompts


def question(qid, kind, score=5):
    return {
        "question": {
            "id": qid,
            "question_type": kind,
            "content": f"STEM{qid} 求下式的值。",
            "answer_markdown": f"ANSWER{qid} 演算结果。",
        },
        "score": score,
    }


def test_lecture_section_mapping():
    assert lecture_section_of_type("detailed_answer") == "example"
    assert lecture_section_of_type("single_choice") == "basic"
    assert lecture_section_of_type("multi_choice") == "basic"
    assert lecture_section_of_type("fill_in_blank") == "basic"
    assert lecture_section_of_type("proof") == "consolidation"
    assert lecture_section_of_type("历史题型") == "consolidation"


def test_handout_latex_cover_sections_and_answer_key():
    data = [
        question(1, "detailed_answer"),
        question(2, "single_choice"),
        question(3, "fill_in_blank"),
        question(4, "proof"),
    ]
    tex = build_latex_document(
        "曹杨校区",
        "一元二次方程",
        "handout",
        data,
        include_answers=True,
        question_types=[{"value": "proof", "label": "证明题"}],
    )
    assert "试\\hspace{0.6em}听\\hspace{0.6em}讲\\hspace{0.6em}义" in tex
    for section in ("知识要点", "例题讲解", "方法小结", "基础练习", "巩固练习", "参考答案"):
        assert tex.count(rf"\mathbanklecturesection{{{section}}}") >= 1
    # 例题讲解不内嵌解析；含答案时全部题目进入文末参考答案。
    assert "\\begin{solution}" not in tex
    assert "参考答案" in tex
    assert r"\textbf{1}" in tex and "ANSWER1" in tex
    assert r"\textbf{2}" in tex
    assert "ANSWER2" in tex
    # 每个可放题的小节独立从 1 重新编号。
    assert tex.count(r"\int_gset:Nn \g__examzh_question_index_int {1}") == 3
    # No per-question answer space is injected into a handout.
    assert "\\mathbanksolutionspace" in tex


def test_handout_word_export_uses_lecture_sections():
    data = [
        question(1, "detailed_answer"),
        question(2, "single_choice"),
        question(3, "fill_in_blank"),
    ]
    docx, diagnostics = build_word_document("曹杨校区", "一元二次方程", "handout", data)
    text = "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)
    for section in ("知识要点", "例题讲解", "方法小结", "基础练习", "巩固练习"):
        assert f"【{section}】" in text
    assert "试  听  讲  义" in text
    assert diagnostics["failed_formulas"] == 0
    assert [int(n) for n in re.findall(r"^(\d+)\. STEM", text, re.M)] == [1, 2, 3]


def test_frontend_handout_mapping_matches_backend():
    source = (Path(__file__).resolve().parents[1] / "static/js/paper.js").read_text()
    start = source.index("    function isWrittenQuestionType(")
    end = source.index("    function getDifficultyBadge(", start)
    script = "const window = {systemMetadata: {question_types: []}};\n" + source[start:end]
    script += """
const types = ['single_choice','multi_choice','fill_in_blank','detailed_answer','proof','历史题型'];
const result = {};
types.forEach(type => { result[type] = handoutSectionKeyForType(type); });
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        [shutil.which("node"), "-e", script], capture_output=True, text=True, timeout=10
    )
    assert completed.returncode == 0, completed.stderr
    import json

    frontend = json.loads(completed.stdout.strip())
    for q_type, expected in {
        "detailed_answer": "example",
        "single_choice": "basic",
        "multi_choice": "basic",
        "fill_in_blank": "basic",
        "proof": "consolidation",
        "历史题型": "consolidation",
    }.items():
        assert frontend[q_type] == lecture_section_of_type(q_type) == expected


def test_frontend_measured_page_footer_uses_paper_meta_without_throw():
    source = (Path(__file__).resolve().parents[1] / "static/js/paper.js").read_text()
    start = source.index("    function updateMeasuredA4Page(")
    end = source.index("    function getA4PageHeightLimits(", start)
    footer_start = source.index("    function getPaperPageFooterText(")
    footer_end = source.index("    function getHandoutNotes(", footer_start)
    script = (
        "const window = {PaperStore: {meta: {paper_type: 'handout'}}};\n"
        + source[footer_start:footer_end]
        + source[start:end]
    )
    script += """
const footer = {textContent: ''};
const page = {
    classList: {toggle: () => {}},
    dataset: {},
    querySelector: selector => selector === '.paper-page-footer' ? footer : null,
    insertBefore: () => {},
};
updateMeasuredA4Page(page, 1, 2, 100, [{height: 10, bottomLeading: 0}]);
if (!footer.textContent.includes('G-force')) throw new Error('footer text: ' + footer.textContent);
"""
    completed = subprocess.run(
        [shutil.which("node"), "-e", script], capture_output=True, text=True, timeout=10
    )
    assert completed.returncode == 0, completed.stderr


def test_frontend_handout_reorders_within_lecture_sections():
    import json

    source = (Path(__file__).resolve().parents[1] / "static/js/paper.js").read_text()
    helpers_start = source.index("    function isWrittenQuestionType(")
    helpers_end = source.index("    function getDifficultyBadge(", helpers_start)
    reorder_start = source.index("    function reorderItemsWithinType(")
    reorder_end = source.index("    // Move Question Order within same question type", reorder_start)
    script = (
        "const window = {systemMetadata: {question_types: []}, PaperStore: {meta: {paper_type: 'handout'}, "
        "questionsMap: {1: {question_type: 'detailed_answer'}, 2: {question_type: 'single_choice'}, "
        "3: {question_type: 'fill_in_blank'}, 4: {question_type: 'proof'}}}};\n"
        + source[helpers_start:helpers_end]
        + source[reorder_start:reorder_end]
    )
    script += """
const cart = [{id: 1}, {id: 2}, {id: 3}, {id: 4}];
const moved = reorderItemsWithinType(cart, 'basic', 0, 1).map(item => item.id);
const outside = reorderItemsWithinType(cart, 'example', 0, 1).map(item => item.id);
process.stdout.write(JSON.stringify({moved, outside}));
"""
    completed = subprocess.run(
        [shutil.which("node"), "-e", script], capture_output=True, text=True, timeout=10
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip())
    # single_choice(2) and fill_in_blank(3) share 基础练习 and swap inside it.
    assert result["moved"] == [1, 3, 2, 4]
    # 例题讲解 only contains detailed_answer(1); nothing else can move into it.
    assert result["outside"] == [1, 2, 3, 4]


def test_frontend_handout_numbers_restart_per_section():
    import json

    source = (Path(__file__).resolve().parents[1] / "static/js/paper.js").read_text()
    helpers_start = source.index("    function isWrittenQuestionType(")
    helpers_end = source.index("    function getDifficultyBadge(", helpers_start)
    sections_start = source.index("    function getNumberedPaperSections(")
    sections_end = source.index("    function generateA4PaperPagesHtml(", sections_start)
    script = (
        "const window = {systemMetadata: {question_types: []}, "
        "PaperStore: {meta: {paper_type: 'handout', handout_placements: {}}}};\n"
        + source[helpers_start:helpers_end]
        + source[sections_start:sections_end]
    )
    script += """
const questions = {
    1: {content: 'a', question_type: 'detailed_answer'},
    2: {content: 'b', question_type: 'single_choice'},
    3: {content: 'c', question_type: 'fill_in_blank'},
    4: {content: 'd', question_type: 'proof'}
};
const cart = [{id: 1}, {id: 2}, {id: 3}, {id: 4}];
const result = getNumberedPaperSections(cart, {paper_type: 'handout'}, item => questions[item.id])
    .map(section => ({type: section.type, numbers: section.items.map(item => item.questionNumber)}));
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        [shutil.which("node"), "-e", script], capture_output=True, text=True, timeout=10
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip())
    assert result == [
        {"type": "knowledge", "numbers": []},
        {"type": "example", "numbers": [1]},
        {"type": "summary", "numbers": []},
        {"type": "basic", "numbers": [1, 2]},
        {"type": "consolidation", "numbers": [1]},
    ]


def test_handout_notes_parse_and_prompt_build():
    body = {
        "choices": [{"finish_reason": "stop", "message": {
            "content": '{"knowledge": "本节要点：$x^2$。", "summary": "方法：换元法。"}'
        }}]
    }
    notes = parse_handout_notes_response(body)
    assert notes == {"knowledge": "本节要点：$x^2$。", "summary": "方法：换元法。"}

    items = handout_note_items([question(1, "single_choice"), question(2, "detailed_answer")])
    assert [item["id"] for item in items] == [1, 2]
    system_prompt, user_content = build_handout_notes_prompts("曹杨校区", "一元二次方程", items)
    assert "知识要点" in system_prompt and "一元二次方程" in user_content
    assert "STEM1" in user_content and "STEM2" in user_content


def test_handout_latex_and_word_render_notes():
    notes = {"knowledge": "本节要点 $x^2$ 与 $\\sqrt{x}$。", "summary": "换元法与配方法。"}
    data = [question(1, "single_choice")]
    tex = build_latex_document("曹杨校区", "一元二次方程", "handout", data, handout_notes=notes)
    assert "本节要点" in tex
    assert "换元法与配方法" in tex
    assert "\\mathbanklecturesection{知识要点}\n本节要点" in tex
    assert "\\mathbanklecturesection{方法小结}\n换元法与配方法" in tex

    docx, _ = build_word_document("曹杨校区", "一元二次方程", "handout", data, handout_notes=notes)
    text = "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)
    assert "本节要点" in text and "换元法与配方法" in text


def test_handout_notes_endpoint(client, db_session, monkeypatch):
    import main
    from mathbank.database import Question

    q = Question(content="STEM $x^2=1$", question_type="single_choice", difficulty="easy")
    db_session.add(q)
    db_session.commit()

    class FakeProvider:
        provider_code = "deepseek"
        provider_label = "测试"
        model_name = "deepseek-flash"
        api_key = "key"
        api_base = "https://api.deepseek.com"
        reasoning_effort = None

    seen = []

    class FakeResponse:
        def json(self):
            return {
                "choices": [{
                    "finish_reason": "stop",
                    "message": {"content": '{"knowledge": "AI知识要点", "summary": "AI方法小结"}'},
                }]
            }

    def fake_post(provider, payload, **kwargs):
        seen.append(payload)
        return FakeResponse()

    monkeypatch.setattr(main, "resolve_text_provider", lambda model: FakeProvider())
    monkeypatch.setattr(main, "post_chat_completion", fake_post)

    response = client.post(
        "/api/paper/ai-handout-notes",
        headers={"X-Local-Token": main.LOCAL_TOKEN},
        json={
            "title": "曹杨校区",
            "subtitle": "一元二次方程",
            "questions": [{"id": q.id, "score": 5}],
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["knowledge"] == "AI知识要点"
    assert data["summary"] == "AI方法小结"
    assert seen


def test_handout_placements_override_sections_in_latex_and_word():
    data = [question(1, "single_choice"), question(2, "fill_in_blank")]
    placements = {"1": "consolidation"}
    tex = build_latex_document(
        "曹杨校区", "一元二次方程", "handout", data, handout_placements=placements
    )
    basic_at = tex.index(r"\mathbanklecturesection{基础练习}")
    consolidation_at = tex.index(r"\mathbanklecturesection{巩固练习}")
    assert basic_at < tex.index("STEM2") < consolidation_at < tex.index("STEM1")

    docx, _ = build_word_document(
        "曹杨校区", "一元二次方程", "handout", data, handout_placements=placements
    )
    text = "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)
    assert text.index("【基础练习】") < text.index("STEM2") < text.index("【巩固练习】") < text.index("STEM1")


def test_handout_fields_render_on_cover_and_word():
    fields = {"campus": "徐汇校区", "title": "授课讲义",
              "teacher": "王老师", "head_teacher": "李老师", "time": "周六 14:00"}
    tex = build_latex_document(
        "函数主标题", "导数副标题", "handout", [question(1, "single_choice")],
        handout_fields=fields,
    )
    assert "授\\hspace{0.6em}课\\hspace{0.6em}讲\\hspace{0.6em}义" in tex
    assert "王老师" in tex and "李老师" in tex and "周六 14:00" in tex
    assert "徐汇校区" in tex
    # 主标题与副标题不再出现在封面，而是排在封面之后的第一页正中。
    cover_end = tex.index("\\null\\newpage")
    assert tex.index("函数主标题", cover_end) > cover_end
    assert tex.index("导数副标题", cover_end) > cover_end

    docx, _ = build_word_document(
        "函数主标题", "导数副标题", "handout", [question(1, "single_choice")],
        handout_fields=fields,
    )
    text = "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)
    assert "任课老师：王老师" in text
    assert "班主任：李老师" in text
    assert "时间：周六 14:00" in text
    assert "函数主标题" in text and "导数副标题" in text and "徐汇校区" in text


def test_handout_written_questions_keep_solution_space():
    item = {"question": {
        "id": 1, "question_type": "detailed_answer", "content": "求值。", "answer_markdown": "1",
    }, "score": 5, "solution_space": "7.0"}
    tex = build_latex_document("曹杨校区", "", "handout", [item], include_answers=False)
    assert "\\mathbanksolutionspace{7.0cm}" in tex
