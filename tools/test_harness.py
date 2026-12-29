"""Run with python -m unittest discover -s tools -p test_harness.py."""
from contextlib import redirect_stdout
from decimal import Decimal
import argparse
import io
from pathlib import Path
import re
import shlex
import tempfile
import unittest
from unittest.mock import patch

import harness as h


class DocumentedCommands(unittest.TestCase):
    def test_examples_parse_without_dispatch(self):
        class Parsed(Exception):
            pass

        parse = argparse.ArgumentParser.parse_args

        def stop_after_parse(parser, args):
            parse(parser, args)
            raise Parsed

        with patch.object(argparse.ArgumentParser, "parse_args", stop_after_parse):
            for name in ("AGENTS.md", "docs/harness.md", ".agents/skills/civ6-3d-animation/SKILL.md",
                         ".agents/skills/civ6-3d-head/SKILL.md", ".agents/skills/civ6-3d-review/SKILL.md"):
                source = (h.ROOT/name).read_text(encoding="utf-8")
                examples = set(re.findall(r"\.\\harness\.ps1([^\n`#|]*)", source))
                self.assertTrue(examples, name)
                for example in examples:
                    with self.subTest(document=name, command=example), self.assertRaises(Parsed):
                        h.main(shlex.split(example, posix=False))


class HarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.object(h, "JOB_PREFIX", "TestHarness" + self.root.name))
        for key in ("OUT", "SRC", "PREVIEW"):
            change = patch.object(h, key, self.root)
            change.start()
            self.addCleanup(change.stop)
        self.model = self.root / "sample.blend"
        self.model.write_bytes(b"scene")
        self.mp4 = self.root / "portrait-12fps.mp4"
        self.mp4.write_bytes(b"video")
        self.frames = list(range(1, 145, 2))
        self.frames[39] = 80
        self.frames[-1] = 144
        self.clip = dict(source_sha256=h.sha(self.model), mp4_sha256=h.sha(self.mp4),
                         frames=self.frames, duration_seconds=6, scene="PORTRAIT",
                         fps=12, mp4=self.mp4.name)
        h.write(self.root / "clip.json", self.clip)

    def test_irregular_map(self):
        _, frames = h.clip_info(h.sha(self.model))
        for seconds, expected in (("0", 1), ("3.249", 77), ("3.25", 80), ("5.999", 144)):
            self.assertEqual(h.frame_at(frames, Decimal(seconds)), expected)
        for seconds in ("-1", "6", "NaN", "Infinity"):
            with self.assertRaises(ValueError):
                h.frame_at(frames, Decimal(seconds))
        with self.assertRaisesRegex(ValueError, "seconds"):
            h.frame_at(frames, "bad")

    def test_help_and_queries_do_not_start_blender_or_write(self):
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        with (patch.object(h, "MODEL", self.model), patch.object(h, "run_blender") as run,
              redirect_stdout(io.StringIO())):
            for action in ["check", "scan", "build", "video", "groom"]:
                with self.assertRaises(SystemExit) as result:
                    h.main([action, "--help"])
                self.assertEqual(result.exception.code, 0)
            h.main(["frame", "3,25"])
            h.main(["status"])
            run.assert_not_called()
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_wrong_source_and_video(self):
        with self.assertRaises(ValueError):
            h.clip_info("unrelated")
        self.mp4.write_bytes(b"other")
        with self.assertRaises(ValueError):
            h.clip_info(h.sha(self.model))

    def test_invalid_frame_order(self):
        self.frames[39] = 77
        h.write(self.root / "clip.json", self.clip)
        with self.assertRaises(ValueError):
            h.clip_info(h.sha(self.model))

    def test_memory(self):
        for free, count in [(None, 1), (20, 1), (27, 1), (28, 2), (64, 2)]:
            self.assertEqual(h.workers(free, 2), count)
        self.assertEqual(h.workers(64, 1), 1)
        with self.assertRaises(ValueError):
            h.workers(19, 1)

    def test_lock_released_after_exception(self):
        with self.assertRaisesRegex(ValueError, "already running"):
            with h.exclusive(), h.exclusive():
                self.fail("duplicate scheduler")
        with h.exclusive():
            pass

    def test_import_cycle_without_execution(self):
        for key, code in {"a": "import b", "b": "from a import x",
                          "assemble_test": "import a\nraise Exception()"}.items():
            (self.root / (key+".py")).write_text(code)
        out = io.StringIO()
        with redirect_stdout(out):
            h.impact("b.py")
        self.assertIn("2 total downstream", out.getvalue())
        self.assertIn("assemble_test", out.getvalue())
        with self.assertRaises(ValueError):
            h.impact("absent")

    def test_cache_integrity(self):
        inputs = h.fingerprint(self.mp4, self.model)
        report = self.root / "report.json"
        data = {"source": str(self.model), "failures": [], "groom": {"x":{}}, "cases": {
            str(k): {"head_angle_degrees": 0} for k in (1, 11, 35, 52, 69, 109, 127, 144, "Wink.L", "Wink.R")}}

        def publish():
            h.write(report, data)
            h.write(self.root / "result.json", {"inputs": inputs, "sha256": h.sha(report)})
            return h.cached(self.root, "motion", inputs)

        self.assertTrue(publish())
        report.write_bytes(b"broken")
        self.assertFalse(h.cached(self.root, "motion", inputs))
        data["failures"] = ["broken blink"]
        self.assertFalse(publish())
        data["failures"] = []
        del data["cases"]["11"]
        self.assertFalse(publish())

    def test_source_invalidation(self):
        before = h.fingerprint(self.mp4, self.model)
        (self.root / "helper.py").write_text("x=1")
        changed = h.fingerprint(self.mp4, self.model)
        self.assertNotEqual(before, changed)
        self.model.write_bytes(b"new")
        self.assertNotEqual(changed, h.fingerprint(self.mp4, self.model))

    def test_no_quick_blink_as_full_result(self):
        report = dict(source=str(self.model), errors=[], source_sha256="hash",
                      full_body_bvh=False, states=[{}]*8, orbital_sweep=[])
        with self.assertRaises(ValueError):
            h.validate("blink", report, {"model": str(self.model), "scene": "hash"})

    def test_exact_blink_coverage(self):
        poses = [(0,0), (.5,0), (1,0), (0,.5), (0,1), (.5,.5), (1,1), (0,0)]
        views = dict.fromkeys(("front","left","right","below"), {"L":0,"R":0})
        states = [dict(left=l, right=r, oblique_apertures=views, visible_globe_samples=views["front"],
                       self_intersections=0, body_coordinates_sha256="b"*64) for l,r in poses]
        sweep = [dict(both=v, self_intersections=0) for v in
                 sorted({n/32 for n in range(33)} | {.95,.975,.985,.99,.995,.999})]
        fine = {"L":dict.fromkeys(("0,0","35,0","-20,-18","25,-26","65,0"),0),
                "R":dict.fromkeys(("0,0","-35,0","-20,-18","-25,-26","-65,0"),0)}
        report = dict(source=str(self.model), source_sha256="hash", full_body_bvh=True, errors=[],
                      states=states, orbital_sweep=sweep, sample_step_H=.0002,
                      fine_sample_step_H=.00013, closed_fine_apertures=fine)
        inputs = {"model": str(self.model), "scene": "hash"}
        h.validate("blink",report,inputs)
        for replacement in [dict(orbital_sweep=sweep[:-1]+[sweep[0]]),
                            dict(states=states[:1]+states[:7]), dict(fine_sample_step_H=.0002),
                            dict(closed_fine_apertures={**fine,"R":{}}),
                            dict(closed_fine_apertures={**fine,"L":{**fine["L"],"0,0":1}})]:
            with self.assertRaises(ValueError):
                h.validate("blink",{**report,**replacement},inputs)

    def test_replay_difference_forces_full_scene(self):
        modes = []

        def capture(cmd, log):
            replay = "--library" in cmd
            modes.append(replay)
            cases = {str(k): {"head_angle_degrees": 0}
                     for k in (1,11,35,52,69,109,127,144,"Wink.L","Wink.R")}
            # A technically passing report with one small difference cannot be accepted.
            if replay:
                cases["11"]["head_angle_degrees"] = 1e-10
            h.write(Path(cmd[-1]), dict(cases=cases, source=str(self.model), failures=[], groom={"x":{}}))
            return 500

        cmd = ["check","motion","--model",str(self.model)]
        with (patch.object(h,"ROOT",self.root), patch.object(h,"free_gib",return_value=64),
              patch.object(h,"blender_path",return_value=self.mp4),
              patch.object(h,"run_blender",side_effect=capture), redirect_stdout(io.StringIO())):
            h.main(cmd)
            h.main(cmd+["--fresh"])
            h.main(cmd)
            h.main(cmd+["--full"])
        self.assertEqual(modes,[False,True,False,False])
        self.assertEqual(len(list(self.root.rglob("library-report.json"))),1)

    def test_groom_diff(self):
        row = dict(points=42, raw="x", keys={"Strand lag":["Basis",False,"sha"]})
        changed = dict(row,keys={"Strand lag":["Basis",False,"edited"]})
        self.assertEqual(h.groom_changes({"M":row},{"M":changed}), ["M / Strand lag"])
        self.assertEqual(h.groom_changes({"M":row},{"M":row}), [])
        self.assertEqual(h.groom_changes({"M":row},{}), ["M added or removed"])

    def test_check_lifecycle(self):
        calls = []

        def fake_blender(command, log):
            calls.append(log)
            self.assertIn("--disable-autoexec", command)
            self.assertNotIn("--build-preview", command)
            self.assertNotEqual(command[-1], str(self.model))
            if len(calls) in (3, 4):
                raise ValueError("simulated failure")
            h.write(Path(command[-1]), {
                "source": str(self.model), "failures": [], "groom": {"x":{}}, "cases": {
                    str(k): {"head_angle_degrees": 0}
                    for k in (1, 11, 35, 52, 69, 109, 127, 144, "Wink.L", "Wink.R")}})
            return 5000

        cmd = ["check", "motion", "--model", str(self.model)]
        with (patch.object(h, "ROOT", self.root), patch.object(h, "free_gib", return_value=64),
              patch.object(h, "blender_path", return_value=self.mp4),
              patch.object(h, "run_blender", side_effect=fake_blender), redirect_stdout(io.StringIO())):
            h.main(cmd)
            h.main(cmd)
            self.assertEqual(len(calls), 1)
            h.main(cmd + ["--fresh"])
            with self.assertRaisesRegex(ValueError, "simulated failure"):
                h.main(cmd + ["--fresh"])
            h.main(cmd)
            self.assertEqual(len(calls), 5, "failed refresh must invalidate old pass")
            self.model.write_bytes(b"edited")
            h.main(cmd)
            self.assertEqual(len(calls), 6)

    def test_mid_run_change_is_rejected(self):
        def change(*args):
            self.model.write_bytes(b"edited")

        with (patch.object(h, "ROOT", self.root), patch.object(h, "free_gib", return_value=64),
              patch.object(h, "blender_path", return_value=self.mp4),
              patch.object(h, "run_blender", side_effect=change), patch.object(h, "read"),
              patch.object(h, "validate"), redirect_stdout(io.StringIO())):
            with self.assertRaisesRegex(ValueError, "Inputs changed"):
                h.main(["check", "motion", "--model", str(self.model), "--fresh"])
            self.assertFalse(list(self.root.rglob("result.json")))
