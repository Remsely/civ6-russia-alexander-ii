"""Plot measured WORK displacements as a front and oblique projection of vertex samples."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

a, b = [np.load(Path(p)/"0.npy", allow_pickle=False) for p in sys.argv[1:3]]
d = np.linalg.norm((a-b).astype(float), axis=1)*1000
idx = a[:,2] >= .83
a,d = a[idx],d[idx]
img = Image.new("RGB",(2160,1390),"#f6f7fa")
canvas = ImageDraw.Draw(img)
navy = "#192c43"


def label(x,y,s,size=32,bold=False,color=navy):
    font = ImageFont.truetype("C:/Windows/Fonts/"+("arialbd.ttf" if bold else "arial.ttf"),size)
    canvas.text((x,y),s,font=font,fill=color)


label(90,60,"Локальная деформация щеки",64,True)
label(90,151,"Сохранённая копия  /  WORK  /  нейтральная поза  /  смещение в миллиметрах",34)
colors = ["#139591","#d9bb35","#f28732","#cc3b28"]
thresholds = [.001,.05,.15,.3]
for panel,angle in enumerate([0,55]):
    theta = np.radians(angle)
    x,y,z = a.T
    screen = y*np.cos(theta)-x*np.sin(theta)
    depth = x*np.cos(theta)+y*np.sin(theta)
    ox = 565+panel*1020
    xx = ox+(screen-(screen.min()+screen.max())/2)*5100
    yy = 335+(.997-z)*5100
    label(ox-420,240,("Анфас" if panel==0 else "Поворот на 55°"),36,True)
    # A scatter plot, not a shaded surface. Draw the displaced samples on top.
    for i in np.argsort(depth):
        p,q = float(xx[i]),float(yy[i])
        r = 2.45
        canvas.ellipse((p-r,q-r,p+r,q+r),fill="#a9bacc")
    for i in np.argsort(d):
        if d[i]<.001:
            continue
        p,q = float(xx[i]),float(yy[i])
        r = 4
        canvas.ellipse((p-r,q-r,p+r,q+r),fill=colors[np.searchsorted(thresholds,d[i],side='right')-1])
for j,(txt,c) in enumerate(zip(["< 0,001","0,001–0,05","0,05–0,15","0,15–0,30","≥ 0,30"],["#a9bacc"]+colors)):
    x=100+340*j
    canvas.rounded_rectangle((x,1240,x+40,1280),7,fill=c)
    label(x+58,1240,txt)
label(1800,1234,("макс. %.3f"%d.max()).replace(".",","),34,True)
label(100,1312,f"Показаны вершины кожи без волос. Цветом выделены {int((d>=.001).sum())} вершин со смещением от 1 мкм.",29)
img.save(sys.argv[3])
