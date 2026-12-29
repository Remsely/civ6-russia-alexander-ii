"""Add editable independent blink keys to the neutral portrait cage."""

import argparse
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from portrait_skin import AGE, BODY

OUT = HERE.parents[2]/'art/build/rebuild-1860s/portrait-skin.blend'
# Front projection of the left orbital rim from the fixed cage (41,666.67
# pixels/H). Mirrored evaluation at the corresponding right-eye centre.
U = np.array([292, 318, 343, 377, 403, 470, 550, 650, 686, 816, 925, 970, 982])
UPPER = np.array([453, 427, 408, 386, 356, 310, 277, 274, 277, 310, 359, 400, 430])
LOWER = np.array([453, 456, 457, 457, 459, 465, 486, 504, 511, 516, 489, 463, 430])


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return t*t*(3-2*t)


def pose(p, centre, side, compression=.86, lead=.0023, slope=-.8, pad=.0004,
         lateral_shear=.32, lower_share=.75):
    x, y, z = p.T
    dx = x-centre[0]
    u = 625 + side*(y-centre[1])/.000024
    hi = centre[2]+(375-np.interp(u, U, UPPER))*.000024
    lo = centre[2]+(375-np.interp(u, U, LOWER))*.000024
    gap = np.maximum(hi-lo, .000001)
    t = np.clip((z-lo)/gap, 0, 1)
    seam = lo+.22*gap
    # The upper tarsus covers most of the iris, the lower tarsus rises
    # slightly. The angular margins taper to a stationary canthus.
    w = smooth(-.0025, .0016, dx)*smooth(280, 327, u)*(1-smooth(960, 997, u))
    w *= 1-smooth(.0068, .0084, side*(y-centre[1]))*(1-smooth(.0016, .0038, dx))
    above = np.maximum(z-hi, 0)
    below = np.maximum(lo-z, 0)
    w *= np.exp(-.5*((above/.0042)**2+(below/.0036)**2))
    edge_z = lo+t*gap
    dz = compression*(seam-edge_z)*w
    # Keep the outer surface over the globe while rotating through the
    # neutral angle. Preserve the skin's pre-existing distance to the eye.
    new_z = z+dz
    radial = dx*dx+(z-centre[2])**2
    new_dx = np.sqrt(np.maximum(dx*dx*.30, radial-(new_z-centre[2])**2))
    out = p.copy()
    out[:, 2] = new_z
    out[:, 0] += np.where(dx > 0, (new_dx-dx)*np.minimum(w*4, 1), 0)
    out[:, 0] += (lead*t+pad)*w
    transverse = (y-centre[1])**2+(seam-centre[2])**2
    front = centre[0]+np.sqrt(np.maximum(.000001, .00837**2-transverse))
    shear = .0023*np.tanh((out[:, 0]-front)/.0023)
    lateral = smooth(.0027, .0068, side*(y-centre[1]))
    out[:, 2] += w*(slope-lateral_shear*lateral*(lower_share+(1-lower_share)*t)) * \
        shear*np.exp(-.5*((above/.0025)**2+(below/.0024)**2))
    # Once unfolded, the tarsal plate follows the rounded anterior globe.
    # Retain the separation of inner and outer skin while reducing the
    # prominence of the crease left by the open lid.
    radius2 = .00837**2-(y-centre[1])**2-(out[:, 2]-centre[2])**2
    shell = centre[0]+np.sqrt(np.maximum(.000001, radius2))+.00125
    plate = .45*smooth(.001, .0045, dx)*smooth(.000002, .000017, radius2)
    plate *= np.exp(-.5*((out[:, 2]-seam-.0013)/.0031)**2)
    plate *= smooth(430, 530, u)*(1-smooth(870, 985, u))
    out[:, 0] += plate*(shell-out[:, 0])
    outer = np.exp(-.5*(((side*(y-centre[1])-.0077)/.0012)**2+((out[:, 2]-seam)/.0016)**2))
    out[:, 0] += .0010*outer*smooth(.0018, .0034, dx)
    return out


def build(out):
    b = bpy.data.objects[BODY]
    adult = b.data.shape_keys.key_blocks[AGE]
    if adult.value != 1 or any(key.name.startswith("Blink.") for key in b.data.shape_keys.key_blocks):
        raise ValueError("Expected the mature neutral portrait without blink controls")
    p = np.array([v.co[:] for v in adult.data])
    for side, s in [('L', 1), ('R', -1)]:
        c = np.array(bpy.data.objects['Eye.'+side].location)
        key = b.shape_key_add(name='Blink.'+side, from_mix=False)
        key.relative_key = adult
        # The original donor preserves small left/right differences at the
        # lateral canthi. Match the measured neutral rims independently.
        settings = (.86, .0023, -.8, .0004, .32, .75) if s > 0 else (.87054, .0024501, -.92653, .0004423, .07231, .84544)
        posed = pose(p, c, s, *settings)
        key.data.foreach_set('co', posed.astype('f').ravel())
        key.value = 0
    from portrait_lid_contact import bake_contact
    bake_contact(b)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out.resolve()), compress=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, default=OUT)
    args = cli.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    build(args.out)
