import json
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "portrait_scan.py"
sys.path.insert(0, str(SCRIPT.parent))
import portrait_scan as scan
import harness as h
from unittest.mock import patch


def sample():
    return {name: [dict(frame=f, space="world", distance=0.) for f in range(2, 145)]
            for name in scan.PARTS}


class TestScan(unittest.TestCase):
    def test_smooth(self):
        self.assertEqual(scan.inspect_metrics(sample(), 1), [])

    def test_gap(self):
        data = sample()
        data["Eye.L"][-1]["distance"] = .2
        events = scan.inspect_metrics(data, 1)
        self.assertEqual([(e["kind"],e["frame"]) for e in events], [("loop_gap",144)])

    def test_spike_and_units(self):
        for factor in (.1, 1, 100):
            data = sample()
            for f, v in [(79,.1), (80,.2), (81,.1)]:
                data["Eye.R"][f-2]["distance"] = v*factor
            events = scan.inspect_metrics(data, factor)
            self.assertEqual([e["frame"] for e in events], [80])

    def test_incomplete(self):
        data = sample()
        data["Eye.R"].pop()
        with self.assertRaises(ValueError):
            scan.inspect_metrics(data, 1)
        with self.assertRaises(ValueError):
            scan.inspect_metrics(sample(), 0)

    def test_nan(self):
        data = sample()
        data["Eye.L"][3]["distance"] = float("nan")
        with self.assertRaises(ValueError):
            scan.inspect_metrics(data, 1)

    def test_map(self):
        with tempfile.TemporaryDirectory() as d, patch.object(h, "PREVIEW", Path(d)):
            root = Path(d)
            video = root / "portrait-12fps.mp4"
            video.write_bytes(b"fixture")
            frames = list(range(1,145,2))
            frames[39], frames[-1] = 80, 144
            manifest = dict(scene="PORTRAIT", fps=12, duration_seconds=6, frames=frames,
                            source_sha256="model", mp4=video.name, mp4_sha256=scan.digest(video))
            path = root / "clip.json"
            path.write_text(json.dumps(manifest))
            result = scan.preview(h, "model")
            self.assertEqual(result[80], 3.25)
            self.assertNotIn(52, result)
            self.assertEqual(scan.preview(h, "changed"), {})
            video.write_bytes(b"different")
            self.assertEqual(scan.preview(h, "model"), {})
            path.write_text("{")
            self.assertEqual(scan.preview(h, "model"), {})

    def test_scan_cache_and_fallback(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
            root = Path(d).resolve()
            model = root / "test.blend"
            model.write_bytes(b"fixture")
            exe = root / "blender"
            exe.write_bytes(b"fake")
            calls = []

            def simulate(cmd, log):
                calls.append("--reduced" in cmd)
                h.write(log.parent / "samples.json", dict(metrics=sample(), scale=1, assets={"external_data": False},
                        coordinates_sha256="wrong" if calls[-1] else "actual"))

            with (patch.object(h, "ROOT", root), patch.object(h, "PREVIEW", root),
                  patch.object(h, "OUT", root / "out"), patch.object(h, "free_gib", return_value=64),
                  patch.object(h, "blender_path", return_value=exe),
                  patch.object(h, "JOB_PREFIX", "TestScan" + root.name),
                  patch.object(h, "run_blender", simulate)):
                cmd = ["scan", "--model", str(model)]
                with self.assertRaises(ValueError):
                    h.main(cmd + ["--show"])
                self.assertFalse(h.OUT.exists())
                h.main(cmd)
                self.assertEqual(calls, [False])
                h.main(cmd + ["--fresh"])
                self.assertEqual(calls, [False, True, False])
                h.main(cmd + ["--show"])
                h.main(cmd)
                self.assertEqual(len(calls), 3)
                for report in root.rglob("report.json"):
                    report.write_text("broken")
                with self.assertRaises(ValueError):
                    h.main(cmd + ["--show"])
                h.main(cmd + ["--full"])
                self.assertEqual(calls, [False, True, False, False])
                model.write_bytes(b"changed")
                h.main(cmd)
                self.assertEqual(calls[-1], False)

    def test_clear_frame_and_vertex_labels(self):
        rows = [dict(frame=f, part="Eye.L", vertex=113, kind="acceleration",
                     space="head", preview_seconds=t) for f,t in [(16,None),(117,58/12)]]
        report = dict(events=rows, seconds=4, peak_mib=2500, preview_verified=True)
        with redirect_stdout(io.StringIO()) as out:
            scan.show("report.json", report, True)
        self.assertIn("Event frames absent from MP4: 16", out.getvalue())
        self.assertIn("Frame 117 (preview 4.83334s): Eye.L vertex 113", out.getvalue())
        self.assertIn("video 117 --sheet", out.getvalue())

    def test_blender(self):
        try:
            blender = str(h.blender_path())
        except ValueError:
            self.skipTest("Set BLENDER_BIN for integration test")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            model = root / "fixture.blend"
            raw = root / "samples.json"
            base = [blender, "-b", "--factory-startup", "--disable-autoexec"]
            options = ["-t","4","--python-exit-code","1","--python"]
            def run(args):
                proc = subprocess.run(args, cwd=root, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout[-2000:])
            run(base+options+[str(HERE/"blender/portrait_scan_fixture.py"),"--",str(model)])
            before = scan.digest(model)
            for _ in range(2):
                run(base+[str(model)]+options+[str(SCRIPT),"--",str(raw)])
                data = json.loads(raw.read_bytes())
                events = scan.inspect_metrics(data["metrics"], data["scale"])
                self.assertEqual(sorted(e["frame"] for e in events), [34,52,80])
                self.assertEqual(next(e for e in events if e["frame"] == 34)["vertex"], 2)
                self.assertEqual(scan.digest(model), before)
                self.assertIn(["material","Sample material","image","Sample texture"],
                              data["assets"]["links"])
                if _ == 0:
                    previous = data
                else:
                    self.assertEqual(previous, data)
                raw.unlink()
            run(base+options+[str(HERE/"blender/portrait_scan_fixture.py"),"--","unstable",str(model)])
            proc = subprocess.run(base+[str(model)]+options+[str(SCRIPT),"--",str(raw)],
                                  cwd=root, capture_output=True, timeout=120)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(b"Unstable topology", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
