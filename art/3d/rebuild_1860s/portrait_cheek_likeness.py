"""Bilateral cheek support in existing per-LOD skin tables and groom guides."""
import bpy
import numpy as np
from facial_pose import skin_surface, smoothstep
from face_sculpt import positions as mesh_positions
from portrait_brow_arch import PROFILE
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_motion_review import positions as strand_positions
from portrait_groom_registration import write_offset
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from speech_pose import OPEN, ROUND
from review_foundation import use_render_surface

MARKER = '1860s | Cheek likeness local volume'

def field(points):
    x,y,z=points.T
    u=np.abs(y)/PIXEL
    row=361.5-(z-FRONT_Z)/PIXEL
    # The soft under-eye slope leads into the broad cheek body. No field on
    # eyes, vermilion, the medial mouth or above the zygomatic crest.
    v=smoothstep(292,322,row)*(1-smoothstep(395,435,row))
    medial=24+20*smoothstep(355,390,row)
    h=smoothstep(medial,medial+44,u)*(1-smoothstep(115,155,u))
    gate=v*h*smoothstep(.040,.065,x)
    pad=np.exp(-.5*((row-345)/31)**2)*np.exp(-.5*((u-87)/34)**2)*gate
    lower=np.exp(-.5*((row-389)/22)**2)*np.exp(-.5*((u-95)/31)**2)*gate
    result=np.zeros_like(points)
    result[:,0]=.0035*pad+.0015*lower
    result[:,1]=np.sign(y)*(.0023*pad+.0015*lower)
    return result

def repair_strands(work):
    """Repair the small set of pose-dependent shaft steps and skin contacts."""
    previous_scene = bpy.context.window.scene
    previous_frame = work.frame_current
    body = work.objects['Alexander II | Body']
    moustache = work.objects['Moustache.L']
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    controls = [keys.key_blocks[name] for name in (OPEN, ROUND)]
    previous_values = [control.value for control in controls]
    levels = [(modifier, modifier.levels) for obj in work.objects for modifier in obj.modifiers
              if modifier.type in ('SUBSURF', 'MULTIRES') and modifier.show_render]
    try:
        bpy.context.window.scene = work
        use_render_surface(work)
        poses = ((35, None), (103, None), (109, None), (1, (.83, 0)), (1, (.62, .17)))
        for _ in range(3):
            for frame, speech in poses:
                animation.action = action
                if slot:
                    animation.action_slot = slot
                work.frame_set(frame)
                if speech is not None:
                    animation.action = None
                    for control, value in zip(controls, speech):
                        control.value = value
                bpy.context.view_layer.update()
                graph = bpy.context.evaluated_depsgraph_get()
                points, starts, ends = strand_positions(moustache, graph)
                sizes = ends - starts + 1
                owners = np.repeat(np.arange(len(starts)), sizes)
                lengths = np.linalg.norm(points[1:] - points[:-1], axis=1)
                edges = np.flatnonzero(lengths > .00294) + 1
                edges = edges[edges != starts[owners[edges]]]
                offset = np.zeros_like(points)
                for index in edges:
                    direction = (points[index] - points[index - 1]) / lengths[index - 1]
                    end = ends[owners[index]]
                    offset[index:end + 1] -= (lengths[index - 1] - .00290) * direction
                if frame == 109:
                    vertices, faces = skin_surface(body, triangles=True)
                    surface = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
                    affected = np.flatnonzero((points[:, 0] > .04) & (np.abs(points[:, 1]) < .08)
                                              & (points[:, 2] > .85) & (points[:, 2] < .92))
                    for index in affected:
                        hit, normal, _, _ = surface.find_nearest(Vector(points[index]))
                        if hit is None:
                            continue
                        signed = (Vector(points[index]) - hit).dot(normal)
                        if signed < -.00006 and index > starts[owners[index]]:
                            start, end = starts[owners[index]], ends[owners[index]]
                            for neighbor in range(max(start + 1, index - 4), min(end, index + 4) + 1):
                                weight = max(0, 1 - abs(neighbor - index) / 5)
                                offset[neighbor] += np.asarray(normal) * (float(-signed) + .00003) * weight
                if np.any(offset):
                    write_offset(moustache, offset)
                    bpy.context.view_layer.update()
    finally:
        animation.action = action
        if slot:
            animation.action_slot = slot
        work.frame_set(previous_frame)
        for control, value in zip(controls, previous_values):
            control.value = value
        for modifier, level in levels:
            modifier.levels = level
        bpy.context.window.scene = previous_scene
        bpy.context.view_layer.update()


def apply(work):
    body=work.objects['Alexander II | Body']
    if body.get(MARKER): return
    window=bpy.context.window
    old_scene,frame=window.scene,work.frame_current
    sculpt=body.modifiers['Portrait | Sculpt surface']
    level=sculpt.levels
    try:
        window.scene=work;work.frame_set(1)
        sculpt.levels=sculpt.render_levels
        bpy.context.view_layer.update()
        graph=bpy.context.evaluated_depsgraph_get()
        for name in ('Moustache.L','Moustache.R','Side whiskers.L','Side whiskers.R'):
            obj=work.objects[name]
            points,starts,ends=strand_positions(obj,graph)
            write_offset(obj,field(points))
        group=body.modifiers[PROFILE].node_group
        tables={len(obj.data.vertices):obj.data for node in group.nodes
                if node.bl_idname=='GeometryNodeObjectInfo'
                for obj in (node.inputs['Object'].default_value,) if obj and obj.type=='MESH'
                and obj.name in {f'{PROFILE} L{i}' for i in range(sculpt.render_levels+1)}}
        inverse=np.linalg.inv(np.asarray(body.matrix_world)[:3,:3])
        for lod in range(sculpt.render_levels+1):
            sculpt.levels=lod;bpy.context.view_layer.update()
            points=skin_surface(body)
            if len(points) not in tables: raise ValueError(f'No PROFILE table for LOD {lod}: {len(points)} vertices')
            table=tables[len(points)]
            delta=field(points) @ inverse.T
            table.vertices.foreach_set('co',(mesh_positions(table)+delta).astype('f').ravel())
            table.update()
        sculpt.levels=sculpt.render_levels
        bpy.context.view_layer.update()
        repair_strands(work)
        body[MARKER]=True
    finally:
        sculpt.levels=level;work.frame_set(frame);window.scene=old_scene
        bpy.context.view_layer.update()
