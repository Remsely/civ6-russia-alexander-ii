"""Compare the forehead outlines and cheek sections at fixed modeling cameras."""
import argparse
from pathlib import Path
import json
import hashlib
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
REF = HERE.parents[1] / 'source/alexander-ii-1860s/modeling/heads'
OFFSETS = (0,15,28,40,52,65,77,90,103,115,126)
ROWS = (114,128,145,160,177,195,213,229,278,288,298,306,315,322,331,340,350,360,372,385,400,417,432,443,452,461,470)


def measure(path):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    sys.path.insert(0,str(HERE))
    from portrait_eye_registration import PIXEL, FRONT_Z
    from facial_pose import skin_surface
    sc = bpy.data.scenes['WORK']
    bpy.context.window.scene = sc
    sc.frame_set(1)
    body = sc.objects['Alexander II | Body']
    multi = next(mod for mod in body.modifiers if mod.type=='MULTIRES')
    multi.levels = multi.render_levels
    bpy.context.view_layer.update()
    points,faces = skin_surface(body,triangles=True)
    tree = BVHTree.FromPolygons(points,faces,all_triangles=True)
    rows = {}
    for row in ROWS:
        values = []
        for u in OFFSETS:
            origin = Vector((.23,u*PIXEL,FRONT_Z+(362-row)*PIXEL))
            point,*_ = tree.ray_cast(origin,Vector((-1,0,0)),.30)
            values.append(round(point.x*1000,3) if point is not None else None)
        rows[row] = values
    path.write_text(json.dumps({'u':OFFSETS,'rows':rows,
                                'sha256':hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest()}),encoding='utf8')


def contour(image,ref=False):
    pixels = np.asarray(image,dtype=int)
    return pixels[:,:,0]-pixels[:,:,2]>12 if ref else pixels[:,:,3]>127


