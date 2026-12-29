"""Boundary checks for portable Rust tools, disk usage and animation sampling."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import hashlib
import zipfile

import clean_art_build as cleanup
import harness as h
import portrait_probe as probe
import portrait_rust as rust
from rust_lab import bench_surfaces


class PortableTools(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root/"bin"
        self.pack = self.root/"tools.zip"
        pins = {k: hashlib.sha256(k.encode()).hexdigest() for k in ("a.exe", "LICENSE")}
        self.enterContext(patch.object(rust, "PINS", pins))

    def bundle(self, wrong=False, extra=False):
        with zipfile.ZipFile(self.pack, "x") as archive:
            archive.writestr("a.exe", b"a.exe")
            archive.writestr("LICENSE", b"wrong" if wrong else b"LICENSE")
            if extra:
                archive.writestr("../escaped", b"extra")

    def test_restore_twice(self):
        self.bundle()
        rust.install(self.folder, self.pack)
        rust.install(self.folder, self.pack)
        self.assertEqual((self.folder/"a.exe").read_bytes(), b"a.exe")

    def test_bad_hash_before_install(self):
        self.bundle(wrong=True)
        with self.assertRaisesRegex(ValueError, "Unverified"):
            rust.install(self.folder, self.pack)
        self.assertFalse(self.folder.exists())

    def test_extra_member(self):
        self.bundle(extra=True)
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            rust.install(self.folder, self.pack)
        self.assertFalse((self.root/"escaped").exists())

    def test_preserve_existing(self):
        self.bundle()
        self.folder.mkdir()
        (self.folder/"LICENSE").write_text("local")
        with self.assertRaisesRegex(ValueError, "Unverified"):
            rust.install(self.folder, self.pack)
        self.assertFalse((self.folder/"a.exe").exists())
        self.assertEqual((self.folder/"LICENSE").read_text(), "local")

    def test_surface_copies_transient_on_failure(self):
        source = self.root/"model.blend"
        source.write_bytes(b"untouched")

        def fail(original, work, reports):
            work.mkdir(parents=True)
            (work/"copy.blend").write_bytes(b"temporary")
            raise ValueError("simulated failure")

        with patch.object(bench_surfaces, "capture", fail), patch.object(h, "ROOT", self.root), \
                patch.object(h, "MODEL", source), self.assertRaisesRegex(ValueError, "simulated"):
            bench_surfaces.run(source)
        self.assertFalse(list(self.root.rglob("copy.blend")))
        self.assertEqual(source.read_bytes(), b"untouched")

    def test_weekly_preview_no_removal(self):
        build = self.root/"art/build"
        out = build/"harness"
        out.mkdir(parents=True)
        with patch.multiple(cleanup, ROOT=self.root, BUILD=build), patch.object(h, "OUT", out), \
                patch.object(cleanup, "audit") as audit, patch.object(cleanup, "apply") as delete:
            cleanup.weekly(out)
            cleanup.weekly(out)
            audit.assert_called_once_with(brief=True)
            delete.assert_not_called()

    def test_failed_weekly_preview_retries(self):
        build = self.root/"art/build"
        out = build/"harness"
        out.mkdir(parents=True)
        manifest = build/"cleanup-links.json"
        manifest.write_bytes(b"null")
        with patch.multiple(cleanup, ROOT=self.root, BUILD=build), patch.object(h, "OUT", out):
            cleanup.weekly(out)
            self.assertFalse((out/"storage-preview").exists())
            manifest.write_bytes(b"[]")
            cleanup.weekly(out)
            self.assertTrue((out/"storage-preview").exists())

    def test_duplicate_report_excludes_hard_links(self):
        import os
        import io
        build = self.root/"art/build"
        build.mkdir(parents=True)
        data = bytes(1 << 20)
        for name in ("first", "second", "shared"):
            (build/name).write_bytes(data)
        os.link(build/"shared", build/"linked")
        with patch.multiple(cleanup, ROOT=self.root, BUILD=build), patch("sys.stdout", new=io.StringIO()) as log:
            cleanup.audit(duplicates=True)
            self.assertIn("2 copies: first | second", log.getvalue())
            self.assertEqual(len(list(build.iterdir())), 4)


class Eyelids(unittest.TestCase):
    def test_skipped_closure(self):
        rows = [[0,0] for _ in range(144)]
        rows[77:80] = [[.25,0],[.75,0],[1,0]]
        self.assertEqual(list(probe.sampling(rows, [77,80])), [("L",77,80,[0,.25,.75,1],.5)])

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            list(probe.sampling([], [77,80]))

    def test_invalid_frame(self):
        with self.assertRaises(ValueError):
            list(probe.sampling([[0,0]]*144, [80,77]))
