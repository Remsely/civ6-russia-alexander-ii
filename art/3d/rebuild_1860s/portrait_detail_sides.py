"""Refine the lower rear sideburn sweep without disturbing moustache contacts."""
import numpy as np
from facial_pose import coordinates, smoothstep
from portrait_groom_registration import write_offset, retain_shaft_spacing
from whisker_contact import strand_layout

MARK = '1860s | Lower sideburn profile'

def apply(work):
    """Offset free shafts in rest coordinates and preserve all expression keys."""
    body = work.objects['Alexander II | Body']
    if body.get(MARK):
        return
    for obj in work.collection.children['Whiskers'].all_objects:
        if not obj.name.startswith('Side whiskers.'):
            continue
        matrix = np.asarray(obj.matrix_world)
        local = coordinates(obj.data.shape_keys.reference_key)
        points = local @ matrix[:3, :3].T + matrix[:3, 3]
        starts, counts, owners, arc = strand_layout(obj, points)
        x, _, z = points.T
        # Keep follicles fixed and fade before the forward moustache overlap.
        gate = (smoothstep(.001, .006, arc) * (1 - smoothstep(.057, .069, x))
                * (1 - smoothstep(.858, .873, z)))
        delta = np.zeros_like(points)
        delta[:, 0] = .0014 * gate
        write_offset(obj, retain_shaft_spacing(points, delta, starts, owners))
    body[MARK] = True



