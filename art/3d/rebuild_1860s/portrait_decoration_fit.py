"""Fit decorations to the tailored 1860s coat in WORK, frame 1.

Apply after portrait_coat_structure. Dimensions are artistic proportions
against the project uniform and audience references, not award attribution.
"""
import math
import bpy
from mathutils import Vector
from regalia import garment_tree

STATE = 'portrait_decoration_fit_v1'


def _front(tree, p):
    hit, normal, _, _ = tree.ray_cast(Vector((.32,p.y,p.z)), Vector((-1,0,0)), .5)
    if hit is None:
        raise ValueError(f'No finished coat under decoration at {p.y:.5f}, {p.z:.5f}')
    return hit.x


def _map_object(obj, transform):
    matrix=obj.matrix_world.copy(); inverse=matrix.inverted()
    if obj.type != 'MESH' or obj.data.shape_keys:
        raise ValueError(f'Unexpected decoration object: {obj.name}')
    for v in obj.data.vertices:
        p=matrix @ v.co
        v.co=inverse @ transform(p)
    obj.data.update()


def _orders(work, tree):
    # The row is a single pinned arrangement: spacing and pendants are scaled
    # together in the garment plane and retain their front relief.
    names=[]
    for i,label in enumerate(('St George','Medal I','Medal II','Medal III','Medal IV'),1):
        names.append(f'Orders | {label} ribbon')
        names.extend(f'Orders | {kind} {i}' for kind in
                     (('cross','cross medallion') if i%2 else ('pendant','pendant relief')))
    objs=[work.objects[n] for n in names]
    points=[o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    cy=(min(p.y for p in points)+max(p.y for p in points))/2
    cz=(min(p.z for p in points)+max(p.z for p in points))/2
    def scale(p, y, z, factor):
        q=Vector((p.x, y+(p.y-y)*factor,z+(p.z-z)*factor))
        q.x += _front(tree,q)-_front(tree,p)
        return q
    for o in objs: _map_object(o,lambda p:scale(p,cy,cz,1.10))
    # Bring each hanging sign back toward the cloth while preserving the
    # ribbon/sign assembly; join its top to the ribbon with a small ring.
    # The source signs otherwise sit several millimetres in front of the
    # ribbons and appear detached in a close-up.
    gold=bpy.data.materials['Orders | Gold bullion']
    for i,label in enumerate(('St George','Medal I','Medal II','Medal III','Medal IV'),1):
        ribbon=work.objects[f'Orders | {label} ribbon']
        kinds=('cross','cross medallion') if i%2 else ('pendant','pendant relief')
        parts=[work.objects[f'Orders | {kind} {i}'] for kind in kinds]
        for part in parts: _map_object(part,lambda p:p+Vector((-.0025,0,0)))
        rv=[ribbon.matrix_world@v.co for v in ribbon.data.vertices]
        pv=[parts[0].matrix_world@v.co for v in parts[0].data.vertices]
        low=min(p.z for p in rv); high=max(p.z for p in pv)
        top=low+.00035; bottom=high-.00035
        z=(top+bottom)/2; rz=max(.00065,(top-bottom)/2)
        y=(min(p.y for p in pv)+max(p.y for p in pv))/2
        xr=sum(p.x for p in rv)/len(rv); xp=sum(p.x for p in pv)/len(pv)
        curve=bpy.data.curves.new(f'Orders | suspension ring {i}','CURVE')
        curve.dimensions='3D'; curve.resolution_u=1; curve.bevel_depth=.00030
        curve.bevel_resolution=2; curve.materials.append(gold)
        spline=curve.splines.new('POLY'); spline.points.add(31)
        for j,point in enumerate(spline.points):
            angle=2*math.pi*j/32
            point.co=(xr+(xp-xr)*(1-math.sin(angle))*.5,
                      y+.00115*math.cos(angle),z+rz*math.sin(angle),1)
        spline.use_cyclic_u=True
        ring=bpy.data.objects.new(curve.name,curve)
        ribbon.users_collection[0].objects.link(ring)
    # Enlarge each star around its own centre so its rings move together.
    for i in (1,2,3):
        star=work.objects[f'Orders | breast star {i}']
        center=star.matrix_world @ star.data.vertices[0].co
        parts=[star]+[work.objects[f'Orders | star centre {i}'+suffix] for suffix in ('','.001','.002')]
        for o in parts: _map_object(o,lambda p:scale(p,center.y,center.z,1.10))


def _sash(work):
    obj=work.objects['Order of St Andrew | shoulder sash']
    edge=work.objects[obj.name+' | selvedge']
    if len(obj.data.vertices)!=144*9: raise ValueError('Unexpected sash grid')
    matrix=obj.matrix_world.copy(); inverse=matrix.inverted()
    rows=[[matrix @ obj.data.vertices[i*9+j].co for j in range(9)] for i in range(144)]
    # Width change fades before shoulder and before the belt, preserving the
    # existing crossing and the fitted turn over the waist sash.
    for i,row in enumerate(rows):
        mid=row[4]
        if mid.x <= .04: continue
        t=max(0., min(1., (mid.z-.635)/.035))*max(0.,min(1.,(.805-mid.z)/.035))
        for j,p in enumerate(row):
            q=mid+(p-mid)*(1+.12*t)
            q.x += .0007*t
            row[j]=q
    # The original parallel-plane construction stretches rows as its rays
    # become tangent to the left hip. Resample those rows by surface arc,
    # retaining their existing contact and gradually capping the excess.
    for i,row in enumerate(rows):
        distance=[0.]
        for a,b in zip(row,row[1:]): distance.append(distance[-1]+(b-a).length)
        total=distance[-1]
        if total <= .038: continue
        # Smoothly approach a .041 m cap, with no jump at the transition.
        limited=.038+.003*(1-math.exp(-(total-.038)/.003))
        start=(total-limited)/2
        def sample(d):
            for k in range(8):
                if d <= distance[k+1]:
                    span=distance[k+1]-distance[k]
                    return row[k].lerp(row[k+1],(d-distance[k])/max(span,1e-9))
            return row[-1].copy()
        rows[i]=[sample(start+limited*j/8) for j in range(9)]
    for i,row in enumerate(rows):
        for j,p in enumerate(row): obj.data.vertices[i*9+j].co=inverse @ p
    obj.data.update()
    inverse=edge.matrix_world.inverted()
    for j,spline in enumerate(edge.data.splines):
        for i,point in enumerate(spline.points):
            p=inverse @ rows[i][j*8]
            point.co=(*p,1)
    edge.data.update_tag()


def refine_sash(work):
    """Widen the front in the fitted surface; safe on an already fitted file."""
    state='portrait_decoration_front_width_v2'
    if work.get(state): return
    if not work.get(STATE):
        raise ValueError('Apply the original decoration fit before widening')
    obj=work.objects['Order of St Andrew | shoulder sash']
    edge=work.objects[obj.name+' | selvedge']
    if len(obj.data.vertices)!=1296: raise ValueError('Unexpected sash grid')
    bpy.context.view_layer.update()
    tree=garment_tree([work.objects[n] for n in ('Tunic | Broadcloth body',
                                                  'Tunic | Scarlet breast facing')])
    matrix=obj.matrix_world.copy(); inverse=matrix.inverted()
    rows=[[matrix@obj.data.vertices[i*9+j].co for j in range(9)] for i in range(144)]
    for row in rows:
        mid=row[4]
        front=max(0.,min(1.,(mid.x-.04)/.035))
        lower=max(0.,min(1.,(mid.z-.615)/.035))
        upper=max(0.,min(1.,(.835-mid.z)/.035))
        weight=front*lower*upper
        if not weight: continue
        # The approved front fans out slightly towards the waist. Its middle
        # and lower measured sections need more width than the upper chest.
        taper=max(0.,min(1.,(mid.z-.70)/.06))
        taper=taper*taper*(3.-2.*taper)
        widen=.27+.11*(1.-taper)
        for j,p in enumerate(row):
            q=mid+(p-mid)*(1.+widen*weight)
            # Bridge the upper edge of the facing: the cloth surface steps
            # there between samples, so vertex-only contact misses crossings.
            bridge=.0018*math.exp(-((q.y+.087)/.012)**2-((q.z-.792)/.009)**2)
            q.x += _front(tree,q)-_front(tree,p)+(.00025+bridge)*weight
            row[j]=q
    for i,row in enumerate(rows):
        for j,p in enumerate(row): obj.data.vertices[i*9+j].co=inverse@p
    obj.data.update()
    inverse=edge.matrix_world.inverted()
    for j,spline in enumerate(edge.data.splines):
        for i,point in enumerate(spline.points): point.co=(*(inverse@rows[i][j*8]),1)
    edge.data.update_tag()
    work[state]=1


def refine_belt_contact(work):
    """Keep the widened silk above the curved waist sash at their crossing."""
    state='portrait_decoration_belt_contact_v1'
    if work.get(state): return
    if not work.get('portrait_decoration_front_width_v2'):
        raise ValueError('Widen the front sash before fitting its belt crossing')
    obj=work.objects['Order of St Andrew | shoulder sash']
    edge=work.objects[obj.name+' | selvedge']
    bpy.context.view_layer.update()
    belt=garment_tree([work.objects['Imperial waist sash']])
    matrix=obj.matrix_world.copy(); inverse=matrix.inverted()
    rows=[[matrix@obj.data.vertices[i*9+j].co for j in range(9)] for i in range(144)]
    for row in rows:
        for p in row:
            if p.x < .05 or p.y < 0 or not .59 < p.z < .645: continue
            hit,_,_,_=belt.ray_cast(Vector((.32,p.y,p.z)),Vector((-1,0,0)),.5)
            if hit is not None: p.x=max(p.x,hit.x+.0015)
    for i,row in enumerate(rows):
        for j,p in enumerate(row): obj.data.vertices[9*i+j].co=inverse@p
    obj.data.update(); inverse=edge.matrix_world.inverted()
    for j,spline in enumerate(edge.data.splines):
        for i,p in enumerate(spline.points): p.co=(*(inverse@rows[i][j*8]),1)
    edge.data.update_tag(); work[state]=1


def apply(work):
    if work.get(STATE):
        refine_sash(work)
        refine_belt_contact(work)
        return
    if not work.get('portrait_coat_structure'):
        raise ValueError('Apply portrait_coat_structure before decoration fit')
    bpy.context.view_layer.update()
    tree=garment_tree([work.objects[n] for n in ('Tunic | Broadcloth body','Tunic | Scarlet breast facing')])
    _orders(work,tree)
    _sash(work)
    work[STATE]=1
    refine_sash(work)
    refine_belt_contact(work)
