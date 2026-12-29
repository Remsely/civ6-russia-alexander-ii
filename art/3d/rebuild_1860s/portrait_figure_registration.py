"""Register the 1860s figure against the four uniform views.

Apply waist, skirt and trouser adjustments to the shared WORK geometry.
The bones and rigid sword remain unchanged.
"""
import math


def smooth(a, b, x):
    t = min(1., max(0., (x-a)/(b-a)))
    return t*t*(3.-2.*t)


def apply(work):
    names = ('Trousers | Dark green broadcloth',
             'Trousers | Scarlet outseam.L', 'Trousers | Scarlet outseam.R')
    prefixes = ('Tunic |', 'Trousers |', 'Imperial waist sash', 'Waist sash |',
                'Order of St Andrew |', 'Orders |', 'Dress sabre.L | hanger',
                'Dress sabre.L | belt ring')
    # These rings are constructed on the already fitted pendants in
    # portrait_decoration_fit. They have no pre-registration geometry.
    targets = [o for o in work.objects if (o.name == 'Alexander II | Body'
               or o.name.startswith(prefixes)) and not o.name.startswith('Orders | suspension ring ')]
    import json
    flags = [bool(o.get('figure_registration_complete')) for o in targets]
    recorded = work.get('figure_registration_targets')
    if all(flags) and recorded and json.loads(recorded) == sorted(o.name for o in targets):
        return
    if any(flags) or any(o.get('figure_registration_v1') for o in targets):
        raise ValueError('Partially applied figure registration')
    # Narrow the torso and every attached waist layer by the same field.
    # The falloff excludes the arms, and avoids moving the head or shoulders.
    # Sabre and scabbard stay rigid; only the top of each hanger follows the
    # inward-shifted belt attachment.
    from mathutils import Vector
    prefixes = ('Tunic |', 'Trousers |', 'Imperial waist sash', 'Waist sash |',
                'Order of St Andrew |', 'Orders |')
    cuff_prefixes = ('Tunic | Scarlet cuff.', 'Tunic | Cuff ')
    names_to_ease = [o for o in work.objects
                     if (o.name == 'Alexander II | Body' or o.name.startswith(prefixes))
                     and not o.name.startswith(cuff_prefixes)]
    def map_points(obj, fn):
        matrix = obj.matrix_world.copy(); inverse = matrix.inverted()
        def transform(co):
            world = matrix @ Vector(co[:3]); fn(world); local = inverse @ world
            co.x, co.y, co.z = local
        if obj.type == 'MESH':
            blocks = obj.data.shape_keys.key_blocks if obj.data.shape_keys else ()
            groups = [key.data for key in blocks] if blocks else [obj.data.vertices]
            for group in groups:
                for v in group: transform(v.co)
        elif obj.type == 'CURVE':
            for spline in obj.data.splines:
                for point in spline.points: transform(point.co)
                for point in spline.bezier_points:
                    transform(point.co); transform(point.handle_left); transform(point.handle_right)
        else: return
        obj.data.update_tag()
    def waist(co):
        z, y = co.z, co.y
        w = smooth(.53,.58,z) * (1.-smooth(.62,.66,z))
        w *= 1.-smooth(.108,.145,abs(y))
        co.y = y * (1.-.10*w)
    for obj in names_to_ease:
        map_points(obj, waist)
    for obj in work.objects:
        if obj.name.startswith('Dress sabre.L | hanger'):
            def hanger(co):
                co.y -= .007*smooth(.52,.598,co.z)
            map_points(obj, hanger)
        elif obj.name.startswith('Dress sabre.L | belt ring'):
            def belt_ring(co): co.y -= .007
            map_points(obj, belt_ring)
    # Raise the skirt hem to the registered uniform views, and add the rear
    # flare visible in both profiles. Apply the same field to the two front
    # opening braids and back seams, so each remains on its garment surface.
    skirt = ('Tunic | Broadcloth body', 'Tunic | Centre opening braid',
             'Tunic | Centre opening braid.001', 'Tunic | Back panel seams')
    for name in skirt:
        obj = work.objects[name]
        if obj.get('figure_registration_v1'):
            raise ValueError('Figure registration is already applied: ' + name)
        def move(co):
            x,y,z = co[:3]
            w = 1. - smooth(.39,.49,z)
            co.x = x - .030*w*(1.-smooth(-.005,.055,x))
            co.z = z + .019*w
        if obj.type == 'MESH':
            if obj.data.shape_keys:
                for key in obj.data.shape_keys.key_blocks:
                    for p in key.data: move(p.co)
            else:
                for p in obj.data.vertices: move(p.co)
        elif obj.type == 'CURVE':
            for spline in obj.data.splines:
                for p in spline.points: move(p.co)
                for p in spline.bezier_points:
                    move(p.co); move(p.handle_left); move(p.handle_right)
        else: raise TypeError(name)
        obj.data.update_tag()
        obj['figure_registration_v1'] = True
    for name in names:
        obj = work.objects[name]
        if obj.get('figure_registration_v1'):
            raise ValueError('Figure registration is already applied: ' + name)
        if obj.data.shape_keys:
            raise ValueError('Unexpected trouser shape keys: ' + name)
        for v in obj.data.vertices:
            x,y,z = v.co
            weight = smooth(.035,.075,z) * (1.-smooth(.10,.19,z))
            if not weight: continue
            side = 1. if y >= 0 else -1.
            # Ankle and calf centres derive from the established tailoring
            # sections; expanding around each centre preserves stance.
            cy = side * (.074 - .004*smooth(.08,.20,z))
            cx = .003
            v.co.y = cy + (y-cy)*(1. + .32*weight)
            v.co.x = cx + (x-cx)*(1. + .10*weight)
        obj.data.update_tag()
        obj['figure_registration_v1'] = True
    for obj in targets:
        obj['figure_registration_complete'] = True
    work['figure_registration_targets'] = json.dumps(sorted(o.name for o in targets))


