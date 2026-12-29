"""Add the head turn and its groom follow-through to the editable portrait."""

from math import radians

import bpy
import numpy as np
from mathutils import Matrix

from facial_pose import coordinates, skin_surface, smoothstep


RIG = "Alexander II | Head rig"
HEAD = "Head"
CHEST = "Chest anchor"
SWAY = "Strand lag"
PIVOT = (.028, 0, .851)
# Frame, turn toward the left, chin down, tilt toward the right, in degrees.
GESTURE = (
    (1, 0, 0, 0),
    (11, .6, .4, .1),
    (23, 3.0, -.3, -.4),
    (35, 5.8, -1.2, -.8),
    (43, 5.4, -.9, -.7),
    (56, .0, .3, .3),
    (69, -5.4, 1.35, 1.0),
    (76, -5.1, 1.2, .9),
    (88, -3.2, .25, .3),
    (99, .3, -.2, -.1),
    (109, 3.5, 1.0, -.25),
    (117, 3.1, .65, -.4),
    (127, 1.8, -.5, -.15),
    (136, .4, -.15, -.05),
    (144, 0, 0, 0),
)


def make_rig(work, portrait, body):
    armature = bpy.data.armatures.new(RIG)
    rig = bpy.data.objects.new(RIG, armature)
    group = bpy.data.collections.new("Head motion")
    for scene in (work, portrait):
        scene.collection.children.link(group)
    group.objects.link(rig)
    # The armature follows the body object's transform; only its bones deform
    # the body geometry. This also preserves the teeth's former body space.
    rig.parent = body
    rig.show_in_front = True
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    chest = armature.edit_bones.new(CHEST)
    chest.head, chest.tail = (.028, 0, .787), PIVOT
    head = armature.edit_bones.new(HEAD)
    head.head, head.tail = PIVOT, (.028, 0, .946)
    head.parent = chest
    bpy.ops.object.mode_set(mode="OBJECT")
    armature.bones[CHEST].hide_select = True
    rig.pose.bones[HEAD].rotation_mode = "XYZ"
    return rig


def bind_skin(body, rig):
    multires = next(mod for mod in body.modifiers if mod.type == "MULTIRES")
    enabled = multires.show_viewport
    try:
        multires.show_viewport = False
        points = skin_surface(body)
    finally:
        multires.show_viewport = enabled
    inverse = np.array(body.matrix_world.inverted())
    points = points @ inverse[:3, :3].T + inverse[:3, 3]
    x, _, z = points.T
    # A sloping blend follows the jaw. The back of the neck carries the turn
    # higher than the throat while the chin and hairline move with the skull.
    front = smoothstep(.025, .069, x)
    weight = smoothstep(.818 - .008 * front, .857 - .006 * front, z)
    for name, values in ((CHEST, 1 - weight), (HEAD, weight)):
        group = body.vertex_groups.new(name=name)
        group.add(np.flatnonzero(values == 1).tolist(), 1, "REPLACE")
        for index in np.flatnonzero((values > 0) & (values < 1)):
            group.add([int(index)], float(values[index]), "REPLACE")
    modifier = body.modifiers.new("Head turn | Neck blend", "ARMATURE")
    modifier.object = rig
    modifier.use_deform_preserve_volume = True


def follow_head(obj, rig, parent_inverse):
    world = obj.matrix_world.copy()
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = HEAD
    obj.matrix_parent_inverse = parent_inverse
    obj.matrix_basis = world


def add_strand_lag(obj, rig):
    splines = obj.data.splines
    counts = np.array([len(spline.points) for spline in splines])
    starts = np.cumsum(counts) - counts
    ends = starts + counts - 1
    owners = np.repeat(np.arange(len(splines)), counts)
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    basis = coordinates(obj.data.shape_keys.reference_key)
    matrix = np.array(rig.matrix_world.inverted() @ obj.matrix_world)[:3, :3]
    # Rotate each shaft about its own root. Only exposed lengths and free ends
    # contribute. The first third of every shaft remains rigid with the scalp.
    relative = (basis - basis[starts][owners]) @ matrix.T
    steps = np.linalg.norm(np.diff(relative, axis=0, prepend=relative[:1]), axis=1)
    steps[starts] = 0
    arc = np.cumsum(steps, dtype=np.float64)
    arc -= arc[starts][owners]
    length = arc[ends][owners]
    fraction = arc / np.maximum(length, 1e-9)
    is_scalp = obj.name.startswith("Scalp |")
    limit = (.013, .026) if is_scalp else (.006, .013)
    weight = smoothstep(.36, .97, fraction) * smoothstep(*limit, length)
    displacement = np.column_stack((-relative[:, 1], relative[:, 0], np.zeros(len(relative))))
    amplitude = radians(1.15 if is_scalp else .9)
    delta = (displacement * (amplitude * weight[:, None])) @ np.linalg.inv(matrix).T
    key = obj.shape_key_add(name=SWAY, from_mix=False)
    key.data.foreach_set("co", np.asarray(basis + delta, dtype=np.float32).ravel())
    key.slider_min, key.slider_max = -1, 1
    driver = key.driver_add("value").driver
    driver.type = "AVERAGE"
    variable = driver.variables.new()
    variable.name = "lag"
    variable.targets[0].id = rig
    variable.targets[0].data_path = f'["{SWAY}"]'


