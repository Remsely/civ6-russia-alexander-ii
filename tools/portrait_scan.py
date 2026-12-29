"""Find short motion discontinuities in an existing portrait. No scene writes."""
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time
import uuid

PARTS = ("Eye.L", "Eye.R", "Mouth | Upper teeth", "Mouth | Tongue")
SCENE = "PORTRAIT"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dependencies(scene, bpy):
    edges = set()
    for obj in scene.objects:
        for slot in obj.material_slots:
            mat = slot.material
            if not mat:
                continue
            edges.add(("object", obj.name, "material", mat.name))
            if mat.use_nodes and mat.node_tree:
                visit_tree(mat.node_tree, ("material", mat.name), edges, set())
    # Blender may also list directories, frame patterns or an output path.
    refs = sorted(set(bpy.utils.blend_paths(absolute=True, packed=True)))
    # Appended libraries leave historical paths even after packing. Check live datablocks.
    data = bpy.data
    external = bool(data.libraries or data.cache_files or data.movieclips or data.volumes or
                    any(im.filepath and not im.packed_file for im in data.images))
    return {"links": sorted(edges), "unpacked_paths": refs, "external_data": external}


def visit_tree(tree, owner, edges, visited):
    if tree.as_pointer() in visited:
        return
    visited.add(tree.as_pointer())
    for node in tree.nodes:
        image = getattr(node, "image", None)
        if image:
            edges.add((*owner, "image", image.name))
            if image.filepath and not image.packed_file:
                edges.add(("image", image.name, "file", image.filepath))
        child = getattr(node, "node_tree", None)
        if child:
            edges.add((*owner, "group", child.name))
            visit_tree(child, ("group", child.name), edges, visited)


def sample(scene, bpy):
    objects = [scene.objects.get(key) for key in PARTS]
    missing = [key for key, obj in zip(PARTS, objects) if not obj or obj.type != "MESH"]
    if missing:
        raise ValueError(f"Expected meshes in {SCENE}: {missing}")
    import numpy as np
    rig = scene.objects.get("Alexander II | Head rig")
    baseline, history, topology = {}, {}, {}
    samples = {key: [] for key in PARTS}
    coordinates = hashlib.sha256()
    for frame in range(1, 145):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        inverse = None
        if rig:
            head = rig.evaluated_get(graph)
            inverse = np.linalg.inv(np.array(head.matrix_world @ head.pose.bones["Head"].matrix))
        for key, obj in zip(PARTS, objects):
            ev = obj.evaluated_get(graph)
            mesh = ev.data
            n = len(mesh.vertices)
            # Indexed connectivity detects count-preserving reindexing too.
            edges = np.empty(len(mesh.edges)*2, dtype=np.int32)
            mesh.edges.foreach_get("vertices", edges)
            signature = (n, len(mesh.polygons), hashlib.sha256(edges).hexdigest())
            if n < 3 or topology.setdefault(key, signature) != signature:
                raise ValueError(f"Unstable topology: {key} at {frame}")
            xyz = np.empty(n*3, dtype=np.float32)
            mesh.vertices.foreach_get("co", xyz)
            matrix = np.array(ev.matrix_world)
            world = xyz.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
            if not np.isfinite(world).all():
                raise ValueError(f"Nonfinite coordinates: {key} at {frame}")
            coordinates.update(world)
            spaces = {"world": world}
            if inverse is not None:
                spaces["head"] = world @ inverse[:3, :3].T + inverse[:3, 3]
            for space, points in spaces.items():
                tag = key, space
                earlier = history.setdefault(tag, [])
                if frame == 1:
                    baseline[tag] = points
                if len(earlier) == 2:
                    first, middle = earlier
                    samples[key].append(peak(first - 2*middle + points, middle, frame-1, space))
                    earlier.pop(0)
                if frame == 144:
                    samples[key].append(peak(points - baseline[tag], points, frame, space))
                earlier.append(points)
    scale = float(np.linalg.norm(baseline["Eye.L","world"].mean(0) -
                                 baseline["Eye.R","world"].mean(0)))
    if not math.isfinite(scale) or scale <= 1e-9:
        raise ValueError("Cannot establish eye separation")
    return dict(metrics=samples, scale=scale, topology=topology,
                coordinates_sha256=coordinates.hexdigest())


