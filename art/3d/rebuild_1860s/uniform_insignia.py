"""Model the paired epaulettes, right aiguillette and the visible orders."""
from math import cos, pi, sin, tau

import bpy
from mathutils import Vector

from regalia import garment_tree, material, piping, surface


def disk(col,name,point,radius,metal,depth=0):
    center = point(0,0,depth+.0003)
    ring = [point(radius*cos(i*tau/40),radius*sin(i*tau/40),depth) for i in range(40)]
    return surface(col,name,[center,*ring],[(0,i+1,(i+1)%40+1) for i in range(40)],metal)


def shoulder(col,side,cloth,metal,bright,scarlet):
    suffix = "L" if side>0 else "R"
    label = "Epaulette."+suffix
    def top(x,y,d=0):
        pos,_,_,_ = cloth.ray_cast(Vector((x,side*y,1.02)),Vector((0,0,-1)),.34)
        if pos is None:
            # The neck opening can run under the inner end of the tongue.
            # Bridge it on the same plane as the nearest actual shoulder cloth.
            for radius in (.004,.009,.015,.022):
                support = [cloth.ray_cast(Vector((x+radius*cos(i*tau/8),side*y+radius*sin(i*tau/8),1.02)),
                                      Vector((0,0,-1)),.27)[0] for i in range(8)]
                heights = sorted(p.z for p in support if p is not None)
                if heights:
                    pos = Vector((x,side*y,heights[len(heights)//2]))
                    break
            if pos is None:
                raise ValueError(f"Missing shoulder at {x}, {y}")
        return Vector((x,side*y,pos.z+d))
    # Cloth-backed tongue runs under the collar fastener and the bullion crescent.
    rows = []
    braid = []
    for i in range(15):
        f=i/14
        y=.061+.041*f
        w=.0028+.0076*min(1,sin(pi*min(f/.43,1)/2))
        row=[]
        xcenter=.046*(1-f)+.029*f
        for dx in (-w,w):
            p=top(xcenter+dx,y,.0013)
            if f>.66:
                # The outer end disappears under the metal crescent.
                p.z-=.0045*((f-.66)/.34)
            row.append(p)
        rows.append(row)
        if i in range(2,10):
            braid.append([row[0].lerp(row[1],j)+Vector((0,0,.0005)) for j in (.25,.75)])
    strap = surface(col,label+" | tongue",[p for row in rows for p in row],
                    [(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(rows)-1)],metal)
    strap.modifiers.new("Strap thickness","SOLIDIFY").thickness = .001
    piping(col,label+" | gold cord",[[row[j] for row in rows] for j in (0,1)],.0013,metal)
    piping(col,label+" | embroidered shoulder tab",braid,.00065,scarlet)
    def plate(t,r,h=0):
        x=.029+.035*r*cos(t)
        y=.110+.027*r*sin(t)
        return Vector((x,side*y,.8105-.36*(y-.11)-.004*r*r+.010*(1-r*r)+h))
    rings = [(.04,.0018),(.42,.00175),(.72,.0012),(.90,.0018),(1,.0004),(1,-.0026),(.91,-.0035)]
    n=64
    verts=[plate(i*tau/n,r,h) for r,h in rings for i in range(n)]
    faces = [(i+j*n,(i+1)%n+j*n,(i+1)%n+(j+1)*n,i+(j+1)*n)
             for j in range(len(rings)-1) for i in range(n)]
    faces.extend((tuple(range(n-1,-1,-1)), tuple(range((len(rings)-1)*n,len(rings)*n))))
    surface(col,label+" | bullion crescent",verts,faces,metal)
    lines=[[plate(i*tau/n,r,.0026) for i in range(n)] for r in (.46,.72,.93)]
    piping(col,label+" | raised rings",lines,.00085,bright,True)
    twists=[]
    for i in range(76):
        t=i*tau/76
        twists.append([plate(t+.021*(j/6-.5),.75+.15*j/6,.0028+.0006*sin(pi*j/6)) for j in range(7)])
    piping(col,label+" | bullion stitching",twists,.00078,bright)
    bullion,panels=[],[]
    for i in range(40):
        t=-.45*pi+i*1.90*pi/39
        if sin(t)<-.67:
            continue
        start=plate(t,.97,-.0011)
        end=start+Vector((.011*cos(t),side*.014*sin(t),-.030-.004*sin(t)-.0017*cos(3*t)))
        axis=(end-start).normalized()
        p=axis.cross(Vector((0,1,0))).normalized()
        q=axis.cross(p)
        first=len(bullion)
        for j in range(27):
            f=j/26
            center=start.lerp(end,f)+Vector((.0012*cos(t),side*.0012*sin(t),0))*sin(pi*f)
            for k in range(8):
                a=k*tau/8
                r=.00218+.00044*cos(6.4*tau*f-a)
                r*=min(1,.13+(1-f)*13)
                bullion.append(center+r*(p*cos(a)+q*sin(a)))
                if j:
                    s=first+(j-1)*8
                    panels.append((s+k,s+(k+1)%8,s+8+(k+1)%8,s+8+k))
        panels.append(tuple(first+26*8+k for k in range(8)))
    surface(col,label+" | coiled bullion fringe",bullion,panels,metal)
    p=top(.044,.065,.0033)
    disk(col,label+" | button",lambda x,y,d:p+Vector((x,y,d)),.00375,bright)


def chest_point(tree,y,z,depth):
    pos,normal,_,_ = tree.ray_cast(Vector((.32,y,z)),Vector((-1,0,0)),.5)
    if pos is None:
        raise ValueError(f"Missing breast facing at {y}, {z}")
    if normal.x<0:
        normal.negate()
    return pos+normal*depth


def badges(col,cloth,gold,silver,enamel,scarlet,blue):
    make = lambda y,z: lambda u,v,d: chest_point(cloth,y+u,z+v,.0020+d)
    ribbons=(("St George", (scarlet,enamel,gold,enamel,gold)),("Medal I",(scarlet,scarlet,scarlet)),
             ("Medal II",(blue,blue,blue)),("Medal III",(scarlet,scarlet,scarlet)),("Medal IV",(blue,blue,blue)))
    for i,(name,colors) in enumerate(ribbons):
        local=make(.017+i*.0093,.765+i*.0010)
        w=.00445
        verts=[]; faces=[]
        for j in range(len(colors)+1):
            x=-w+2*w*j/len(colors)
            verts.extend((local(x,.0075,.0011),local(x,-.0047+.0021*abs(x)/w,.0020)))
            if j:
                faces.append((2*j-2,2*j-1,2*j+1,2*j))
        obj=surface(col,"Orders | "+name+" ribbon",verts,faces,colors[0])
        for j,c in enumerate(colors):
            if c.name not in obj.data.materials: obj.data.materials.append(c)
            obj.data.polygons[j].material_index=obj.data.materials.find(c.name)
        point = lambda u,v,d: local(u,v-.0107,d+.0016)
        if i in (0,2,4):
            pts=[]
            for arm in range(4):
                for angle,r in ((-.64,.0021),(-.41,.0057),(.41,.0057),(.64,.0021)):
                    t=arm*pi/2+angle
                    pts.append(point(r*cos(t),r*sin(t),.0008))
            surface(col,"Orders | cross "+str(i+1),[point(0,0,.001),*pts],
                    [(0,j+1,(j+1)%len(pts)+1) for j in range(len(pts))],silver if i!=4 else gold)
            disk(col,"Orders | cross medallion "+str(i+1),point,.0020,scarlet,.0010)
        else:
            disk(col,"Orders | pendant "+str(i+1),point,.0054,gold)
            disk(col,"Orders | pendant relief "+str(i+1),point,.0045,silver if i==1 else gold,.00045)
    for i,(y,z,r) in enumerate(((.082,.728,.0150),(.074,.695,.0129),(.067,.666,.0108))):
        point=make(y,z)
        verts=[point(0,0,.0023)]
        rays=64
        for j in range(rays):
            t=j*tau/rays+pi/8
            k=(1,.67,.74,.58,.65,.58,.74,.67)[j%8]
            verts.append(point(r*k*cos(t),r*k*sin(t),.00065 if j%2 else .0017))
        surface(col,"Orders | breast star "+str(i+1),verts,[(0,j+1,(j+1)%rays+1) for j in range(rays)],
                (silver,gold,silver)[i])
        for mult,metal,h in ((.41,gold,.0022),(.30,enamel,.0026),(.16,(scarlet,gold,scarlet)[i],.003)):
            disk(col,"Orders | star centre "+str(i+1),point,mult*r,metal,h)


def aiguillette(col,trees,gold,bright):
    paths=[]
    for i,(lowest,right,left) in enumerate(((.725,-.103,-.042),(.701,-.109,-.041),(.680,-.116,-.045))):
        one=[]
        for j in range(73):
            t=j/72
            y=right+(left-right)*t
            z=(1-t)*.797+t*(.757-i*.005)-(.777-lowest)*4*t*(1-t)
            one.append(chest_point(trees,y,z,.0025+i*.0003))
        # Gold braid hangs across the hollow between the sleeve cap and chest.
        # Use the supporting chord there, instead of tracing the armhole crevice.
        for j in range(1,30):
            x=one[0].x+(one[30].x-one[0].x)*j/30
            one[j].x=max(one[j].x,x)
        for _ in range(12):
            x=[p.x for p in one]
            for j in range(1,len(one)-1):
                one[j].x=max(x[j],.25*x[j-1]+.50*x[j]+.25*x[j+1])
        # The bindings at the breast lie underneath the silk.
        for j in range(63,73):
            one[j].x -= .005*(j-63)/9
        paths.append(one)
    piping(col,"Aiguillette.R | braided loops",paths,.00205,gold)
    stitches=[]
    for line in paths:
        rope=[]
        for i,p in enumerate(line):
            tangent=(line[min(len(line)-1,i+1)]-line[max(0,i-1)]).normalized()
            u=tangent.cross(Vector((1,0,0))).normalized()
            v=tangent.cross(u)
            rope.append(p+.00128*(cos(i*1.76)*u+sin(i*1.76)*v))
        stitches.append(rope)
    piping(col,"Aiguillette.R | twisted gold",stitches,.0007,bright)


def build(col,coat,outer):
    gold=material("Orders | Gold bullion",(.52,.278,.073),.70,.37)
    bright=material("Orders | Gold wire",(.84,.515,.150),.74,.29)
    silver=material("Orders | Silver rays",(.63,.63,.58),.76,.30)
    enamel=material("Orders | Dark enamel",(.013,.022,.024),.19,.23)
    scarlet=material("Orders | Carmine silk",(.35,.018,.012),.03,.42,.32)
    blue=material("Orders | Turquoise ribbon",(.025,.233,.299),.04,.40,.28)
    silk=bpy.data.objects["Order of St Andrew | shoulder sash"]
    tree=garment_tree([*outer,silk])
    for side in (-1,1):
        shoulder(col,side,tree,gold,bright,scarlet)
    badges(col,garment_tree(coat),gold,silver,enamel,scarlet,blue)
    aiguillette(col,garment_tree(outer),gold,bright)
