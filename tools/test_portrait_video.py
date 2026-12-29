"""Preview diagnostics without Blender or project assets."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import portrait_video as video


class TestVideo(unittest.TestCase):
    def test_printed_times_roundtrip(self):
        import harness
        for i in range(72):
            self.assertEqual(harness.frame_at(list(range(72)), video.timestamp(i)), i)

    def test_timing_and_length(self):
        data = "".join(f"frame:{i} pts:{i * 1024} pts_time:{i / 12:.6f}\n"
                       "lavfi.scd.mafd=0.123\n" for i in range(72))
        self.assertEqual(video.parse_metrics(data), [.123] * 72)
        for invalid in ("", data * 2, data.replace("0.083333", "0.0835"),
                        data.replace("0.123", "nan"), data.replace("frame:1 ", "frame:2 ")):
            with self.assertRaises(ValueError):
                video.parse_metrics(invalid)

    @patch.object(video, "differences")
    def test_window(self, decode):
        frames = list(range(1, 145, 2))
        frames[39], frames[-1] = 80, 144
        decode.return_value = [0] * 39 + [10] + [0] * 32
        for frame, expected in [(None, "3.16667-3.25000s | frames 77 -> 80 | 10.000%"),
                                (79, "Frame 79 absent"), (80, "frames 80 -> 81"),
                                (1, "frames 1 -> 3"), (144, "frames 141 -> 144")]:
            with redirect_stdout(StringIO()) as out:
                video.run(Path("test.mp4"), frames, frame)
            self.assertIn(expected, out.getvalue())
        decode.reset_mock()
        with self.assertRaises(ValueError):
            video.run(Path("test.mp4"), frames, 145)
        decode.assert_not_called()

    def test_flash(self):
        try:
            exe = video.decoder()
        except ValueError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flash.mp4"
            subprocess.run([str(exe), "-v", "error", "-nostdin", "-f", "lavfi",
                            "-i", "color=black:s=64x64:r=12:d=6", "-vf",
                            "drawbox=color=white:t=fill:enable='eq(n,39)'",
                            "-threads", "1", "-c:v", "mpeg4", str(path)], timeout=15, check=True)
            values = video.differences(path)
            self.assertEqual([i for i, x in enumerate(values) if x > 80], [39, 40])
            self.assertEqual(values.count(0), 70)
            with redirect_stdout(StringIO()):
                video.sheet(path, list(range(1,145,2)), 144, Path(folder))
            png = next(Path(folder).glob("*.png")).read_bytes()
            self.assertEqual(int.from_bytes(png[16:20], "big"), 192)
            self.assertEqual(int.from_bytes(png[20:24], "big"), 128)


if __name__ == "__main__":
    unittest.main()
