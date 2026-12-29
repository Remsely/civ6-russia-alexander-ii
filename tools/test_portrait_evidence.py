"""Regression cases for session-wide job limits, evidence lookup and mesh deltas."""
from contextlib import redirect_stdout, nullcontext
import io
import json
import harness_usage
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

import harness as h
import portrait_context as context
import portrait_delta as delta


@unittest.skipUnless(sys.platform == "win32", "Windows job objects")
class JobTests(unittest.TestCase):
    def test_limit_includes_child_and_slot_can_be_reused(self):
        import harness_worker as worker
        name = "Local\\HarnessTest" + uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "job.log"
            with worker.job(name, 96 << 20) as handle:
                with self.assertRaisesRegex(ValueError, "busy"):
                    with worker.job(name):
                        self.fail("duplicate slot")
                code = "import subprocess,sys;sys.exit(subprocess.call([sys.executable,'-I','-c','buf=bytearray(160<<20)']))"
                with self.assertRaisesRegex(ValueError, "Blender failed"):
                    worker.run(handle, [sys.executable, "-I", "-c", code], log, d, 20)
                self.assertIn(b"MemoryError", log.read_bytes())
            with worker.job(name, 96 << 20) as handle:
                peak = worker.run(handle, [sys.executable, "-I", "-c", "buf=bytearray(8<<20)"], log, d, 20)
                self.assertGreater(peak, 0)
                self.assertIn(b"peak job charge", log.read_bytes())

    def test_timeout_then_release(self):
        import harness_worker as worker
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(subprocess.TimeoutExpired):
                with worker.job(None) as handle:
                    worker.run(handle, [sys.executable, "-I", "-c", "import time;time.sleep(10)"],
                               Path(d)/"timeout.log", d, .25)


class EvidenceTests(unittest.TestCase):
    def test_decimal_boundary(self):
        frames = list(range(72))
        for s, expected in [("5."+"9"*50,71), ("0,"+"3"*50,3), ("0.24"+"9"*50,2)]:
            self.assertEqual(h.frame_at(frames, s), expected)

    def test_cycles_and_shortest_route(self):
        self.assertEqual(list(context.routes({"a":{"b","c"}, "b":{"a","c"}}, "a")),
                         [("a","b"),("a","c")])

    def test_frame(self):
        with redirect_stdout(io.StringIO()) as out:
            context.frame_info(80, {"pose_keys":{"Blink.R":[80]}, "events":[]}, {80:3.25})
        self.assertIn("3.25000s", out.getvalue())
        self.assertIn("Blink.R", out.getvalue())

    def test_local_links_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            src = root / "art/3d/rebuild_1860s"
            src.mkdir(parents=True)
            out = root / "art/build/rebuild-1860s"
            out.mkdir(parents=True)
            (root / "private.md").write_text("needle outside")
            (src / "README.md").write_text("[ok](../../build/rebuild-1860s/local.md) [bad](../../../private.md)")
            (out / "local.md").write_text("needle inside [again](local.md)")
            with patch.object(h,"SRC",src), patch.object(h,"ROOT",root):
                rows = context.documents(h, "needle")
            self.assertEqual(len(rows),1)
            self.assertIn("inside", rows[0][2])

    def test_topic_without_blender_or_parsing_scripts(self):
        with patch.object(context.portrait_scan, "run", side_effect=ValueError("No Blender")), \
                patch.object(context.portrait_graph, "dependencies", side_effect=AssertionError), \
                patch.object(context, "documents", return_value=[("README.md", 2, "text", [])]), \
                redirect_stdout(io.StringIO()) as out:
            context.run(h, "ordinary words")
        self.assertIn("README.md:2 text", out.getvalue())
        self.assertIn("No verified scan", out.getvalue())

    def test_recorded_usage(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            folder = root / "art/build/head-v250/harness-trials/telemetry"
            folder.mkdir(parents=True)
            journal = folder / "trial-pair.jsonl"
            def row(model, status, usage):
                return json.dumps(dict(schema_version=1, trial="pair", model=model,
                                       status=status, token_usage=usage))
            counts = dict(input_tokens=42, cached_input_tokens=20, output_tokens=7,
                          reasoning_output_tokens=3, total_tokens=49)
            journal.write_text("\n".join([row("a","completed",counts),row("a","failed",counts),
                                          row("b","cancelled",None)]))
            with redirect_stdout(io.StringIO()) as out:
                harness_usage.report(root,"pair")
            self.assertIn("total_tokens 98", out.getvalue())
            self.assertIn("output_tokens 14", out.getvalue())
            self.assertIn("input_tokens ? (0/1 recorded)", out.getvalue())
            self.assertIn("'failed': 1", out.getvalue())
            with self.assertRaises(ValueError):
                harness_usage.report(root,"../pair")
            journal.write_text(row("a","completed",counts) + "\n{")
            with self.assertRaises(ValueError):
                harness_usage.report(root,"pair")

    def test_isolated_delta_proof(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            model = root/"a.blend"
            model.write_bytes(b"mock")
            calls = []
            behavior = "same"

            def capture(cmd, log):
                isolated = cmd[-1] == model
                calls.append(isolated)
                if isolated and behavior == "error":
                    raise ValueError("unavailable")
                files = [f"{i}.npy" for i in range(len(delta.POSES))] + ["geometry.json"]
                for name in files:
                    data = b"changed" if isolated and behavior == "different" and name == "3.npy" else b"valid"
                    (log.parent/name).write_bytes(data)
                return 1

            with patch.object(h, "OUT", root/"out"), patch.object(h, "SRC", root), \
                    patch.object(h, "slot", nullcontext), patch.object(h, "run_blender", capture), \
                    redirect_stdout(io.StringIO()):
                original = delta.export(h, model, model, False)
                self.assertEqual(original, delta.export(h, model, model, False))
                delta.export(h, model, model, True)
                self.assertEqual(calls, [False, True])
                for behavior in ("different", "error"):
                    calls.clear()
                    result = delta.export(h, model, model, True)
                    self.assertEqual(calls, [True, False])
                    self.assertEqual(delta.hashes(h, original), delta.hashes(h, result))
                (result/"geometry.json").write_bytes(b"corrupt")
                calls.clear()
                delta.export(h, model, model, True)
                self.assertEqual(calls, [False])

    def test_partial_rust_output(self):
        with patch.object(subprocess,"run",return_value=subprocess.CompletedProcess([],0,"4 0 0 0 0\n","")):
            with self.assertRaisesRegex(ValueError,"comparison failed"):
                list(delta.compare("fake", [Path("a"), Path("b")]))
