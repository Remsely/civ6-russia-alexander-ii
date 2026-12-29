"""Direct model creation must reject invalid profiles and damaged output."""
from pathlib import Path
import tempfile
import unittest

import portrait_part as part


class Parts(unittest.TestCase):
    def test_numeric_only(self):
        for bad in (None, [], [[1, 0]], [[True, 1], [1, 2]], [[1, 0], [1, float("nan")]],
                    [[1, 0], [1, "1); invalid()"]], [[0, 0], [1, 1]], [[3, 0], [3, 0]],
                    [[1, 0], [2, 1]]*65, [[1, 0], [3, 3], [3, 1], [1, 3]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                part.recipe(bad, 32)
        for n in (2, 129, True, 3.2):
            with self.assertRaises(ValueError):
                part.recipe([[1, 0], [1, 1]], n)

    def test_recessed_profile(self):
        code = part.recipe([[5, 0], [4, 1.5], [3, 1.3], [2, 2]], 128)
        self.assertIn("segs=128", code)
        self.assertEqual(len(code.splitlines()), 1)

    def test_geometry(self):
        mesh = """v 0 0 0
v 1 0 0
v -0.5 0.866025 0
v -0.5 -0.866025 0
v 1 0 1
v -0.5 0.866025 1
v -0.5 -0.866025 1
v 0 0 1
f 1 3 2
f 1 4 3
f 1 2 4
f 2 3 6 5
f 3 4 7 6
f 4 2 5 7
f 5 6 8
f 6 7 8
f 7 5 8
"""
        profile = [[1, 0], [1, 1]]
        with tempfile.TemporaryDirectory() as d:
            obj = Path(d)/"sample.obj"
            obj.write_text(mesh)
            self.assertEqual(len(part.verify(obj, profile, 3)[1]), 9)
            for bad in ("", "f 1 2 3", "f 1 9 2", "f 1 1 1"):
                obj.write_text(mesh.replace("f 1 3 2", bad))
                with self.assertRaises(ValueError):
                    part.verify(obj, profile, 3)
            obj.write_text(mesh.replace("v 1 0 0", "v nan 0 0"))
            with self.assertRaises(ValueError):
                part.verify(obj, profile, 3)
