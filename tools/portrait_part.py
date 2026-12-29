"""Direct Sculta prototyping. Only bounded numeric profiles reach the engine."""
from collections import Counter
import math
import uuid

BINARY_SHA = "880262faa50a498caff728506f234a1b22a87255904554f1aca8c0a3c4acc688"


def recipe(profile, sides):
    if type(sides) is not int or not 3 <= sides <= 128:
        raise ValueError("Choose 3..128 sides")
    if not isinstance(profile, list) or not 2 <= len(profile) <= 128:
        raise ValueError("Expected 2..128 [radius, height] pairs in mm")
    for pair in profile:
        if (not isinstance(pair, list) or len(pair) != 2 or
                not all(type(v) in (float, int) and -10000 <= v <= 10000 for v in pair)
                or pair[0] < .001):
            raise ValueError("Use finite mm coordinates, radius >= 0.001 and absolute values <= 10000")
    if profile[-1][1] <= profile[0][1]:
        raise ValueError("End above the base")
    points = [[0, profile[0][1]], *profile, [0, profile[-1][1]]]
    segments = list(zip(points, points[1:]))

    def orient(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1])

    for i, (a, b) in enumerate(segments):
        if math.dist(a, b) < .00001:
            raise ValueError("Profile points too close")
        if i and orient(segments[i-1][0], a, b) == 0:
            previous = segments[i-1][0]
            if sum((x-y)*(z-y) for x, y, z in zip(previous, a, b)) > 0:
                raise ValueError("Overlapping profile segments")
        for c, d in segments[i+2:]:
            if any(max(a[k], b[k]) < min(c[k], d[k]) or max(c[k], d[k]) < min(a[k], b[k])
                   for k in (0, 1)):
                continue
            if (orient(a, b, c)*orient(a, b, d) <= 0 and orient(c, d, a)*orient(c, d, b) <= 0):
                raise ValueError("Self-intersecting section")
    text = ",".join(f"({r:.9f},{z:.9f})" for r, z in points)
    return f"part = revolve([{text}],segs={sides})\n"


def verify(path, profile, sides):
    vertices, faces = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("v "):
            vertices.append(tuple(map(float, line.split()[1:])))
        elif line.startswith("f "):
            faces.append(tuple(int(v.split("/")[0]) - 1 for v in line.split()[1:]))
    if len(vertices) != len(profile)*sides + 2 or len(faces) != (len(profile)+1)*sides:
        raise ValueError("Unexpected Sculta mesh size")
    expected = [(0., 0., profile[0][1])]
    for radius, z in profile:
        expected.extend((radius*math.cos(math.tau*i/sides), radius*math.sin(math.tau*i/sides), z)
                        for i in range(sides))
    expected.append((0., 0., profile[-1][1]))
    for a, b in zip(vertices, expected, strict=True):
        if len(a) != 3 or not math.dist(a, b) <= 1e-6:
            raise ValueError("Sculta did not preserve the profile in mm")
    edges = Counter()
    for face in faces:
        if (len(face) not in (3, 4) or min(face) < 0 or max(face) >= len(vertices)
                or len(set(face)) != len(face)):
            raise ValueError("Bad face indices")
        edges.update(zip(face, face[1:] + face[:1]))
    if any(n != 1 or edges[b, a] != 1 for (a, b), n in edges.items()):
        raise ValueError("Open or inconsistent surface")
    return vertices, faces


def run(h, args):
    import sys
    if sys.platform != "win32":
        raise ValueError("This Sculta build needs Windows x64")
    import harness_worker
    source = args.profile.resolve(strict=True)
    if not source.is_relative_to(h.ROOT) or source.suffix.lower() != ".json" or source.stat().st_size > 32768:
        raise ValueError("Choose a JSON profile inside this checkout, up to 32 KiB")
    profile = h.read(source)
    script = recipe(profile, args.sides)
    exe = h.OUT / "bin/sculta.exe"
    if not exe.is_file() or h.sha(exe) != BINARY_SHA:
        raise ValueError("Verified Sculta unavailable. See docs/harness-direct-rust.md")
    folder = h.ROOT / "art/build/scratch" / ("part-" + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    (folder / "part.sculta").write_text(script, encoding="ascii")
    cmd = [exe, "eval", "--strict", "--out", "part.obj"]
    if args.preview:
        cmd.extend(["--render", "preview.png", "--size", "512"])
    with harness_worker.job(None, 512 << 20) as handle:
        peak = harness_worker.run(handle, [*cmd, "part.sculta"], folder / "sculta.log", folder, 20, label="Sculta")
    vertices, faces = verify(folder / "part.obj", profile, args.sides)
    print(f"Sculta | {len(vertices)} vertices, {len(faces)} faces | closed, Z up, mm | peak {peak} MiB")
    print(folder / "part.obj")
    if args.preview:
        if not (folder / "preview.png").is_file():
            raise ValueError("Missing Sculta preview")
        print(folder / "preview.png")