def peak(delta, points, frame, space):
    import numpy as np
    squared = np.einsum("ij,ij->i", delta, delta)
    index = int(squared.argmax())
    return dict(frame=frame, space=space, distance=math.sqrt(squared[index]),
                vertex=index, xyz=points[index].tolist())


def inspect_metrics(metrics, scale):
    if set(metrics) != set(PARTS) or not math.isfinite(scale) or scale <= 1e-9:
        raise ValueError("Invalid sampled parts or scale")
    events = []
    for key, rows in metrics.items():
        for space in {"world"} | {r["space"] for r in rows}:
            track = [r for r in rows if r["space"] == space]
            if [r["frame"] for r in track] != list(range(2, 145)):
                raise ValueError("Expected 144 samples per part")
            values = [r["distance"]/scale for r in track]
            if not all(math.isfinite(x) and x >= 0 for x in values):
                raise ValueError("Invalid sampled distance")
            gap = values.pop()
            for i, value in enumerate(values):
                around = values[max(0, i-6):i] + values[i+1:i+7]
                if value > max(.002, 8 * statistics.median(around)) and value >= max(values[max(0, i-1):i+2]):
                    events.append(dict(track[i], part=key, kind="acceleration", score=value))
            if gap > .001:
                events.append(dict(track[-1], part=key, kind="loop_gap", score=gap))
    return sorted(events, key=lambda x: (-x["score"], x["frame"], x["part"], x["space"]))


def pose_keys(scene):
    """Report authored full-weight keys separately from evaluated motion peaks."""
    body = scene.objects.get("Alexander II | Body")
    keys = getattr(getattr(body, "data", None), "shape_keys", None)
    anim = getattr(keys, "animation_data", None)
    action = getattr(anim, "action", None)
    if not action or len(getattr(action, "slots", ())) > 1:
        return {}
    curves = {key.path_from_id("value"): key.name for key in keys.key_blocks}
    peaks = {}
    for curve in getattr(action, "fcurves", ()):
        name = curves.get(curve.data_path)
        if not name or curve.mute:
            continue
        frames = [int(point.co.x) for point in curve.keyframe_points
                  if point.co.y == 1 and point.co.x.is_integer() and 1 <= point.co.x <= 144]
        if frames:
            peaks[name] = frames
    return peaks


def capture(out, reduced=False):
    import bpy
    scene = bpy.data.scenes.get(SCENE)
    if not scene or (scene.frame_start, scene.frame_end) != (1, 144):
        raise ValueError("Expected PORTRAIT with frames 1 to 144")
    if not math.isclose(scene.render.fps / scene.render.fps_base, 24):
        raise ValueError("Expected 24 fps")
    if reduced:
        # Process-local only. The caller verifies every vertex against a full pass.
        for obj in scene.objects:
            if obj.name not in PARTS and obj.type in {"MESH", "CURVE", "CURVES"}:
                obj.hide_viewport = True
                for modifier in obj.modifiers:
                    modifier.show_viewport = False
    bpy.context.window.scene = scene
    raw = {"blender": bpy.app.version_string, "scene": SCENE, "fps": 24,
           "pose_keys": pose_keys(scene), "assets": dependencies(scene, bpy), **sample(scene, bpy)}
    out.write_text(json.dumps(raw, allow_nan=False), encoding="utf-8")


def preview(h, source):
    try:
        _, frames = h.clip_info(source)
        return {f: i/12 for i, f in enumerate(frames)}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def show(report, data, cached):
    from portrait_video import timestamp
    events = data["events"]
    frames = sorted({e["frame"] for e in events})
    print(f"{len(events)} hints on {len(frames)} frames. No pass/fail verdict. "
          f"{'Cached run' if cached else data['mode']}, {data['seconds']}s, peak {data['peak_mib']} MiB")
    print(f"Report: {report}")
    if not data["preview_verified"]:
        print("No matching preview. Inspect the original scene.")
    else:
        missing = sorted({e["frame"] for e in events if e["preview_seconds"] is None})
        if missing:
            print("Event frames absent from MP4:", ", ".join(map(str, missing)))
    if any(e["preview_seconds"] is not None for e in events):
        example = next(e["frame"] for e in events if e["preview_seconds"] is not None)
        print(rf"Nearby images: .\harness.ps1 video {example} --sheet (writes PNG)")
    for frame in frames[:8]:
        group = [e for e in events if e["frame"] == frame]
        stamp = group[0]["preview_seconds"]
        where = "Blender only" if stamp is None else f"preview {timestamp(round(stamp*12))}s"
        print(f"Frame {frame} ({where}): " + ", ".join(
            f"{e['part']} vertex {e['vertex']} {e['kind']} [{e['space']}]" for e in group))