def sheet(before,after,old_depth,new_depth):
    from PIL import Image, ImageDraw
    from comparison_sheets import font,registered
    bg,ink,teal,amber = '#f6f4ef','#282c2a','#20879a','#dc8c34'
    panel = Image.new('RGB',(1160,1122),bg)
    draw = ImageDraw.Draw(panel)
    draw.text((18,8),'Лоб, боковые плоскости головы и объём щеки',font=font(24),fill=ink)
    audits = [json.loads((d/'audit.json').read_text()) for d in (before,after)]
    depth = [json.loads(p.read_text()) for p in (old_depth,new_depth)]
    for audit,record in zip(audits,depth):
        if audit['input_sha256']!=record['sha256']:
            raise ValueError('Surface sections do not belong to the reviewed file')
    metrics = {}
    def tile(image,box,at,size):
        rgba = image.convert('RGBA').crop(box).resize(size,Image.Resampling.LANCZOS)
        bk = Image.new('RGBA',size,'#737575')
        bk.alpha_composite(rgba)
        panel.paste(bk.convert('RGB'),at)
    cols = (20,403,786)
    for i,title in enumerate(('Референс','До правки','После правки')):
        draw.text((cols[i],50),title,font=font(19),fill=ink)
    for idx,side in enumerate(('right','left')):
        view = 'head-'+side
        registered(*audits,view)
        frames = [Image.open(REF/('profile-nose-'+side+'.png')).convert('RGBA')]
        frames += [Image.open(folder/(view+'.png')).convert('RGBA') for folder in (before,after)]
        rows = np.arange(106,285)
        extreme = -1 if side=='right' else 0
        masks = [contour(im, i == 0) for i, im in enumerate(frames)]
        paths = [np.array([np.flatnonzero(mask[row])[extreme] for row in rows]) for mask in masks]
        anchor = (rows>=265)&(rows<282)
        offset = int(np.rint(np.median(paths[1][anchor]-paths[0][anchor])))
        test = (rows>=123)&(rows<=218)
        metrics[side] = {'horizontal_reference_translation_px':offset,
                         'mean_forehead_error_px':[round(float(abs(path-paths[0]-offset)[test].mean()),2) for path in paths[1:]]}
        for i,(im,measured) in enumerate(zip(frames,paths)):
            x0 = cols[i]; y0 = 79+223*idx
            marks = ImageDraw.Draw(im)
            target = paths[0]+(offset if i else 0)
            marks.line([(int(x),int(y)) for x,y in zip(target,rows)],fill=amber,width=2)
            if i:
                marks.line([(int(x),int(y)) for x,y in zip(measured,rows)],fill=teal,width=1)
            for row in (120,145,175,205,225,272):
                n = row-rows[0]; x = int(target[n]); m = int(measured[n])
                marks.line(((x-5,row),(x+5,row)),fill=amber,width=1)
                if i: marks.line(((m,row-3),(m,row+3)),fill=teal,width=2)
            center = 347 if side=='right' else 155
            if i: center += offset
            tile(im,(center-134,97,center+134,246),(x0,y0),(355,197))
            if i==0: draw.text((x0,y0+196),'Правый профиль' if idx==0 else 'Левый профиль',font=font(14),fill=ink)
    draw.text((20,527),'Оранжевый контур — референс. Голубой — силуэт модели. Профили совмещены по спинке носа.',font=font(16),fill=ink)
    draw.text((20,564),'Скула, середина щеки, носогубный переход · независимый вид в три четверти',font=font(18),fill=ink)
    for i,p in enumerate((REF/'three-quarter.png',before/'head-three-quarter.png',after/'head-three-quarter.png')):
        tile(Image.open(p),(132,268,371,403),(cols[i],595),(355,201))
    draw.text((20,814),'Глубина поверхности кожи в сечениях',font=font(18),fill=ink)
    draw.text((20,846),'Сечения проходят от верхней скулы к нижней щеке. На фотографии показана область наблюдения.',font=font(15),fill=ink)
    # The historical photo is a separate three-quarter view. Only the model
    # supplies calibrated depth; its two curves share the same vertical scale.
    hist = Image.open(REF/'historical-photo-board.jpg')
    tile(hist,(785,289,1080,485),(20,880),(283,187))
    draw.text((20,1073),'С. Левицкий · Library of Congress',font=font(14),fill=ink)
    colors = ('#356794','#9b603e')
    for i,rec in enumerate(depth):
        x0=cols[i+1]; y0=1054
        for depth_x in range(70,89,5):
            yy=y0-(depth_x-70)*8
            draw.line((x0+29,yy,x0+350,yy),fill='#d7d5d1')
            draw.text((x0,yy-9),str(depth_x),font=font(12),fill=ink)
        for u,color in zip((77,90),colors):
            grid=[(r,rec['rows'][str(r)][rec['u'].index(u)]) for r in ROWS if 288<=r<=372]
            draw.line([(x0+29+(r-288)*3.72,y0-(val-70)*8) for r,val in grid],fill=color,width=3,joint='curve')
            metrics.setdefault('cheek_crest_to_lower_Hx1000',{}).setdefault(str(u),[]).append(
                round(max(val for r,val in grid if 298<=r<=322)-next(val for r,val in grid if r==350),3))
        draw.text((x0+23,1062),'288',font=font(13),fill=ink)
        draw.text((x0+109,1062),'Строка анфаса',font=font(14),fill=ink)
        draw.text((x0+320,1062),'372',font=font(13),fill=ink)
    draw.text((402,1093),'Синий · 77 px от середины лица. Охра · 90 px. Глубина — в тысячных роста.',font=font(14),fill=ink)
    panel.save(after/'craniofacial-planes.jpg',quality=96)
    (after/'craniofacial-planes.json').write_text(json.dumps(metrics,indent=2),encoding='utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest='mode',required=True)
    modes.add_parser('measure').add_argument('output',type=Path)
    report=modes.add_parser('sheet')
    for part in ('before','after','old_depth','new_depth'): report.add_argument(part,type=Path)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
    if args.mode=='measure': measure(args.output)
    else: sheet(args.before,args.after,args.old_depth,args.new_depth)
