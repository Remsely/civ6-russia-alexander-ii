"""Build the mature portrait relief on the fixed, continuous foundation cage."""

import argparse
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from face_sculpt import positions

OUT = HERE.parents[2] / 'art/build/rebuild-1860s/portrait-neutral.blend'
BODY = 'Alexander II | Body'
AGE = 'Alexander II | Adult facial planes'
PORTRAIT = 'Alexander II | Portrait'


def coordinates(p):
    unit = .95*.26291906834/724
    u = abs(p[:, 1])/unit
    row = 362 - ((p[:, 2]-1)/.95 + 1-.88597154617)/(unit/.95)
    return u, row


def age_surface(p, fine=False):
    u, v = coordinates(p)
    delta = np.zeros_like(p)
    side = np.sign(p[:, 1])

    def oval(x, y, w, h):
        return np.exp(-.5*(((u-x)/w)**2+((v-y)/h)**2))

    def stroke(row, thickness, center, length):
        return np.exp(-.5*(((v-row)/thickness)**2 + ((u-center)/length)**2))
    front = np.clip((p[:, 0]-.043)/.025, 0, 1)
    # Orbital hood descends toward the lateral canthus in the archive
    # three-quarter, with heavier medial brow and soft, separate lower pad.
    brow = 247+.0038*(u-53)**2 + .7*side
    bag = 278+9*np.exp(-((u-55)/25)**2)-.10*(u-59)+.6*side
    if fine:
        depth = .00090*stroke(brow+4, 3.7, 62, 23) - .00058*stroke(brow+8, 2.9, 62, 20)
        depth += .00075*stroke(bag+1, 4.4, 63, 23) - .00052*stroke(bag+7, 2.8, 59, 20)
        for i, (slope, row) in enumerate(((.28, 276), (.02, 272), (-.19, 269))):
            depth -= (.00027-i*.000025)*stroke(row+slope*(u-94)+.65*side, 2.1, 101, 9)
        # Fold is broken at the natural bridge between glabella and brow.
        depth -= .00044*oval(9.5, 232, 2.5, 9) - .00034*oval(14, 231, 3.8, 10)
        depth += .00035*oval(11, 391, 6, 3) + .00026*oval(18, 409, 11, 4)
    else:
        depth = .0026*stroke(brow, 7.5, 55, 31) + .0017*oval(15, 239, 14, 12)
        depth -= .00125*oval(79, 257, 23, 7)
        depth += .00148*stroke(bag, 6.0, 61, 24) - .00064*stroke(bag+11, 5.4, 54, 18)
        depth += .0020*oval(84, 309, 28, 14) - .00185*oval(94, 349, 23, 20)
        depth += .0011*oval(62, 377, 19, 24) + .00095*oval(53, 413, 12, 12)
        depth -= .00076*oval(54, 396, 6, 13)
        depth += .0009*oval(18, 450, 30, 13) + .00060*oval(35, 174, 46, 27)
        depth -= .00065*oval(0, 251, 13, 11)
        # Leave the core vermilion contact and eye sphere exactly where the
        # foundation placed them. The adjacent pads carry the expression.
        delta[:, 2] = front*(-.00145*stroke(brow, 7, 62, 24) + .0004*oval(83, 306, 26, 18))
    delta[:, 0] = depth*front
    return delta


def build(output):
    body = bpy.data.objects[BODY]
    ref = body.data.shape_keys.key_blocks[PORTRAIT]
    key = body.shape_key_add(name=AGE, from_mix=False)
    key.relative_key = ref
    p = np.array([v.co[:] for v in ref.data])
    key.data.foreach_set('co', (p+age_surface(p)).astype('f').ravel())
    key.value = 1
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    multires = next(m for m in body.modifiers if m.type == 'MULTIRES')
    multires.levels = multires.render_levels
    graph.update()
    mesh = bpy.data.meshes.new_from_object(body.evaluated_get(graph))
    p = positions(mesh)
    target = bpy.data.objects.new('Secondary orbital relief transfer', mesh)
    bpy.context.scene.collection.objects.link(target)
    mesh.vertices.foreach_set('co', (p+age_surface(p, True)).astype('f').ravel())
    mesh.update()
    bpy.ops.object.select_all(action='DESELECT')
    target.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    graph.update()
    result = bpy.ops.object.multires_reshape(modifier=multires.name)
    if 'FINISHED' not in result:
        raise RuntimeError(result)
    bpy.data.objects.remove(target, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()), compress=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=OUT)
    options = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    build(options.out)
