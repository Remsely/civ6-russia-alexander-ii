"""CPU image equality probe. Operates on a private copy without saving a .blend."""
from pathlib import Path
import sys
import bpy

work = Path(sys.argv[-2]).resolve()
name = sys.argv[-1]
scratch = Path(__file__).resolve().parents[2]/"art/build/scratch"
if (not work.is_relative_to(scratch) or name not in ("original", "rebuilt")
        or not Path(bpy.data.filepath).resolve().is_relative_to(scratch)):
    raise ValueError("Scratch only")

for view, frame in (("PORTRAIT", 1), ("PORTRAIT", 11), ("AUDIENCE", 69), ("AUDIENCE", 117)):
    scene = bpy.data.scenes[view]
    bpy.context.window.scene = scene
    scene.frame_set(frame)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.seed = 15
    scene.cycles.use_animated_seed = False
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = round(480*scene.render.resolution_x/scene.render.resolution_y)
    scene.render.resolution_y = 480
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    path = work/f"{name}-{view}-{frame}.png"
    if path.exists():
        raise ValueError("Already rendered")
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=view)
