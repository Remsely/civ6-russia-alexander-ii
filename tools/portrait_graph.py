"""Read-only, conservative impact hints for the documented 1860s recipe."""
import ast
from pathlib import Path
import re


# The initial .blend is passed to Blender, outside the script's import graph.
# See art/3d/rebuild_1860s/README.md. Never use these hints to skip a build.
STAGES = {
    "portrait_skin": ("alexander_foundation.blend", "portrait-neutral.blend"),
    "portrait_blink": ("portrait-neutral.blend", "portrait-skin.blend"),
    "scalp_waves": ("portrait-neutral.blend", "scalp-waves.blend"),
    "whiskers_groom": ("portrait-neutral.blend", "whiskers-groom.blend"),
    "lower_dress": ("alexander_foundation.blend", "lower-dress.blend"),
    "tunic_build": ("alexander_foundation.blend", "tunic.blend"),
    "assemble_portrait": ("portrait-skin.blend", "portrait-procedural.blend"),
    "portrait_finish": ("portrait-procedural.blend", "alexander_portrait.blend"),
}
CHECKS = {"portrait_motion_review": "motion", "portrait_blink_review": "blink"}
HEADS = {"heads/front.png", "heads/profile-nose-left.png", "heads/profile-nose-right.png"}
REFERENCES = {
    "portrait_age_registration": HEADS,
    "portrait_complexion_finish": HEADS,
    "portrait_orbit_skin": {"heads/front.png"},
    "portrait_materials": {"heads/front.png"},
    "portrait_figure_registration": {f"uniform/{view}.png" for view in ("front", "left", "right", "back")},
    "assemble_foundation": {"reference-planes.blend"},
    "portrait_finish": {"portrait_finish.npz"},
}


def imports(tree):
    """Imports only occur in statement lists. Do not visit expression subtrees."""
    pending = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                yield node.module.split(".")[0]
            else:
                yield from (alias.name for alias in node.names)
        else:
            for field in ("body", "orelse", "handlers", "finalbody", "cases"):
                pending.extend(getattr(node, field, ()))


def dependencies(src: Path):
    paths = {p.stem: p for p in src.glob("*.py")}
    graph = {}
    for module, path in paths.items():
        code = path.read_bytes()
        try:
            tree = ast.parse(code, filename=str(path))
        except SyntaxError as exc:
            raise ValueError(f"Cannot determine impact: {path.name}:{exc.lineno} {exc.msg}") from exc
        deps = set(imports(tree)) & paths.keys()
        # Literal trace references are hints, including conditional paths.
        deps.update(name.decode() for name in re.findall(rb"""['"](portrait_[\w-]+\.json)['"]""", code))
        deps.update(REFERENCES.get(module, ()))
        graph[module] = deps
    for script, (source, output) in STAGES.items():
        if script in graph:
            # A script may also be imported as a helper. Only its Blender
            # invocation reads the initial scene and creates the output.
            graph[output] = {script, source}
    if "assemble_portrait" in graph:
        graph["portrait-procedural.blend"].update({"scalp-waves.blend", "whiskers-groom.blend",
                                                  "lower-dress.blend", "tunic.blend"})
    if "assemble_foundation" in graph:
        graph["alexander_foundation.blend"] = {"assemble_foundation"}
    for script, test in CHECKS.items():
        if script in graph:
            graph["check " + test] = {script, "alexander_portrait.blend"}
    return graph


def impact(src: Path, module: str):
    graph = dependencies(src)
    path = Path(module.replace("\\", "/"))
    key = path.stem if path.suffix == ".py" else path.name
    known = set(graph).union(*graph.values())
    if key not in known:
        matches = [k for k in known if k.endswith("/" + key)]
        if path.parent.name:
            matches = [k for k in matches if k == path.parent.name + "/" + key]
        if len(matches) > 1:
            raise ValueError("Specify one of: " + ", ".join(sorted(matches)))
        if not matches:
            raise ValueError(f"Unknown module or input: {module}. Assume full rebuild.")
        key = matches[0]
    direct = {k for k, deps in graph.items() if key in deps}
    seen = {key}
    while new := {k for k, deps in graph.items() if deps & seen} - seen:
        seen.update(new)
    stages = [script for script, (_, output) in STAGES.items() if output != key and output in seen]
    checks = [name for name in CHECKS.values() if "check " + name in seen]
    print(f"{key}: {len(direct)} direct, {len(seen)-1} total downstream")
    print("Direct:", (", ".join(sorted(direct)[:8]) or "none") + (" ..." if len(direct) > 8 else ""))
    print("Build stages:", ", ".join(stages) or "none known")
    reviews = sorted(k for k in seen if k.endswith("_review") or (k.startswith("assemble_") and k not in stages))
    if reviews:
        print("Entry points:", ", ".join(reviews))
    if checks:
        print("Recheck:", ", ".join(checks) + (" (after rebuilding)" if stages else ""))
    print("Static hints only. Dynamic paths, custom inputs or unknown dependencies require full rebuild.")
