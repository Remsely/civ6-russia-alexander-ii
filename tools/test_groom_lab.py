"""Faults that two equally incomplete geometry reports could conceal."""
from copy import deepcopy
import unittest

from rust_lab.bench_groom import compare
from rust_lab.bench_surfaces import changes


class GroomLabTests(unittest.TestCase):
    def setUp(self):
        self.controls = {"hair": {"points": 100, "keys": {"Strand lag": []}}}
        self.frames = {str(i): {"hair": [100, "ab"*32]} for i in range(1, 145)}
        self.frames["2"]["hair"][1] = "cd"*32
        self.steps = {"hair": [[i, .001 if i in (2, 3) else 0., 0, 1] for i in range(2, 145)]}

    def check_pair(self, second=None):
        return compare(self.controls, self.frames, self.frames if second is None else second,
                       self.steps, deepcopy(self.steps))

    def test_exact(self):
        self.assertEqual(self.check_pair()["hair"][0], 2)

    def test_incomplete(self):
        del self.frames["81"]
        with self.assertRaisesRegex(ValueError, "Incomplete frames"):
            self.check_pair()

    def test_truncated(self):
        self.frames["40"]["hair"][0] -= 1
        with self.assertRaisesRegex(ValueError, "40 on hair"):
            self.check_pair()

    def test_changed_layer(self):
        other = deepcopy(self.frames)
        other["79"]["hair"][1] = "cd"*32
        with self.assertRaisesRegex(ValueError, "79 on hair"):
            self.check_pair(other)

    def test_loop(self):
        self.frames["144"] = self.frames["2"]
        with self.assertRaisesRegex(ValueError, "Loop"):
            self.check_pair()

    def test_frozen(self):
        for row in self.steps["hair"]:
            row[1] = 0.
        with self.assertRaisesRegex(ValueError, "Frozen"):
            self.check_pair()


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.base = {i: {"face": {"uv": {"main": "a"}, "normals": "b"}}
                     for i in ("1", "11", "69", "109", "144")}
        self.other = deepcopy(self.base)

    def test_exact(self):
        self.assertEqual(list(changes(self.base, self.other)), [])

    def test_uv_and_normals(self):
        self.other["69"]["face"]["uv"]["main"] = "c"
        self.other["11"]["face"]["normals"] = "d"
        self.assertEqual(list(changes(self.base, self.other)),
                         [[11, "face", "normals"], [69, "face", "uv"]])

    def test_missing_object(self):
        del self.other["109"]["face"]
        with self.assertRaisesRegex(ValueError, "109"):
            list(changes(self.base, self.other))


class DriftTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("NumPy required for Blender array fixtures")
        from rust_lab.surface_drift import measure
        self.measure = measure
        self.a = {"starts": np.array([0, 3]), "loops": np.array([0,1,2, 0,2,3]),
                  "uv/main": np.arange(12, dtype=float).reshape((6,2))}
        self.b = deepcopy(self.a)

    def test_face_order_and_first_corner(self):
        for k in ("loops", "uv/main"):
            self.b[k] = self.a[k][[4,5,3, 2,0,1]]
        row = self.measure(self.a, self.b)
        self.assertTrue(row["same_oriented_faces"])
        self.assertEqual(row["uv/main"], 0)
        self.b["uv/main"][1,1] += .125
        self.assertEqual(self.measure(self.a, self.b)["uv/main"], .125)

    def test_reversed_winding_rejected(self):
        self.b["loops"][:3] = [2,1,0]
        row = self.measure(self.a, self.b)
        self.assertFalse(row["same_oriented_faces"])
        self.assertNotIn("uv/main", row)

    def test_incomplete(self):
        self.b.pop("uv/main")
        self.assertTrue(self.measure(self.a, self.b)["incompatible_arrays"])
