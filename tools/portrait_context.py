"""Read-only evidence lookup. Traverse local links without running project scripts."""
from collections import defaultdict, deque
from itertools import islice
import re
from types import SimpleNamespace

import portrait_graph
import portrait_scan
from portrait_video import timestamp


def documents(h, query):
    """Only follow Markdown within the portrait documentation, once per file."""
    base = h.ROOT / "art/build/rebuild-1860s"
    todo = deque([h.SRC / "README.md", h.ROOT / "docs/harness.md",
                  h.ROOT / "docs/3d-workflow-lessons.md", h.ROOT / "docs/3d-game-import.md"])
    seen = set()
    hits = []
    terms = query.casefold().split()
    while todo:
        path = todo.popleft()
        if path in seen or not path.is_file() or path.stat().st_size > 512_000:
            continue
        seen.add(path)
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            links = re.findall(r"\]\(([^)#]+)", line)
            evidence = []
            for link in links:
                if ":" in link or link.startswith(("/", "\\")):
                    continue
                target = (path.parent / link).resolve()
                if not target.is_relative_to(base):
                    continue
                if target.suffix == ".md":
                    todo.append(target)
                if target.is_file():
                    evidence.append(target.relative_to(h.ROOT).as_posix())
            plain = re.sub(r"\[([^]]*)\]\([^)]+\)", r"\1", line).strip()
            if plain and all(t in line.casefold() for t in terms):
                start = max(0, plain.casefold().find(terms[0]) - 60)
                if start:
                    start = plain.rfind(" ", 0, start) + 1
                excerpt = ("..." if start else "") + plain[start:start+200]
                if start + 200 < len(plain):
                    excerpt += "..."
                hits.append((path.relative_to(h.ROOT).as_posix(), number, excerpt, evidence))
    return hits


def routes(edges, query):
    """Shortest evidence chain per reachable node, bounded even for cyclic node groups."""
    pending = deque([(query,)])
    seen = {query}
    while pending:
        path = pending.popleft()
        for key in sorted(edges.get(path[-1], ())):
            if key not in seen:
                seen.add(key)
                pending.append((*path, key))
                yield (*path, key)


def frame_info(frame, data, mapping):
    if not 1 <= frame <= 144:
        raise ValueError("Use source frames 1..144")
    location = "no matching MP4"
    if frame in mapping:
        i = round(mapping[frame]*12)
        items = list(mapping)
        location = f"MP4 {timestamp(i)}s | nearby source frames {items[max(0,i-2):i+3]}"
    elif mapping:
        location = "absent from MP4, inspect original scene"
    print(f"PORTRAIT frame {frame} | {location}")
    keys = [name for name, frames in data.get("pose_keys", {}).items() if frame in frames]
    if keys:
        print("Full-weight keys:", ", ".join(keys))
    for e in data["events"]:
        if frame == e["frame"]:
            print(f"{e['part']} vertex {e['vertex']} {e['space']} {e['kind']} score {e['score']:.6g}")
    if frame in mapping:
        print(rf"Nearby images: .\harness.ps1 video {frame} --sheet (writes PNG)")


def run(h, query):
    query = query.strip()
    args = SimpleNamespace(model=h.MODEL, show=True, fresh=False, full=False)
    try:
        saved, mapping = portrait_scan.run(h, args, read_only=True)
    except (OSError, ValueError):
        saved, mapping = None, {}
    data = saved[1] if saved else {}
    if not saved:
        print(r"No verified scan. Run .\harness.ps1 scan for scene evidence.")
    if not query or query.isdecimal():
        if not saved:
            return
        if query:
            frame_info(int(query), data, mapping)
        else:
            print("PORTRAIT | 144 frames | full-weight keyframes (not visibility):")
            for name, frames in data.get("pose_keys", {}).items():
                print(name, ", ".join(str(f) for f in frames))
            events = sorted({e["frame"] for e in data["events"]})
            print("Motion hints:", events, "| absent from MP4:" if mapping else "| no matching MP4",
                  sorted(set(events)-mapping.keys()) if mapping else "")
        print("Source:", saved[0].relative_to(h.ROOT).as_posix())
        return

    assets = defaultdict(set)
    for a, x, b, y in data.get("assets", {}).get("links", []):
        assets[a, x].add((b, y))
    matched = False
    for label, frames in data.get("pose_keys", {}).items():
        if label.casefold() == query.casefold():
            matched = True
            print("Full-weight keys:", label, "| source:", saved[0].relative_to(h.ROOT).as_posix())
            for frame in frames:
                frame_info(frame, data, mapping)
    for node in sorted(set(assets).union(*assets.values())):
        if node[1].casefold() == query.casefold():
            matched = True
            print("Scan:", saved[0].relative_to(h.ROOT).as_posix())
            if node[0] != "object":
                parents = defaultdict(set)
                for parent, links in assets.items():
                    for child in links:
                        parents[child].add(parent)
                for path in islice(routes(parents, node), 4):
                    print(" -> ".join(f"{kind} {name}" for kind, name in reversed(path)))
            for path in islice(routes(assets, node), 8):
                print(" -> ".join(f"{kind} {name}" for kind, name in path))
            if node[0] == "object":
                print("Event frames:", sorted({e["frame"] for e in data["events"] if e["part"] == node[1]}))
    # Prose searches do not require parsing all the portrait scripts.
    name = query.removesuffix(".py")
    if not matched and (name.endswith((".blend", ".json", ".png")) or name.startswith("check ")
                        or any(name == p.stem for p in h.SRC.glob("*.py"))):
        graph = portrait_graph.dependencies(h.SRC)
        edges = defaultdict(set)
        for key, deps in graph.items():
            for dep in deps:
                edges[dep].add(key)
        if name in edges or name in graph:
            matched = True
            print("Static inputs:", ", ".join(sorted(graph.get(name, ()))[:8]) or "none")
            for path in routes(edges, name):
                if path[-1] in ("alexander_portrait.blend", "check motion", "check blink"):
                    print(" -> ".join(path))
    hits = documents(h, query)
    if matched and query.startswith("portrait_"):
        slug = query.removesuffix(".py").removeprefix("portrait_").replace("_", "-")
        related = documents(h, "/" + slug + "/")
        if related:
            print("Related documentation by folder name:")
            hits = related
    for path, number, snippet, links in hits[:3]:
        print(f"{path}:{number} {snippet}")
        if links:
            print("  ->", links[0])
    if not hits and not matched:
        raise ValueError("No exact local evidence. Try a shorter topic, e.g. Eye.L or a module name.")
