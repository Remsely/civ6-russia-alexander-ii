"""Protect the distinction between observed memory, provenance and live inputs."""
from contextlib import redirect_stdout
import io
import struct
import threading
import unittest
from unittest.mock import patch

import portrait_archive_scan as archive
import portrait_vram as vram


class ArchiveTests(unittest.TestCase):
    def stream(self, *pairs):
        data = bytearray(b"BLENDER-v405")
        for code, payload in (*pairs, (b"ENDB", b"")):
            data.extend(struct.pack("<4sIQII", code, len(payload), 0, 0, 1))
            data.extend(payload)
        return io.BytesIO(data)

    def test_weak_reference_is_not_a_library(self):
        path = b"//trial.blend\0"
        stream = self.stream((b"ME", b"Mesh"), (b"DATA", path), (b"LI", path))
        self.assertEqual(archive.references(stream), [
            ("LI", "id", "//trial.blend"), ("ME", "data", "//trial.blend")])

    def test_incomplete_or_unknown(self):
        with self.assertRaises((ValueError, struct.error)):
            archive.references(io.BytesIO(b"BLENDER-v405"))
        with self.assertRaises(ValueError):
            archive.references(self.stream((b"LI", b"\0\0")))
        with self.assertRaises(ValueError):
            archive.references(io.BytesIO(b"BLENDER17-01"))

    def test_relative_paths_do_not_escape(self):
        here = archive.c.ROOT/"art/build/draft/test.blend"
        self.assertEqual(archive.target(here, "//../source.blend"),
                         archive.c.ROOT/"art/build/source.blend")
        self.assertIsNone(archive.target(here, "//../../../../outside.blend"))

    def test_trials_have_no_deletion_mode(self):
        trial = archive.H+"anatomy18/temples01/candidate.blend"
        self.assertEqual(archive.role(trial, False, False, True)[0], "Закрытая проба")
        self.assertEqual(archive.role(trial, False, False, False)[0], "История")
        self.assertEqual(archive.role(trial, True, False, True)[0], "Сохранить")
        self.assertEqual(archive.role(trial, False, True, True)[0], "Не проверено")
        self.assertEqual(archive.role(archive.R+"infraorbital/alexander_lower_eyelids.blend",
                                      False, False, True)[1], "Откат портрета")


class MemoryTests(unittest.TestCase):
    def test_preserve_blender_arguments(self):
        cmd = ["blender", "-b", "--factory-startup", "--disable-autoexec", "scene.blend",
               "--python-exit-code", "1", "--python", "worker.py", "--", "source", "out"]
        modified = vram.instrument(cmd)
        self.assertEqual(modified[:4], cmd[:4])
        self.assertEqual(modified[6:11], cmd[4:9])
        self.assertEqual(modified[11:13], modified[4:6])
        self.assertEqual(modified[-3:], cmd[-3:])

    def test_missing_adapter_is_not_zero_usage(self):
        ready = threading.Event()
        with patch.object(vram, "adapters", return_value=[]), redirect_stdout(io.StringIO()) as log:
            vram.sample(threading.Event(), ready)
        self.assertTrue(ready.is_set())
        self.assertIn("unavailable", log.getvalue())
        self.assertNotIn("peak=0", log.getvalue())

    def test_sample_reports_bytes_and_releases(self):
        stop = threading.Event()
        stop.set()
        with patch.object(vram, "adapters", return_value=[("test", 42)]), \
                patch.object(vram, "usage", return_value=7340032), \
                patch.object(vram, "call") as release, redirect_stdout(io.StringIO()) as log:
            vram.sample(stop, threading.Event())
        release.assert_called_once_with(42, 2, [])
        self.assertIn("peak=7340032 bytes", log.getvalue())