def animate(rig):
    head = rig.pose.bones[HEAD]
    for frame, yaw, pitch, roll in GESTURE:
        # The bone points up (+Z in figure space); its local Y is the yaw axis.
        head.rotation_euler = tuple(map(radians, (roll, yaw, -pitch)))
        head.keyframe_insert("rotation_euler", frame=frame, group=HEAD)
    animation = rig.animation_data
    action = animation.action
    action.name = "Alexander II | Head turn and strand follow-through"
    channel = action.layers[0].strips[0].channelbag(animation.action_slot)
    yaw = channel.fcurves.find(head.path_from_id("rotation_euler"), index=1)
    for frame in range(1, 145):
        # A delay of three frames captures the reversal and settling
        # without evaluation depending on the order in which frames are played.
        lag = (yaw.evaluate(frame - 3) - yaw.evaluate(frame)) / radians(2)
        taper = float(smoothstep(138, 144, frame))
        rig[SWAY] = float(np.clip(lag * (1 - taper), -1, 1))
        rig.keyframe_insert(f'["{SWAY}"]', frame=frame, group=SWAY)
    rig.id_properties_ui(SWAY).update(min=-1.0, max=1.0, default=0.0,
                                      description="Delayed drag at the free ends of the groom")
    return action


def animate_gaze(group, eyes):
    # Each change of fixation begins with a short eye movement. The eyes
    # compensate part of the ensuing head turn as the emperor holds his gaze.
    fixations = (
        (1,0,0),(16,0,0),(19,4.4,.7),(23,4.0,.6),(37,-1.6,-.4),
        (46,-1.6,-.4),(49,-4.2,-.9),(56,-3.8,-.7),(70,1.8,.1),
        (85,1.8,.1),(88,-.5,1.2),(101,-.7,.7),(116,-1.4,.2),
        (129,-1.1,-.2),(137,0,0),(144,0,0),
    )
    control = bpy.data.objects.new("Eyes | Gaze",None)
    group.objects.link(control)
    control.empty_display_type = "PLAIN_AXES"
    control.empty_display_size = .018
    control.location = (.19,0,.925)
    for axis,label in (("Yaw","Horizontal gaze"),("Pitch","Upward gaze")):
        control[axis] = 0.
        control.id_properties_ui(axis).update(subtype="ANGLE",min=radians(-25),max=radians(25),
                                              default=0,description=label)
    for frame,yaw,pitch in fixations:
        for axis,value in (("Yaw",yaw),("Pitch",pitch)):
            control[axis]=radians(value)
            control.keyframe_insert(f'["{axis}"]',frame=frame,group="Fixation")
    control.animation_data.action.name = "Alexander II | Gaze"
    for eye in eyes:
        for index, axis in ((2,"Yaw"),(1,"Pitch")):
            driver = eye.driver_add("delta_rotation_euler",index).driver
            driver.type = "SCRIPTED"
            var = driver.variables.new()
            var.name = "angle"
            var.targets[0].id = control
            var.targets[0].data_path = f'["{axis}"]'
            driver.expression = "angle" if axis == "Yaw" else "-angle"
    return control


def build(work, portrait):
    """Link the rig into both source scenes while their collections are shared."""
    if bpy.data.objects.get(RIG):
        raise ValueError(f"Head motion already exists: {RIG}")
    bpy.context.window.scene = work
    work.frame_set(1)
    body = work.objects["Alexander II | Body"]
    rigid = [work.objects[name] for name in ("Eye.L", "Eye.R", "Mouth | Upper teeth", "Mouth | Tongue")]
    scalp, brows, whiskers = (list(work.collection.children[name].all_objects)
                             for name in ("Scalp", "Brows", "Whiskers"))
    rig = make_rig(work, portrait, body)
    rig[SWAY] = 0.0
    bind_skin(body, rig)
    bpy.context.view_layer.update()
    head = rig.pose.bones[HEAD]
    parent_inverse = (rig.matrix_world @ head.matrix @ Matrix.Translation((0, head.length, 0))).inverted()
    for obj in (*rigid, *scalp, *brows, *whiskers):
        follow_head(obj, rig, parent_inverse)
    bpy.context.view_layer.update()
    for obj in (*scalp, *whiskers):
        if obj.type == "CURVE" and obj.name not in ("Scalp | Hairline feathering", "Scalp | Fine frontal roots"):
            add_strand_lag(obj, rig)
    animate(rig)
    animate_gaze(rig.users_collection[0], rigid[:2])
    portrait.frame_set(1)
    work.frame_set(1)
    return rig