def run(h, args, *, read_only=False):
    model = args.model.resolve(strict=True)
    if model.suffix.lower() != ".blend" or not model.is_relative_to(h.ROOT):
        raise ValueError("Choose a trusted .blend under the project root.")
    if args.show and (args.fresh or args.full):
        raise ValueError("--show cannot be combined with --fresh or --full")
    exe = h.blender_path()
    script = Path(__file__).resolve()
    source, binary, code = digest(model), digest(exe), digest(script)
    mapping = preview(h, source)
    key = hashlib.sha256(str((model, source, binary, code, mapping)).encode()).hexdigest()
    index = h.OUT / ("scan-" + key + ".json")

    def previous():
        try:
            item = h.read(index)
            folder = h.OUT / "runs" / uuid.UUID(item["run"]).hex / "scan"
            report = folder / "report.json"
            data = h.read(report)
            if (item["sha256"] == digest(report) and data["source_sha256"] == source
                    and data["samples_sha256"] == digest(folder / "samples.json")):
                return report, data
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
        return None

    if read_only:
        return previous(), mapping
    if args.show:
        saved = previous()
        if not saved:
            raise ValueError(r"No matching verified report. Run .\harness.ps1 scan")
        show(*saved, True)
        return
    with h.exclusive("scan-" + key):
        saved = None if args.full else previous()
        expected = None
        if saved and not saved[1]["assets"]["external_data"]:
            if not args.fresh:
                show(*saved, True)
                return
            # A reduced pass can only replace an exactly matching full result.
            expected = saved[1]["samples_sha256"]
        h.workers(h.free_gib(), 1)
        index.unlink(missing_ok=True)
        start = time.monotonic()
        queued = 0.
        for reduced in ([True, False] if expected and not args.full else [False]):
            folder = h.OUT / "runs" / uuid.uuid4().hex / "scan"
            folder.mkdir(parents=True)
            raw = folder / "samples.json"
            log = folder / "blender.log"
            cmd = [str(exe), "-b", "--factory-startup", "--disable-autoexec", str(model),
                   "-t", "4", "--python-exit-code", "1", "--python", str(script),
                   "--", str(raw)]
            if reduced:
                cmd.append("--reduced")
            waiting = time.monotonic()
            with h.slot():
                queued += time.monotonic() - waiting
                print(f"Sampling 144 frames. Log: {log}", flush=True)
                try:
                    peak = h.run_blender(cmd, log)
                except ValueError:
                    if not reduced:
                        raise
                    print("Reduced pass failed. Retrying with all modifiers.")
                    continue
            data = h.read(raw)
            if not reduced or digest(raw) == expected:
                break
            print("Sample mismatch. Retrying with all modifiers.")
        if (digest(model), digest(exe), digest(script), preview(h, source)) != (source, binary, code, mapping):
            raise ValueError("Inputs changed during scan. Retry.")
        events = inspect_metrics(data.pop("metrics"), data["scale"])
        for event in events:
            event["preview_seconds"] = mapping.get(event["frame"])
        report = folder / "report.json"
        data.update(source=str(model), source_sha256=source, mode="reduced" if reduced else "full",
                    samples_sha256=digest(raw), seconds=round(time.monotonic()-start-queued, 2),
                    queue_seconds=round(queued, 2),
                    peak_mib=peak, preview_verified=bool(mapping), events=events)
        h.write(report, data)
        h.write(index, {"run": folder.parent.name, "sha256": digest(report)})
        show(report, data, False)


if __name__ == "__main__":
    capture(Path(sys.argv[sys.argv.index("--") + 1]), "--reduced" in sys.argv)
