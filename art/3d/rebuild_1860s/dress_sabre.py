"""The closed, belt-hung dress sabre seen on the approved portrait."""
from math import cos, sin, tau

from mathutils import Vector

from regalia import material, piping, surface


def loft(col,name,rows,metal):
    count=len(rows[0])
    polygons=[(j*count+i, j*count+(i+1)%count, (j+1)*count+(i+1)%count, (j+1)*count+i)
              for j in range(len(rows)-1) for i in range(count)]
    polygons.extend((tuple(range(count-1,-1,-1)),tuple(range((len(rows)-1)*count,len(rows)*count))))
    return surface(col,name,[p for row in rows for p in row],polygons,metal)


def build(col,coat,belt):
    iron=material("Dress sabre | Blued scabbard",(.073,.066,.061),.70,.39)
    brass=material("Dress sabre | Patinated brass",(.385,.225,.089),.72,.32)
    nickel=material("Dress sabre | Steel mounts",(.241,.215,.177),.73,.34)
    hide=material("Dress sabre | Morocco leather",(.045,.028,.018),.14,.50)
    cord=material("Dress sabre | Grey sword knot",(.265,.227,.178),.15,.61)
    def spine(t):
        return Vector((.068-.088*t-.047*t*t,.107+.018*t-.005*t*t,.550-.436*t))
    # Keep the scabbard straight in hanging position and clear the coat skirts.
    lift=0
    for i in range(33):
        p=spine(i/32)
        hit=coat.ray_cast(Vector((p.x,.28,p.z)),Vector((0,-1,0)),.26)[0]
        if hit is not None:
            lift=max(lift,hit.y+.0090-p.y)
    shift=Vector((0,lift,0))
    def ring(p,a,b):
        return [p+Vector((a*cos(i*tau/24),b*sin(i*tau/24),-.20*a*cos(i*tau/24))) for i in range(24)]
    def centre(t):
        return spine(t)+shift
    rows=[]
    for i in range(53):
        t=i/52
        taper=1-.26*t-.59*max(0,(t-.97)/.03)
        rows.append(ring(centre(t),.0102*taper,.0044*taper))
    loft(col,"Dress sabre.L | closed scabbard",rows,iron)
    for i,t in enumerate((0,.048,.205,.956)):
        end=t+.010
        w=(1-.26*t)
        loft(col,"Dress sabre.L | mount "+str(i+1),[ring(centre(k),.0106*w,.0050*w) for k in (t,end)],nickel)
    mouth=centre(0)
    def grip(t):
        return mouth+Vector((.016*t-.004*t*t,-.012*t,.065*t))
    loft(col,"Dress sabre.L | grip",[ring(grip(t/16),.0058+.0017*sin(t*tau/32),.0055) for t in range(17)],hide)
    wire=[grip(t/128)+Vector((.0066*cos(t*tau/12),.0057*sin(t*tau/12),0)) for t in range(129)]
    piping(col,"Dress sabre.L | grip wire",[wire],.00047,nickel)
    loft(col,"Dress sabre.L | pommel",[ring(grip(1)+Vector((0,0,z)),a,b) for z,a,b in
        ((-.001,.0072,.0064),(.002,.0074,.0068),(.0047,.0042,.004))],brass)
    # An oval guard, a worn tassel loop, and two separate hangers terminate
    # at the actual belt and the two visible suspension bands.
    guard=[]
    for j in range(49):
        t=j/48
        guard.append(grip(t)+Vector((.0145*sin(t*tau/2),-.026*sin(t*tau/2)**.75,.0005)))
    guard.extend((grip(1)+Vector((-.002,0,.002)),))
    piping(col,"Dress sabre.L | knuckle bow",[guard],.00205,brass)
    quillon=[mouth+Vector((-.015*j/20,.008*j/20,.0038*sin(j*tau/28))) for j in range(21)]
    piping(col,"Dress sabre.L | guard terminal",[quillon],.0019,brass)
    knot=[mouth+Vector((.006+.010*cos(t*tau/40),-.011+.008*sin(t*tau/40),.005+.019*sin(t*tau/40))) for t in range(40)]
    piping(col,"Dress sabre.L | sword knot",[knot],.0013,cord,True)
    tail=mouth+Vector((.010,-.015,.001))
    piping(col,"Dress sabre.L | cord tails",[[tail,tail+Vector((-.003,.001,-.017)),tail+Vector((-.004,.001,-.032))],
        [tail+Vector((.002,0,0)),tail+Vector((.001,-.001,-.015)),tail+Vector((-.001,-.001,-.028))]],.0012,cord)
    for j,(idx,t) in enumerate(((20,.052),(43,.209))):
        top=belt[idx][1]
        end=centre(t)+Vector((.002,.0048,0))
        path=[]
        for k in range(19):
            u=k/18
            p=top.lerp(end,u)+Vector((.005*(1 if j==0 else -1)*sin(u*tau/2),.006*sin(u*tau/2),-.010*sin(u*tau/2)))
            path.append(p)
        tangent=(end-top).normalized()
        lateral=tangent.cross(Vector((0,1,0))).normalized()
        band=[[p-.0023*lateral,p+.0023*lateral] for p in path]
        obj=surface(col,"Dress sabre.L | hanger "+str(j+1),[p for pair in band for p in pair],
                    [(2*k,2*k+1,2*k+3,2*k+2) for k in range(len(band)-1)],hide)
        obj.modifiers.new("Strap thickness","SOLIDIFY").thickness=.0010
        for label,point in (("belt",top),("scabbard",end)):
            loop=[point+.0033*Vector((cos(k*tau/20),0,sin(k*tau/20))) for k in range(20)]
            piping(col,f"Dress sabre.L | {label} ring {j+1}",[loop],.00085,brass,True)
