"""Local, read-only motion hints for a hash-verified portrait preview."""
from bisect import bisect_left
import math
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess


def timestamp(index):
    """First five-decimal time inside this preview frame, never the previous one."""
    return f"{((index*100000 + 11)//12)/100000:.5f}"


def decoder():
    override = os.environ.get("FFMPEG_BIN")
    if override:
        if not Path(override).is_file():
            raise ValueError("FFMPEG_BIN must point to an FFmpeg executable.")
        return Path(override).resolve()
    # imageio's bundled executable works even when the venv interpreter is broken.
    binaries = Path(__file__).resolve().parents[1] / ".venv/Lib/site-packages/imageio_ffmpeg/binaries"
    local = sorted(binaries.glob("ffmpeg-win-*.exe")) if os.name == "nt" else []
    exe = local[-1] if local else shutil.which("ffmpeg")
    if not exe:
        raise ValueError("Video analysis requires FFmpeg. Set FFMPEG_BIN to its executable.")
    return Path(exe).resolve()


def parse_metrics(output):
    rows = re.findall(r"^frame:(\d+)\s+pts:\S+\s+pts_time:(\S+)\s+lavfi\.scd\.mafd=(\S+)",
                      output, re.MULTILINE)
    if len(rows) != 72:
        raise ValueError(f"Expected 72 decoded frames, got {len(rows)}.")
    values = []
    for i, (index, stamp, change) in enumerate(rows):
        if int(index) != i or not math.isclose(float(stamp), i / 12, abs_tol=1e-5):
            raise ValueError(f"Unexpected preview timing at frame {i}. Expected 12 fps.")
        value = float(change)
        if not 0 <= value <= 100:
            raise ValueError("Invalid luma difference.")
        values.append(value)
    return values


def differences(video):
    # Only small metadata crosses the pipe. Decode at most one extra frame to
    # reject an overlong clip, and do not synthesize duplicate frames.
    cmd = [str(decoder()), "-v", "error", "-xerror", "-nostdin", "-protocol_whitelist", "file",
           "-f", "mov", "-threads", "1", "-filter_threads", "1", "-i", str(video),
           "-an", "-sn", "-dn", "-map", "0:v:0", "-vf",
           "extractplanes=y,scdet,metadata=mode=print:key=lavfi.scd.mafd:file=-",
           "-frames:v", "73", "-fps_mode", "passthrough", "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, timeout=30, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise ValueError(f"FFmpeg failed ({proc.returncode}): {proc.stderr.strip()[-400:]}")
    return parse_metrics(proc.stdout)


def run(video: Path, frames: list[int], frame: int | None = None):
    """Caller verifies clip identity and the source frame map before decoding."""
    if frame is not None and not 1 <= frame <= 144:
        raise ValueError("Use a PORTRAIT frame from 1 to 144.")
    changes = differences(video)
    print(f"PORTRAIT preview | 72 frames at 12 fps | mean absolute luma change"
          f" | median {median(changes[1:]):.3f}% | pairs rounded to zero {changes[1:].count(0)}")
    if frame is None:
        print("Largest changes between preview frames. Review hints only.")
        indices = sorted(range(1, len(frames)), key=changes.__getitem__, reverse=True)[:5]
    else:
        i = bisect_left(frames, frame)
        if i == len(frames) or frames[i] != frame:
            print(f"Frame {frame} absent from preview. Inspect in Blender. Nearby samples:")
        indices = range(max(1, i - 2), min(len(frames), i + 4))
    for i in indices:
        print(f"{timestamp(i-1)}-{timestamp(i)}s | frames {frames[i-1]} -> {frames[i]} | {changes[i]:.3f}%")


def sheet(video, frames, frame, out):
    """Export a compact filmstrip in presentation order, without an intermediate sequence."""
    import uuid
    first = max(0, min(bisect_left(frames, frame) - 2, len(frames) - 6))
    out.mkdir(parents=True, exist_ok=True)
    path = out / (uuid.uuid4().hex + ".png")
    cmd = [str(decoder()), "-v", "error", "-xerror", "-nostdin", "-protocol_whitelist", "file",
           "-f", "mov", "-threads", "1", "-filter_threads", "1", "-i", str(video),
           "-an", "-sn", "-dn", "-map", "0:v:0", "-vf",
           f"trim=start_frame={first}:end_frame={first+6},tile=3x2", "-frames:v", "1",
           "-threads", "1", "-update", "1", str(path)]
    subprocess.run(cmd, check=True, timeout=30)
    if not path.is_file():
        raise ValueError("FFmpeg did not produce the sheet.")
    print(f"PORTRAIT frames by row {frames[first:first+6]}: {path}")
