"""Exercise the actual scheduler and cache with tiny stand-in scene files."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import harness as h
import portrait_graph as graph


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.src = root / "src"
        self.src.mkdir()
        for module in graph.STAGES:
            (self.src / (module + ".py")).write_text("")
        (self.src / "scalp_waves.py").write_text("import helper")
        (self.src / "helper.py").write_text("a = 1")
        (self.src / "alexander_foundation.blend").write_bytes(b"input")
        self.layer = self.src / "portrait_finish.npz"
        self.layer.write_bytes(b"test finish")
        self.active = self.src / "alexander_portrait.blend"
        self.active.write_bytes(b"untouched")
        self.out = root / "output"
        exe = root / "blender"
        exe.write_bytes(b"exe")
        self.calls = []

        def simulate(cmd, log):
            self.assertIn("--disable-autoexec", cmd)
            target = Path(cmd[cmd.index("--") + 2])
            self.assertTrue(target.is_relative_to(self.out))
            self.calls.append(log.stem)
            target.write_bytes(str(target).encode())
            return 500

        for key, value in dict(ROOT=root, SRC=self.src, OUT=self.out,
                               blender_path=lambda: exe, free_gib=lambda: 64,
                               JOB_PREFIX="TestBuild" + root.name, run_blender=simulate).items():
            change = patch.object(h, key, value)
            change.start()
            self.addCleanup(change.stop)

    def invoke(self, *args):
        self.calls.clear()
        with redirect_stdout(io.StringIO()):
            h.main(["build", *args])
        self.assertEqual(self.active.read_bytes(), b"untouched")
        return set(self.calls)

    def test_partial_rebuild(self):
        self.assertFalse(self.invoke("--plan"))
        self.assertFalse(self.out.exists())
        self.assertEqual(self.invoke(), set(graph.STAGES))
        self.assertFalse(self.invoke())
        (self.src / "helper.py").write_text("a = 2")
        self.assertEqual(self.invoke(), {"scalp_waves", "assemble_portrait", "portrait_finish"})
        next(self.out.rglob("lower-dress.blend")).write_bytes(b"broken")
        self.assertEqual(self.invoke(), {"lower_dress", "assemble_portrait", "portrait_finish"})
        (self.src / "trace.json").write_text("{}")
        self.assertEqual(self.invoke("--jobs", "1"), set(graph.STAGES))

    def test_late_failure_preserves_components(self):
        simulate = h.run_blender

        def fail(cmd, log):
            if log.stem == "assemble_portrait":
                raise ValueError("assembly failed")
            return simulate(cmd, log)

        with patch.object(h, "run_blender", fail), self.assertRaisesRegex(ValueError, "assembly failed"):
            self.invoke()
        self.assertEqual(self.invoke(), {"assemble_portrait", "portrait_finish"})

    def test_unknown_loader(self):
        (self.src / "helper.py").write_text("import importlib")
        self.invoke()
        self.assertEqual(self.invoke(), {"scalp_waves", "assemble_portrait", "portrait_finish"})

    def test_input_changed(self):
        original = h.run_blender

        def change(cmd, log):
            (self.src / "helper.py").write_text("a = 3")
            return original(cmd, log)

        with patch.object(h, "run_blender", change), self.assertRaisesRegex(ValueError, "changed"):
            self.invoke("--jobs", "1")
        self.assertFalse(list(self.out.rglob("*.json")))

    def test_isolated_finish(self):
        self.assertEqual(self.invoke("--procedural"), set(graph.STAGES) - {"portrait_finish"})
        self.assertEqual(self.invoke(), {"portrait_finish"})
        self.layer.write_bytes(b"edited")
        self.assertEqual(self.invoke("--plan"), set())
        self.assertEqual(self.invoke(), {"portrait_finish"})
        self.assertFalse(self.invoke())

    def test_finish_changed_during_run(self):
        simulate = h.run_blender

        def change(cmd, log):
            if log.stem == "portrait_finish":
                self.layer.write_bytes(b"edited")
            return simulate(cmd, log)

        with patch.object(h, "run_blender", change), self.assertRaisesRegex(ValueError, "changed"):
            self.invoke()
        self.assertEqual(self.invoke(), {"portrait_finish"})

    def test_missing_finish_no_silent_fallback(self):
        self.layer.unlink()
        with self.assertRaises(FileNotFoundError):
            self.invoke()
        self.assertEqual(self.invoke("--procedural"), set(graph.STAGES) - {"portrait_finish"})

    def test_two_slots(self):
        with h.slot(), h.slot(), self.assertRaisesRegex(ValueError, "busy"):
            with h.slot(timeout=0):
                self.fail("third process")


class FinishDataTests(unittest.TestCase):
    def test_pinned_layer_matches_recording_recipe(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("NumPy required to inspect Blender authoring data")
        src = h.SRC / "portrait_finish.py"
        if not src.is_file():
            self.skipTest("local portrait scripts unavailable")
        path = src.with_suffix(".npz")
        digest = re.search(r"LAYER_SHA = '(.*?)'", src.read_text(encoding="utf-8")).group(1)
        self.assertEqual(h.sha(path), digest)
        fields = h.read(h.ROOT / "tools/blender/portrait_finish_fields.json")
        with np.load(path, allow_pickle=False) as data:
            rows = json.loads(data["manifest"].tobytes())
            self.assertEqual([r[:2] for r in rows], fields)
            self.assertEqual(len({tuple(f) for f in fields}), len(rows))
            self.assertEqual(set(data.files), {"manifest", *map(str, range(len(rows)))})
            for _, _, before, after in rows:
                self.assertEqual(len(bytes.fromhex(before)), 32)
                self.assertEqual(len(bytes.fromhex(after)), 32)
                self.assertNotEqual(before, after)
