"""Shape the cheek-to-orbit transition and the soft tissue around the chin."""
import bpy
import numpy as np

from facial_pose import coordinates, smoothstep
from portrait_skin import coordinates as front_projection


def refine(body):
    keys = body.data.shape_keys
    adult = keys.key_blocks["Alexander II | Adult facial planes"]
    p = coordinates(adult)
    u, row = front_projection(p)
    origin = coordinates(keys.reference_key)
    delta = np.zeros_like(p)

    def pad(x, z, w, h):
        return np.exp(-.5*(((u-x)/w)**2 + ((row-z)/h)**2))

    # The existing malar ridge projects farther than the portrait in three-quarter.
    # Spread its volume down onto the anterior cheek, away from the lateral crest.
    cheek = -.00175*pad(91,309,21,13) + .00220*pad(59,334,21,25)
    nasolabial = 33 + .48*(row-346) - .0017*(row-346)**2
    vertical = np.exp(-.5*((row-360)/17)**2)
    cheek += vertical*(.0016*np.exp(-.5*((u-nasolabial-9)/6.5)**2)
                       - .00075*np.exp(-.5*((u-nasolabial)/3.9)**2))
    # Keep a full cage loop clear of the rolling lower lid at full closure.
    delta[:,0] = cheek*smoothstep(295,307,row)*(1-smoothstep(382,391,row))

    # Round the paired mentalis pads without moving the centreline sideways.
    # Preserve the lip closure, neck and hair-bearing angle of the mandible.
    chin = smoothstep(417,430,row)*(1-smoothstep(477,486,row))*(1-smoothstep(57,77,u))
    delta[:,0] += chin*(.00021*pad(0,451,10,14) - .00053*pad(22,450,16,15)
                         - .00185*pad(54,456,14,16))
    delta[:,1] = -np.sign(p[:,1]) * chin * .00165*pad(49,458,15,13)
    delta *= smoothstep(.054,.076,p[:,0])[:,None]
    key = body.shape_key_add(name="Alexander II | Cheeks and chin", from_mix=False)
    key.data.foreach_set("co", np.asarray(origin+delta, dtype="f").ravel())
    key.value = 1
    bpy.context.view_layer.update()
