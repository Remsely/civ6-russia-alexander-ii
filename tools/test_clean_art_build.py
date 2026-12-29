"""Exercise the cleanup boundary in a disposable Git repository."""
from pathlib import Path
import os
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import clean_art_build as cleanup


class CleanupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.build = self.root / "art/build"
        self.build.mkdir(parents=True)
        self.git("init", "--quiet")
        (self.root / ".gitignore").write_text("art/build/\n")
        self.start = time.time()
        settings = patch.multiple(cleanup, ROOT=self.root, BUILD=self.build,
                                  RETIRED_BEFORE=self.start + 3600)
        settings.start()
        self.addCleanup(settings.stop)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True)

    def put(self, rel, data="test"):
        path = self.build / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
        return path

    def preview(self, retired=False):
        with patch.object(time, "time", return_value=self.start + 2 * cleanup.WEEK):
            return cleanup.plan(retired)[1]

    def test_retirement_is_opt_in(self):
        old = "head-v250/anatomy18/skin02/candidate.blend"
        self.put(old)
        self.put("head-v250/harness-runs/check/candidate.blend")
        self.put("head-v250/portrait-detail-review/reviewed/Alexander_II_Head_v250.blend")
        self.put("head-v250/archive/folder/candidate.blend")
        self.put("rebuild-1860s/body-source/body-normalized.blend")
        self.put("rebuild-1860s/brow-refit/final.blend")
        self.put("rebuild-1860s/future/candidate.blend")
        self.put("rebuild-1860s/brow-refit/previous-published/old/portrait.blend")
        self.put("head-v250/anatomy18/skin01/candidate.blend")
        self.put("head-v250/README.md", "[Input](anatomy18/skin01/candidate.blend)")
        self.put("head-v250/source-study12/RESEARCH_hair.blend")
        self.put("head-v250/trial01/RESEARCH_hair.blend")
        self.put("cleanup-links.json", '["head-v250/trial01/RESEARCH_hair.blend"]')
        self.assertEqual(self.preview(), [])
        self.assertEqual([entry[0] for entry in self.preview(True)], [old])

    def test_active_pinned_and_tracked(self):
        self.put("scratch/pinned/.keep")
        self.put("scratch/pinned/a.blend")
        self.put("scratch/busy/a.blend")
        fresh = self.put("scratch/busy/report.txt")
        os.utime(fresh, (self.start, self.start + 2 * cleanup.WEEK))
        tracked = self.put("scratch/active/important.blend")
        self.git("add", "-f", "--", str(tracked))
        self.put("scratch/active/script.py")
        self.assertEqual(cleanup.plan()[1], [])
        self.assertEqual(self.preview(), [])

    def test_retained_reasons_do_not_expand_selection(self):
        from collections import Counter
        prefix = "head-v250/anatomy18/"
        self.put(prefix + "candidate.blend")
        self.put(prefix + "study.blend")
        self.put("head-v250/README.md", "anatomy18/study.blend")
        self.put("cleanup-links.json", '["head-v250/anatomy18/candidate.blend"]')
        kept = Counter()
        with patch.object(time, "time", return_value=self.start + 2 * cleanup.WEEK):
            self.assertEqual(cleanup.plan(True, retained=kept)[1], [])
        self.assertEqual(kept["dependency manifest", "files"], 1)
        self.assertEqual(kept["documented path", "bytes"], 4)

    def test_preview_change_and_retry(self):
        path = self.put("rebuild-1860s/new/scratch/one.blend")
        entries = self.preview()
        self.assertEqual(len(entries), 1)
        preview = cleanup.preview_id(entries)
        path.write_text("changed")
        with self.assertRaises(SystemExit):
            cleanup.apply(self.preview(), preview)
        with self.assertRaises(RuntimeError):
            cleanup.apply(entries, preview)
        self.assertTrue(path.exists())
        entries = self.preview()
        cleanup.apply(entries, cleanup.preview_id(entries))
        self.assertFalse(path.exists())
        self.assertEqual(self.preview(), [])

    def test_multiple_links_and_traversal(self):
        path = self.put("scratch/run/model.blend")
        os.link(path, self.root / "master.blend")
        self.assertEqual(self.preview(), [])
        with self.assertRaises(RuntimeError):
            cleanup.check_directory(self.build / "..")
        with self.assertRaises(RuntimeError):
            cleanup.check_directory(self.root)

    def test_external_link_and_relative_note(self):
        self.put("scratch/review/a.png")
        self.put("scratch/notes/report.md", "[A](../review/a.png)")
        outside = self.root / "source"
        outside.mkdir()
        (outside / "model.blend").write_bytes(b"source")
        self.assertEqual(self.preview(), [])
        try:
            (self.build / "scratch/link").symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        self.assertEqual(self.preview(), [])
        with self.assertRaises(RuntimeError):
            cleanup.check_directory(self.build / "scratch/link")


if __name__ == "__main__":
    unittest.main()
