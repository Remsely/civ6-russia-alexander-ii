"""Fit the existing gaze control to the pupils on a registered portrait photograph or drawing."""
import bpy
import numpy as np


def fit(work, camera_world, height, size, reference_centres):
    """Pose both eyes together. Call on an unsaved review copy with the gaze action detached."""
    controller = work.objects["Eyes | Gaze"]
    if controller.animation_data and controller.animation_data.action:
        raise ValueError("Detach the gaze action on the review copy before fitting")
    camera = np.asarray(camera_world)
    origin = (np.asarray(size)-1)*.5
    scale = height / max(size)
    eyes = [work.objects["Eye."+side] for side in ("R","L")]
    indices = [sorted({i for face in eye.data.polygons if "Pupil" in eye.material_slots[face.material_index].name
                       for i in face.vertices}) for eye in eyes]

    def project(angles):
        controller["Yaw"],controller["Pitch"] = map(float,angles)
        controller.update_tag()
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        projected = []
        for eye, ids in zip(eyes, indices):
            evaluated = eye.evaluated_get(graph)
            pupil = np.asarray([evaluated.matrix_world @ evaluated.data.vertices[i].co for i in ids])
            centre = (pupil.max(axis=0)+pupil.min(axis=0))*.5
            projected.append(origin + (centre-camera[:3,3]) @ camera[:3,:2] * [1,-1]/scale)
        return np.asarray(projected)

    target = np.asarray(reference_centres,dtype=float)
    angles = np.zeros(2)
    initial = project(angles)
    step = .004
    for _ in range(6):
        residual = target-project(angles)
        jacobian = np.stack([((project(angles+offset)-project(angles-offset))/(2*step)).ravel()
                             for offset in np.eye(2)*step], axis=1)
        increment = np.linalg.lstsq(jacobian,residual.ravel(),rcond=None)[0]
        angles = np.clip(angles+increment,-np.deg2rad(25),np.deg2rad(25))
        if np.max(abs(increment))<.00002:
            break
    final = project(angles)
    return {'degrees':dict(zip(('Yaw','Pitch'),map(float,np.rad2deg(angles)))),
            'reference_xy':target.tolist(),'neutral_xy':initial.tolist(),'posed_xy':final.tolist()}
