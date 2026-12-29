"""Impact queries must never execute portrait code or read the model."""
import ast
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

import portrait_graph as pg


class GraphTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)

    def query(self, key):
        out = StringIO()
        with redirect_stdout(out):
            pg.impact(self.src, key)
        return out.getvalue()

    def test_nested_imports(self):
        tree = ast.parse("""
def translate():
    try:
        import a.b as inner, c
    except Exception:
        from . import d
    else:
        if False:
            import dead
    finally:
        from more.parts import items
    match items:
        case 1:
            import last
""")
        self.assertEqual(set(pg.imports(tree)), {"a", "c", "d", "dead", "more", "last"})

    def test_recipe_does_not_infect_importers(self):
        for module in (*pg.STAGES, *pg.CHECKS):
            (self.src / (module + ".py")).write_text("raise RuntimeError")
        (self.src / "unrelated_review.py").write_text("import portrait_skin")
        assembly = self.query("alexander_foundation.blend")
        for stage in pg.STAGES:
            self.assertIn(stage, assembly)
        self.assertNotIn("unrelated_review", assembly)
        self.assertIn("motion, blink", assembly)
        component = self.query(r"art\build\rebuild-1860s\tunic.blend")
        self.assertIn("Build stages: assemble_portrait", component)
        self.assertNotIn("tunic_build", component)
        self.assertIn("Build stages: none known", self.query("alexander_portrait.blend"))
        self.assertNotIn("blink", self.query("portrait_motion_review"))

    def test_missing_and_ambiguous_inputs(self):
        (self.src / "portrait_materials.py").touch()
        (self.src / "portrait_figure_registration.py").touch()
        with self.assertRaisesRegex(ValueError, "Specify one"):
            self.query("front.png")
        self.assertIn("portrait_materials", self.query("heads/front.png"))
        self.assertNotIn("portrait_materials", self.query("uniform/front.png"))
        with self.assertRaisesRegex(ValueError, "full rebuild"):
            self.query("unknown.dat")
        (self.src / "broken.py").write_text("import 'bad'")
        with self.assertRaisesRegex(ValueError, r"broken.py:1"):
            self.query("portrait_materials")

    def test_real_recipe(self):
        self.src = Path(__file__).resolve().parents[1] / "art/3d/rebuild_1860s"
        if not (self.src / "assemble_portrait.py").exists():
            self.skipTest("local portrait scripts unavailable")
        graph = pg.dependencies(self.src)
        self.assertIn("portrait_orbit_traces.json", graph["portrait_brow_character"])
        self.assertIn("portrait_brow_character", graph["assemble_portrait"])
        self.assertIn("portrait_finish.npz", graph["portrait_finish"])
        self.assertIn("Build stages: portrait_finish", self.query("portrait_finish.npz"))
        self.assertIn("Build stages: assemble_portrait, portrait_finish", self.query("tunic.blend"))
        self.assertIn("heads/front.png", graph["portrait_materials"])
        recipe = (self.src / "README.md").read_text(encoding="utf-8").splitlines()
        for script, (source, output) in pg.STAGES.items():
            line = next(line for line in recipe if f'--python "$src/{script}.py"' in line)
            self.assertIn(source, line)
            if script != "assemble_portrait":
                self.assertIn(output, line)
            self.assertTrue({script, source} <= graph[output])
        assembly = (self.src / "assemble_portrait.py").read_text(encoding="utf-8")
        for asset in graph["portrait-procedural.blend"] - {"portrait-skin.blend", "assemble_portrait"}:
            self.assertIn(f'"{asset}"', assembly)
        self.assertIn("Build stages: assemble_portrait", self.query("portrait_orbit_traces.json"))


if __name__ == "__main__":
    unittest.main()
