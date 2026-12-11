"""CJK punctuation in math uses a real CJK font, preserving authored text."""
from copy import deepcopy
import os

import pytest

from mathbank.paper_helper import build_latex_document, compile_tex_to_pdf


PUNCTUATION = "，。；：！？、"
CONTENT = (r"正文，。；：！？、（中文）。$x，y。z；a：b！c？d、e$；"
           r"$x_{，}+y^{；}+\frac{a，b}{c：d}$；"
           r"$\left（\frac{x}{y}\right）+\text{（中文，条件）}$；"
           r"$a,b;c:d!e?$；$点_{中文}$；结果\fillin后继续。")
ANSWER = r"\[a，b。c；d：e！f？g、h\]"


def sample():
    return [{"question": {"id": 1, "question_type": "fill_in_blank",
                         "content": CONTENT, "answer_markdown": ANSWER}, "score": 5}]


@pytest.mark.parametrize("paper_type", ["exam", "quiz", "exam_19"])
def test_export_assigns_cjk_math_font_without_rewriting_text(paper_type):
    items = sample()
    original = deepcopy(items)
    tex = build_latex_document("标点验证", "", paper_type, items, include_answers=True,
                               show_secret=False, show_notice=False)
    assert items == original
    assert tex.index(r"\PassOptionsToPackage{CJKmath=true}{xeCJK}") < tex.index(r"\documentclass")
    assert r"$x，y。z；a：b！c？d、e$" in tex
    assert r"$x_{，}+y^{；}+\frac{a，b}{c：d}$" in tex
    assert r"\text{（中文，条件）}" in tex
    assert r"$a,b;c:d!e?$" in tex
    assert ANSWER in tex
    assert r'\Umathcode"FF08=4 0 "0028' in tex
    assert r'\Udelcode"FF09=0 "0029' in tex
    assert r"结果\fillin{}后继续" in tex
    assert r"\tracinglostchars=3" in tex


@pytest.mark.skipif(os.environ.get("MATHBANK_TEST_SYMBOL_NATIVE") != "1",
                    reason="Opt-in native XeLaTeX CJK math glyph validation")
@pytest.mark.parametrize("paper_type", ["exam", "quiz", "exam_19"])
def test_native_pdf_preserves_punctuation_glyphs_styles_and_math_fonts(tmp_path, paper_type):
    import pymupdf

    tex = build_latex_document("标点验证", "", paper_type, sample(), include_answers=True,
                               show_secret=False, show_notice=False)
    pdf, log = compile_tex_to_pdf(tex)
    assert pdf, log[-7000:]
    assert "Missing character" not in log
    (tmp_path / f"{paper_type}.pdf").write_bytes(pdf)
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        spans = [span for page in document for block in page.get_text("dict")["blocks"]
                 for line in block.get("lines", []) for span in line["spans"]]
        text = "".join(span["text"] for span in spans)
        for char in PUNCTUATION:
            # Prose, inline math and the displayed answer all keep each glyph.
            assert text.count(char) >= 3, (char, text)
            glyph_spans = [s for s in spans if char in s["text"]]
            assert all("Fandol" in s["font"] for s in glyph_spans), glyph_spans
        comma_spans = [s for s in spans if "，" in s["text"]]
        assert min(s["size"] for s in comma_spans) < max(s["size"] for s in comma_spans) * .85
        assert any("XITS" in s["font"] and "𝑥" in s["text"] for s in spans), spans
        assert "正文，。；：！？、（中文）。" in text
        assert "（中文，条件）" in text
        assert "后继续" in text and "中文" in text
        assert "(" in text and ")" in text
        document[0].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).save(tmp_path / f"{paper_type}.png")


HALFWIDTH_CONTENT = r"已知集合$A=\{1,2,3\}$､求$A$｡条件｢一元二次方程｣･参考｡"


def test_export_maps_halfwidth_cjk_punctuation_to_fullwidth():
    items = [{"question": {"id": 2, "question_type": "detailed_answer",
                           "content": HALFWIDTH_CONTENT, "answer_markdown": "解析､结束｡"},
              "score": 5}]
    original = deepcopy(items)
    tex = build_latex_document("半角标点", "", "quiz", items, include_answers=True,
                               show_secret=False, show_notice=False)
    assert items == original
    for halfwidth in ("｡", "｢", "｣", "､", "･"):
        assert halfwidth not in tex
    assert r"已知集合$A=\{1,2,3\}$、求$A$。" in tex
    assert "「一元二次方程」" in tex
    assert "・参考。" in tex
    assert "解析、结束。" in tex


@pytest.mark.skipif(os.environ.get("MATHBANK_TEST_SYMBOL_NATIVE") != "1",
                    reason="Opt-in native XeLaTeX halfwidth punctuation validation")
def test_native_pdf_halfwidth_punctuation_compiles():
    import pymupdf

    items = [{"question": {"id": 2, "question_type": "detailed_answer",
                           "content": HALFWIDTH_CONTENT, "answer_markdown": "解析､结束｡"},
              "score": 5}]
    tex = build_latex_document("半角标点", "", "quiz", items, include_answers=True,
                               show_secret=False, show_notice=False)
    pdf, log = compile_tex_to_pdf(tex)
    assert pdf, log[-7000:]
    assert "Missing character" not in log
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        text = "".join(page.get_text() for page in document)
    assert "、" in text and "。" in text and "「" in text
    assert ("・" in text or "·" in text)
    assert "､" not in text and "｡" not in text