def comparison(views, output):
    """Run with Blender Python; save registered outlines and row measures.

    Example: blender -b --python portrait_figure_registration.py --
       --views art/build/rebuild-1860s/portrait-views --output <folder>
    Outline colours: gold = reference, cyan = captured mesh. Masks are
    projections, including hands/epaulettes, and cannot establish body depth.
    """
    import json
    from pathlib import Path
    import bpy
    import numpy as np
    root = Path(__file__).resolve().parents[3]
    refdir = root / 'art/source/alexander-ii-1860s/modeling/uniform'
    views = Path(views).resolve(); output = Path(output).resolve(); output.mkdir(parents=True, exist_ok=True)
    results = {}
    waist_sections = {}
    def load(path):
        image = bpy.data.images.load(str(path.resolve()), check_existing=False)
        image.scale(512,768)
        array = np.array(image.pixels[:], dtype=np.float32).reshape(768,512,4)
        bpy.data.images.remove(image)
        return array
    def edge(mask):
        core = mask.copy()
        for dy,dx in ((1,0),(-1,0),(0,1),(0,-1)):
            core &= np.roll(mask,(dy,dx),(0,1))
        return mask & ~core
    for view,refname in [('front','front'),('right','right'),('back','back'),('left','left')]:
        path = Path(views)/('uniform-'+view+'.png')
        if not path.exists(): path = Path(views)/('body-'+view+'.png')
        if not path.exists(): path = Path(views)/(view+'.png')
        if not path.exists(): continue
        ref = load(refdir/(refname+'.png')); model = load(path)
        background = np.median(ref[-15:,:15,:3],axis=(0,1))
        rmask = np.max(np.abs(ref[:,:,:3]-background),axis=2) > .075
        mmask = model[:,:,3] > .5
        # Prevent small anti-aliased contour omissions by keeping actual masks;
        # overlays do not warp a view to force agreement.
        canvas=ref.copy(); canvas[:,:,:3] *= .65; canvas[:,:,3]=1
        canvas[edge(rmask),:3] = (.95,.50,.04)
        canvas[edge(mmask),:3] = (.03,.95,1.)
        if view == 'front':
            # Match waist-after.py: uninterrupted foreground run containing
            # the registered x=256 centre, excluding disconnected arms.
            for z in (.58,.60,.62,.64):
                y = round(32+704*z)
                item = {'height_H': z, 'row_from_bottom_px': y}
                for label,mask,color,dy in (
                    ('reference',rmask,(.95,.50,.04),2),
                    ('model',mmask,(.03,.95,1.),-2),
                ):
                    xs = np.flatnonzero(mask[y])
                    runs = np.split(xs,np.where(np.diff(xs)>1)[0]+1)
                    central = [r for r in runs if len(r)>5 and r[0]<=256<=r[-1]]
                    bounds = [int(central[0][0]),int(central[0][-1])] if central else None
                    item[label] = ({'bounds_px_from_center':[bounds[0]-256,bounds[1]-256],
                                    'bounds_H':[round((x-256)/704,4) for x in bounds],
                                    'touches_center':bounds[0]==256 or bounds[1]==256}
                                   if bounds else None)
                    if bounds:
                        # Paired short edge markers, offset vertically so both
                        # remain legible when the two silhouettes coincide.
                        for x in bounds:
                            canvas[y+dy,max(0,x-4):min(512,x+5),:3] = color
                            canvas[max(0,y+dy-2):min(768,y+dy+3),x,:3] = color
                waist_sections[f'{z:.2f}'] = item
        img=bpy.data.images.new('Figure overlay',width=512,height=768,alpha=True)
        img.pixels.foreach_set(canvas.ravel()); img.filepath_raw=str(output/(view+'-overlay.png')); img.file_format='PNG'; img.save(); bpy.data.images.remove(img)
        rows={}
        # Physical image origin is bottom-left; 32..736 is the reference
        # head/sole interval, whose midpoint defines the normalised height H.
        for label,z in [('shoulders',.80),('chest',.72),('waist',.60),('hip',.50),('hem',.40),('thigh',.34),('knee',.27),('calf',.16),('ankle',.07)]:
            y=round(32+704*z); bounds=[]
            for mask in (rmask,mmask):
                xs=np.flatnonzero(mask[y]); xs=xs[(xs>116)&(xs<396)]
                bounds.append([round((float(xs.min())-256)/704,4),round((float(xs.max())-256)/704,4)] if xs.size else None)
            rows[label]={'height_H':z,'reference_bounds_H':bounds[0],'model_bounds_H':bounds[1]}
        results[view]=rows
    (output/'figure-silhouette-metrics.json').write_text(json.dumps({'source_views':str(views),'warning':'Projected outer bounds include arms, medals, sword and cast shadows; consult overlay. Front/back horizontal = lateral, profile horizontal = depth. No forced alignment.','views':results,'front_waist_center_runs':waist_sections},indent=2),encoding='utf-8')


if __name__ == '__main__':
    import argparse, sys
    parser=argparse.ArgumentParser()
    parser.add_argument('--views',required=True); parser.add_argument('--output',required=True)
    options=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    comparison(options.views,options.output)




