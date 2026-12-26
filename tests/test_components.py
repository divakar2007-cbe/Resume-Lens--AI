"""UI components: resume text is untrusted, so everything must be escaped, and
the generated HTML must be well-formed."""
import unittest
from html.parser import HTMLParser

from ui import components as c
from services import builder

EVIL = '<script>alert("x")</script><img src=x onerror=alert(1)>'
VOID = {"br", "img", "hr", "input", "meta", "link", "circle", "polygon", "line", "path", "rect", "text"}


class _Balance(HTMLParser):
    """Checks that non-void tags open and close in order."""

    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}> with stack {self.stack[-3:]}")
        else:
            self.stack.pop()


def balanced(markup):
    p = _Balance()
    p.feed(markup)
    return not p.errors and not p.stack, p.errors or p.stack


class TestEscaping(unittest.TestCase):
    def assertSafe(self, markup):
        self.assertNotIn("<script", markup)
        self.assertNotIn("<img", markup)
        self.assertNotIn('onerror=alert', markup.replace("&lt;img src=x onerror=alert(1)&gt;", ""))

    def test_text_components_escape_untrusted_input(self):
        for markup in [c.chip(EVIL), c.chips([EVIL]), c.quote(EVIL, EVIL), c.callout(EVIL, EVIL), c.bar(EVIL, 50, EVIL),
                       c.bullet_list([EVIL]), c.fields([(EVIL, EVIL)]), c.timeline([{"title": EVIL, "meta": EVIL, "detail": EVIL}]),
                       c.text_preview(EVIL), c.kpi_html(EVIL, EVIL, EVIL), c.score_ring(50, EVIL), c.radar([EVIL] * 3, [10, 20, 30]),
                       c.header_html(EVIL, EVIL, EVIL), c.feature_card("file", EVIL, EVIL), c.hero_visual(skills=[EVIL] * 3)]:
            self.assertSafe(markup)

    def test_builder_preview_escapes_resume_content(self):
        doc = builder.empty_resume()
        doc.update(name=EVIL, summary=EVIL, skills=[EVIL], projects=[{"heading": EVIL, "bullets": [EVIL]}])
        self.assertSafe(builder.to_html(doc))

    def test_ampersands_and_quotes_survive_as_text(self):
        self.assertIn("R&amp;D", c.chip("R&D"))
        self.assertIn("&quot;", c.quote('say "hi"'))


class TestWellFormed(unittest.TestCase):
    def test_all_builders_produce_balanced_html(self):
        samples = {
            "kpi_row": lambda: "".join(c.kpi_html(**k) for k in [dict(label="A", value=3), dict(label="B", value="—", hint="h")]),
            "ring": lambda: c.score_ring(71, "Job match"), "ring_none": lambda: c.score_ring(None, "x"),
            "bars": lambda: c.bars([("a", 10, "n"), ("b", None)]), "radar": lambda: c.radar(list("abcde"), [10, 20, 30, 40, 50]),
            "timeline": lambda: c.timeline([{"title": "t", "meta": "m", "detail": "d"}]), "cm": lambda: c.confusion_matrix([[5, 0], [1, 3]]),
            "hero": lambda: c.hero_copy() + c.hero_visual(ats=80, skills=["python"]), "assistant": lambda: c.assistant_card(["q1", "q2"]),
            "footer": c.footer, "brand": c.brand, "panel": lambda: c.panel(c.bullet_list(["x"]), "Title"),
            "preview": lambda: builder.to_html({**builder.empty_resume(), "name": "A", "skills": ["x"],
                                                "experience": [{"heading": "h", "bullets": ["b"]}], "certifications": ["c"]}),
        }
        for name, make in samples.items():
            ok, detail = balanced(make())
            self.assertTrue(ok, f"{name}: {detail}")


class TestRadarLabelsFit(unittest.TestCase):
    def test_no_label_can_extend_past_the_svg_viewbox(self):
        size = 300
        left_edge, right_edge = -c.RADAR_MARGIN, size + c.RADAR_MARGIN
        for values in ([100] * 5, [0] * 5, [100, 80, 60, 40, 20]):
            for lo, hi in c.radar_label_extents(c.RADAR_LABELS, values, size):
                self.assertGreaterEqual(lo, left_edge)
                self.assertLessEqual(hi, right_edge)

    def test_the_viewbox_in_the_markup_uses_the_same_margin(self):
        self.assertIn(f'viewBox="-{c.RADAR_MARGIN} ', c.radar(c.RADAR_LABELS, [1, 2, 3, 4, 5]))

    def test_app_uses_the_short_labels(self):
        import pathlib
        root = pathlib.Path(__file__).resolve().parent.parent
        for page in ("analyze.py", "system.py"):
            self.assertIn("c.RADAR_LABELS", (root / "ui" / page).read_text(encoding="utf-8"))


class TestStretch(unittest.TestCase):
    def test_new_streamlit_gets_width_stretch(self):
        def button(label, *, width="content", type="secondary"): ...
        self.assertEqual(c.stretch_for(button), {"width": "stretch"})

    def test_older_streamlit_gets_use_container_width(self):
        def button(label, *, use_container_width=False, type="secondary"): ...
        self.assertEqual(c.stretch_for(button), {"use_container_width": True})

    def test_unintrospectable_widget_falls_back_safely(self):
        self.assertEqual(c.stretch_for(print), {"use_container_width": True})


class TestValues(unittest.TestCase):
    def test_scores_are_clamped(self):
        self.assertIn("width:100%", c.bar("x", 250))
        self.assertIn("width:0%", c.bar("x", -5))
        self.assertIn(">100<", c.score_ring(250, "x"))

    def test_missing_value_is_shown_as_na_not_zero(self):
        self.assertIn("N/A", c.bar("x", None))
        self.assertIn("—", c.score_ring(None, "x"))

    def test_tone_thresholds(self):
        self.assertEqual([c.tone_for(v) for v in (90, 60, 10, None)], ["good", "warn", "bad", ""])

    def test_counter_animates_integers_but_not_placeholders(self):
        self.assertIn("rl-count", c.kpi_html("x", 12))
        self.assertNotIn("rl-count", c.kpi_html("x", "—"))
        self.assertIn('aria-label="12%"', c.kpi_html("x", 12, suffix="%"))

    def test_hero_shows_real_values_when_given(self):
        markup = c.hero_visual(ats=82, skills=["python", "nlp", "sql"])
        self.assertIn("ATS 82/100", markup)
        self.assertIn("python", markup)

    def test_empty_inputs(self):
        self.assertEqual(c.timeline([]), "")
        self.assertEqual(c.bullet_list([]), "")
        self.assertIn("None", c.chips([]))

    def test_recruiter_delta_tone(self):
        delta_tone = c.delta_tone
        self.assertEqual(delta_tone("ATS Score", 5), "good")
        self.assertEqual(delta_tone("ATS Score", -5), "bad")
        self.assertEqual(delta_tone("Skill Gaps (count)", -1), "good")   # fewer gaps is better
        self.assertEqual(delta_tone("Skill Gaps (count)", 2), "bad")
        self.assertEqual(delta_tone("Job Match", 0), "")


if __name__ == "__main__":
    unittest.main()
