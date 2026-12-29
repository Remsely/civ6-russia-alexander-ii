"""Stamp narrow rays and raised bezels into the existing decoration faces."""
import numpy as np


def strike_face(obj, rings, fluted):
    mesh = obj.data
    if mesh.get("Die-struck relief"):
        return
    old = np.array([v.co[:] for v in mesh.vertices])
    center, edge = old[0], old[1:]
    count = len(edge)
    if count not in (40,64) or len(mesh.polygons) != count:
        raise ValueError(f"Unexpected decoration face on {obj.name}")
    # Keep the fitted centre and extremities. Each long side of a stamped
    # ray carries a slight crease that catches light as the viewing angle changes.
    fraction = np.array([0,.28,.55,.80]) if fluted else np.array([0.])
    edge = (edge[:,None,:] + fraction[None,:,None]
            *(np.roll(edge,-1,axis=0)-edge)[:,None,:]).reshape(-1,3)
    stride = len(edge)
    front = np.asarray(obj.matrix_world.inverted())[:3,0]
    rib = np.tile((.28,1.,.07,.70),count) if fluted else np.ones(stride)
    vertices, faces = [center], []
    for i,(radius,height) in enumerate(rings):
        surface = center + radius*(edge-center) + (height*rib)[:,None]*front
        vertices.extend(surface)
        base = 1+i*stride
        for k in range(stride):
            j = (k+1)%stride
            if i:
                faces.append((base-stride+k,base+k,base+j,base-stride+j))
            else:
                faces.append((0,base+k,base+j))
    mesh.clear_geometry()
    mesh.from_pydata(vertices,[],faces)
    for polygon in mesh.polygons:
        polygon.use_smooth = not fluted
    mesh.update()
    mesh["Die-struck relief"] = True


def apply(work):
    for i in range(1,4):
        strike_face(work.objects[f"Orders | breast star {i}"],
                    ((.34,0),(.46,.00038),(.72,.00068),(.94,.00025),(1,0)),True)
        strike_face(work.objects[f"Orders | star centre {i}"],
                    ((.67,.00006),(.72,.00020),(.83,.00043),(.91,.00038),(1,0)),False)
    for i in (2,4):
        strike_face(work.objects[f"Orders | pendant relief {i}"],
                    ((.64,.00004),(.72,.00013),(.78,.00020),(.84,.00006),(.94,.00025),(1,0)),False)
