"""Smoke + unit tests (internet/API keys ki zaroorat nahi). Chalao: run_tests.bat  ya  python -m unittest discover tests"""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studio.agents import trimmer, captioner, director
from studio.media import speech, render, graphics, anim


class TrimTests(unittest.TestCase):
    def test_merge_joins_short_gaps(self):
        out = trimmer.merge([(0.5, 1.0), (1.2, 2.0), (4.0, 5.0)], 10, 0.28)
        self.assertEqual(len(out), 2)

    def test_subtract_cuts_retake(self):
        out = trimmer.subtract([(0.4, 2.1)], [{"start": 1.0, "end": 1.5}])
        self.assertEqual(out, [(0.4, 1.0), (1.5, 2.1)])

    def test_remap(self):
        iv = [(0.0, 2.0), (5.0, 7.0)]
        self.assertAlmostEqual(speech.remap(6.0, iv), 3.0)


class CaptionTests(unittest.TestCase):
    def test_count_mismatch_recovers(self):
        calls = []

        def fake(prompt, **k):
            import re
            n = int(re.search(r"EXACTLY (\d+)", prompt).group(1))
            calls.append(n)
            return {"r": ["x"] * (n - 1 if len(calls) == 1 else n)}
        old = captioner.ask
        captioner.ask = fake
        try:
            ws = [{"w": "مشین", "start": i, "end": i + .5} for i in range(30)]
            out = captioner.romanize_words(ws)
        finally:
            captioner.ask = old
        self.assertEqual(len(out), 30)
        self.assertEqual(out[3]["start"], 3)          # timing 1:1 safe


class DesignerTests(unittest.TestCase):
    def test_chart_rejects_unspoken_numbers(self):
        sp = {"labels": ["A", "B"], "values": [60, 95]}
        self.assertEqual(director.validate_spec("chart", sp, "", "60 aur 90")["type"], "keyword")

    def test_flow_autoedges(self):
        sp = {"nodes": [{"id": "a", "label": "Data"}, {"id": "b", "label": "Model"}], "edges": []}
        self.assertEqual(len(director.validate_spec("flow", sp, "", "")["edges"]), 1)

    def test_finalize_adds_cta_and_no_overlap(self):
        plan = {"overlays": [{"type": "keyword", "start": 0, "end": 3, "title": "a"},
                             {"type": "keyword", "start": 2, "end": 5, "title": "b"}], "zooms": [], "icons": []}
        out = director.finalize(plan, 12.0, 0, "Day 2")
        starts = [(o["start"], o["end"]) for o in out["overlays"]]
        for (a1, b1), (a2, b2) in zip(starts, starts[1:]):
            self.assertLessEqual(b1, a2)
        self.assertEqual(out["overlays"][-1]["type"], "cta")


class CaptionLanguageTests(unittest.TestCase):
    def test_translation_is_fixed_to_roman_urdu(self):
        def fake(prompt, **k):
            rows = [l.split(": ", 1)[1] for l in prompt.split("Tokens (index: token):\n")[1].split("\n\n")[0].split("\n")]
            m = {"کیا": "kya", "ہے": "hai"} if "WARNING" in prompt else {"کیا": "what", "ہے": "is"}
            return {"r": [m.get(t, t) for t in rows]}
        old = captioner.ask
        captioner.ask = fake
        try:
            out = captioner.romanize_words([{"w": "کیا", "start": 0, "end": 1}, {"w": "ہے", "start": 1, "end": 2}])
        finally:
            captioner.ask = old
        self.assertEqual([w["w"] for w in out], ["kya", "hai"])

    def test_latin_ratio(self):
        self.assertEqual(speech.latin_ratio([{"words": [{"w": "hello"}, {"w": "کیا"}]}]), 0.5)


class IconCollisionTests(unittest.TestCase):
    def test_icons_never_overlap_graphics_or_face(self):
        L = {"gfx": {"x": 40, "y": 130, "w": 1000, "h": 380}, "icon_size": 210, "icon_slots": [], "caption_y": 1260,
             "head": {"left": 380, "right": 880, "top": 520, "bottom": 1160}, "focus": {"x": 640, "y": 800}}
        plan = {"overlays": [{"type": "flow", "start": 0, "end": 4, "w": 1100, "h": 300}],
                "icons": [{"icon": "brain", "start": 1, "end": 2.4}, {"icon": "robot", "start": 1.5, "end": 2.9}]}
        render.assign_icon_slots(plan, L, 1080, 1920, log=lambda m: None)
        rects = [(i["slot"]["x"], i["slot"]["y"], 210, 210) for i in plan["icons"]]
        head = (365, 505, 530, 670)
        for r in rects:
            self.assertFalse(render._hit(r, head))
        for a in range(len(rects)):
            for b in range(a + 1, len(rects)):
                self.assertFalse(render._hit(rects[a], rects[b]))


class RenderTests(unittest.TestCase):
    def test_zoom_timeline_calm_during_graphics(self):
        plan = {"overlays": [{"type": "flow", "start": 2, "end": 4}], "zooms": [{"t": 2.5, "dur": 1, "scale": 1.15}]}
        tl = render.zoom_timeline(8, 30, [3.0, 6.0], plan)
        for a, b, z in tl:
            self.assertFalse(2.2 < a < 3.8 and z > 1.0)

    def test_every_graphic_type_renders(self):
        specs = [
            {"type": "flow", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}], "edges": [["a", "b", ""]]},
            {"type": "cycle", "steps": ["a", "b", "c"]},
            {"type": "compare", "left": {"title": "L", "items": ["x"]}, "right": {"title": "R", "items": ["y"]}},
            {"type": "chart", "kind": "bar", "labels": ["a", "b"], "values": [1, 2], "unit": ""},
            {"type": "plot", "kind": "clusters"}, {"type": "plot", "kind": "overfit"},
            {"type": "network", "layers": [2, 3, 1]}, {"type": "formula", "expr": "y = m*x + c"},
            {"type": "definition", "term": "T", "meaning": "means something", "example": "e"},
            {"type": "timeline", "steps": ["a", "b", "c"]}, {"type": "stat", "value": "90%", "label": "x"},
            {"type": "big_word", "title": "DATA"}, {"type": "keyword", "title": "Hi"},
            {"type": "bullets", "title": "T", "items": ["a", "b"]}, {"type": "code", "code": "print(1)"},
        ]
        with tempfile.TemporaryDirectory() as d:
            for i, sp in enumerate(specs):
                sp.update(start=0, end=4)
                r = anim.render_animated(sp, Path(d) / str(i), 12, zone=(1000, 600))
                self.assertGreater(r["frames"], 1, sp["type"])


if __name__ == "__main__":
    unittest.main()
