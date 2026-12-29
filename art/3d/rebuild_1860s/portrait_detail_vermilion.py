"""Shape the vermilion bow and taper while keeping the wet contact stable."""

import numpy as np

from facial_pose import smoothstep
from portrait_detail_midface import attach_field
from portrait_skin import coordinates


NAME = "Alexander II | Vermilion bow"
PIXEL = .2497731149 / 724


def displacement(points):
    x, y, z = points.T
    u, row = coordinates(points)

    def bell(value, center, spread):
        return np.exp(-.5 * ((value-center)/spread)**2)

    side = np.abs(y)
    seam = .87904 + .00048 * np.exp(-((side - .006) / .005)**2)
    seam -= .00175 * (side / .018)**2
    outside = smoothstep(.00075, .00250, np.abs(z-seam))
    shell = smoothstep(-.0042, -.0012, x - (.100 - .009*(side/.017)**2))
    shell *= outside * (1 - smoothstep(43, 53, u))
    upper = bell(row, 387, 5.0) * smoothstep(371, 378, row)
    upper *= 1 - smoothstep(396, 399, row)
    lower = bell(row, 408, 5.1) * smoothstep(400, 403, row)
    lower *= 1 - smoothstep(416, 424, row)

    # Lift the two upper peaks and taper the outside of the bow toward the
    # commissures. The lower lip turns out centrally, with a rising side wing.
    upper_row = (-1.3*bell(u, 0, 4.6) - 4.7*bell(u, 12.5, 7.8)
                 + 6.3*smoothstep(21, 46, u))
    lower_row = 2.9*bell(u, 0, 18) - 2.3*smoothstep(16, 43, u)
    depth = upper*(.00032*bell(u, 13, 9) - .00022*bell(u, 0, 4.4))
    depth += lower*(.00028*bell(u, 5, 14) - .00029*bell(u, 38, 9))
    delta = np.zeros_like(points)
    delta[:, 0] = shell*depth
    delta[:, 2] = -PIXEL*shell*(upper*upper_row + lower*lower_row)
    return delta


def apply(work):
    attach_field(work, NAME, displacement)
