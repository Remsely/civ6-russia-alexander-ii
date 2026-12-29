# Measure BVH overlap of deformed mesh pairs at the loaded frame and selected animation frames.
# Omitting --motion keeps the action and pose from the saved scene. Overlap includes intended contacts.
import bpy, os, sys, argparse, json
from itertools import combinations
from pathlib import Path
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ap = argparse.ArgumentParser(prog='clash.py')
ap.add_argument('--scene')
ap.add_argument('--motion')
ap.add_argument('--frames', default='')
ap.add_argument('--min', type=int, default=1, help='report pairs with at least this many crossing triangles')
ap.add_argument('--pair', nargs=2, action='append', metavar=('MESH_A', 'MESH_B'),
                help='compare only the named rendered mesh pair (repeatable)')
ap.add_argument('--json', type=Path, help='write sampled frame and overlap counts, including zero counts')
args = ap.parse_args(argv)

sc = bpy.data.scenes[args.scene] if args.scene else bpy.context.scene
if bpy.context.window:
    bpy.context.window.scene = sc
rig = next((o for o in sc.objects if o.type == 'ARMATURE'), None)
if args.motion and rig:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import motion
    motion.apply(sc, rig, args.motion)
meshes = {o.name: o for o in sc.objects if o.type == 'MESH' and not o.hide_render}
if args.pair:
    pairs = []
    for first, second in args.pair:
        missing = [name for name in (first, second) if name not in meshes]
        if missing:
            ap.error('unknown or hidden rendered mesh: ' + ', '.join(missing))
        if first == second:
            ap.error('--pair requires two different meshes: ' + first)
        pair = tuple(sorted((first, second)))
        if pair in pairs:
            ap.error('duplicate pair: ' + ' x '.join(pair))
        pairs.append(pair)
    names = sorted({name for pair in pairs for name in pair})
else:
    names = sorted(meshes)
    pairs = list(combinations(names, 2))


def trees():
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for name in names:
        o = meshes[name]
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            coords = [ev.matrix_world @ v.co for v in me.vertices]
            out[name] = BVHTree.FromPolygons(coords, [tuple(p.vertices) for p in me.polygons])
        finally:
            ev.to_mesh_clear()
    return out


frames = [None] + [int(f) for f in args.frames.split(',') if f]
loaded_frame = sc.frame_current
anim = rig.animation_data if rig else None
action = anim.action if anim else None
table = {}
all_counts = {pair: [] for pair in pairs} if args.json else None
for f in frames:
    if f is not None:
        sc.frame_set(f)
    t = trees()
    for a, b in pairs:
        n = len(t[a].overlap(t[b]))
        if n:
            table.setdefault((a, b), {})[f] = n
        if all_counts is not None:
            all_counts[a, b].append(n)
if all_counts is not None:
    report = {
        'source': bpy.data.filepath,
        'scene': sc.name,
        'motion_source': 'generated' if args.motion else 'saved',
        'action': action.name if action else None,
        'samples': [{'kind': 'loaded', 'frame': loaded_frame}]
                   + [{'kind': 'requested', 'frame': f} for f in frames[1:]],
        'pairs': [{'meshes': pair, 'overlap_pairs': counts} for pair, counts in all_counts.items()],
        'limits': 'Sampled BVH polygon overlaps include intended contacts. They do not measure gap, depth or self-collisions.',
    }
    args.json.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
if args.pair:
    sys.stdout.reconfigure(encoding='utf-8')
print('CLASH_BEGIN')
cols = ['f%d*' % loaded_frame if args.pair else 'rest'] + ['f%d' % f for f in frames[1:]]
width = max(44, max((len(' x '.join(pair)) for pair in pairs), default=0)) if args.pair else 44
if args.pair:
    print('* Loaded scene frame' + (' after applying the generated motion' if args.motion else ' of the saved clip'))
print(f'{"pair":<{width}} ' + ' '.join('%6s' % c for c in cols))
for (a, b), row in sorted(table.items(), key=lambda kv: -max(kv[1].values())):
    if max(row.values()) < args.min:
        continue
    name = (a + ' x ' + b)[:width]
    print(f'{name:<{width}} ' + ' '.join('%6d' % row.get(f, 0) for f in frames))
print('CLASH_END')
