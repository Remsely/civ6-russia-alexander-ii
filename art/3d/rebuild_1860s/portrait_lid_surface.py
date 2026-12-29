"""Anatomical coordinates of the palpebral margin on the subdivided cage."""
from collections import defaultdict
import heapq

import numpy as np

LEFT_RIM = [6700, 6696, 6697, 6698, 7629, 6702, 7908, 6729, 7887, 6694, 7290,
            6693, 6692, 7288, 6691, 7384, 6703, 6699, 7938, 6731, 7387, 6701, 6695, 7286]
RIGHT_RIM = [1567, 1563, 1564, 1565, 2495, 1569, 2774, 1596, 2753, 1561, 2157,
             1560, 1559, 2155, 1558, 2251, 1570, 1566, 2804, 1598, 2254, 1568, 1562, 2153]


def lid_coordinates(p, edges, centre, side, *, subdivision=2):
    """Trace the subdivided 24-edge rim and measure wet and dry sides intrinsically."""
    rel = p-centre
    nearby = (abs(rel[:, 1]) < .024) & (abs(rel[:, 2]) < .024) & (rel[:, 0] > -.016)
    local = edges[nearby[edges].all(1)]
    adj = defaultdict(list)
    for (a, b), length in zip(local, np.linalg.norm(p[local[:, 0]]-p[local[:, 1]], axis=1)):
        adj[a].append((b, length))
        adj[b].append((a, length))
    coarse = LEFT_RIM if side == 1 else RIGHT_RIM
    divisions = 1 << subdivision
    ring = []
    for i, j in zip(coarse, coarse[1:]+coarse[:1]):
        layer = {i: ([i], 0.)}
        for _ in range(divisions):
            nxt = {}
            for a, (path, cost) in layer.items():
                for b, length in adj[a]:
                    if b in path:
                        continue
                    score = cost+length
                    if b not in nxt or score < nxt[b][1]:
                        nxt[b] = (path+[b], score)
            layer = nxt
            if j in nxt:
                break
        if j not in layer or len(layer[j][0]) != divisions + 1:
            raise RuntimeError('Unexpected subdivision of the orbital rim')
        ring += layer[j][0][:-1]
    boundary = set(ring)
    inside = set()
    stack = [6712 if side == 1 else 1579]
    while stack:
        a = stack.pop()
        if a in inside or a in boundary:
            continue
        inside.add(a)
        stack.extend(b for b, _ in adj[a])
    if len(inside) > len(adj)*.58:
        raise RuntimeError('Orbital rim did not isolate the eye socket')
    distance = np.full(len(p), 1.0)
    queue = [(0., i) for i in ring]
    for i in ring:
        distance[i] = 0
    heapq.heapify(queue)
    while queue:
        length, a = heapq.heappop(queue)
        if length > distance[a] or length > .013:
            continue
        for b, edge in adj[a]:
            cost = length+edge
            if cost < distance[b]:
                distance[b] = cost
                heapq.heappush(queue, (cost, b))
    distance[list(inside)] *= -1
    return distance, np.array(ring)


def construct_plate(neutral, posed, centre, side, coords, extended=True):
    from portrait_blink import smooth
    d, ring = coords
    src = neutral-centre
    y = src[:, 1]*side
    # The divided curve follows the same order as the 24 cage points;
    # anatomical outer and inner canthi are samples 20 and 72.
    upper = ring[np.r_[np.arange(72, 96), np.arange(21)]]
    lower = ring[np.arange(20, 73)[::-1]]

    def edge_value(indices, axis):
        order = indices[np.argsort(y[indices])]
        return np.interp(y, y[order], src[order, axis])
    hi = edge_value(upper, 2)
    lo = edge_value(lower, 2)
    gap = np.maximum(hi-lo, .00018)
    across = (y-.00035)/.00865
    seam = -.0022+.00085*across**2+.00010*across
    phase = smooth(.14, .86, (src[:, 2]-lo)/gap)
    sign = 2*phase-1
    sideweight = smooth(-.00980, -.00615, y)*(1-smooth(.00665, .01010, y))
    shell = np.sqrt(np.maximum(.0000003, .0084**2-y**2-seam**2))
    mx = .52*edge_value(upper, 0)+.48*edge_value(lower, 0)
    at = np.maximum(shell+.00072, mx+.00030)
    # Both surfaces follow a gently curved contacting strip with thickness
    # in depth. This keeps oblique sightlines inside the same real skin.
    dx = .00118*np.tanh(d/.00115)
    clearance = (.000022 if extended else .000026)+.000055*np.maximum(0, abs(d)/.00085-1)**1.4
    clearance -= .000011*smooth(.0056, .0077, y)
    v = np.maximum(0, abs(d)-.00080)
    vz = seam+.12*dx+.00032*(dx/.00115)**2+sign*(clearance+.84*v)
    surface = np.sqrt(np.maximum(.0000004, .0084**2-y**2-vz**2))
    outer = at+dx+(surface-shell)*smooth(.0007, .0032, abs(d))
    inner = at+dx-.57*np.maximum(0, abs(d)-.00065)
    xpos = np.where(d >= 0, outer, inner)
    target = np.column_stack((xpos, src[:, 1], vz))+centre
    inner_w = 1-smooth(.0027, .0082, abs(d))
    outer_w = 1-smooth(.00092, .00355, abs(d))
    wet = smooth(-.0094, -.00760, y)*(1-smooth(*((.00878, .00972) if extended else (.00850, .00945)), y))
    wetness = 1-smooth(.00065, .00215, np.maximum(d, 0))
    w = np.where(d < 0, inner_w, outer_w)*(sideweight+(wet-sideweight)*wetness)
    return posed+(target-posed)*w[:, None]
