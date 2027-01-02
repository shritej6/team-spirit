import bpy, math, random, os
from mathutils import Vector
H=os.path.dirname(os.path.abspath(__file__))
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
def mat(name,col=(.5,.5,.5),metal=1,rough=.3,emit=None,power=0,img=None,aniso=0,alpha=None,noise=0):
    m=bpy.data.materials.new(name); m.use_nodes=True; n=m.node_tree.nodes; l=m.node_tree.links
    b=next(x for x in n if x.type=='BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value=(*col,1); b.inputs['Metallic'].default_value=metal; b.inputs['Roughness'].default_value=rough
    if aniso: b.inputs['Anisotropic'].default_value=aniso
    if emit: b.inputs['Emission Color'].default_value=(*emit,1); b.inputs['Emission Strength'].default_value=power
    if img and os.path.exists(os.path.join(H,img)):
        t=n.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(os.path.join(H,img)); l.new(t.outputs[0],b.inputs['Base Color'])
    if alpha:
        t=n.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(os.path.join(H,alpha)); t.image.colorspace_settings.name='Non-Color'; l.new(t.outputs[0],b.inputs['Alpha'])
    if noise:  # fine wear in the roughness, so that light breaks on the metal
        c=n.new('ShaderNodeTexCoord'); mp=n.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(3,60,60)
        t=n.new('ShaderNodeTexNoise'); t.inputs['Scale'].default_value=2.2; t.inputs['Detail'].default_value=3
        r=n.new('ShaderNodeMapRange'); r.inputs['To Min'].default_value=rough-noise; r.inputs['To Max'].default_value=rough+noise
        l.new(c.outputs['Object'],mp.inputs[0]); l.new(mp.outputs[0],t.inputs['Vector']); l.new(t.outputs[0],r.inputs[0]); l.new(r.outputs[0],b.inputs['Roughness'])
    return m
def bsdf(m): return next(x for x in m.node_tree.nodes if x.type=='BSDF_PRINCIPLED')
def box(name,c,s,m,bev=.01,parent=None,seg=2):
    x,y,z=[v/2 for v in s]
    me=bpy.data.meshes.new(name); me.from_pydata([(a*x,b*y,d*z) for a in(-1,1) for b in(-1,1) for d in(-1,1)],[],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)])
    o=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(o); o.location=c; me.materials.append(m)
    if bev:
        k=o.modifiers.new('b','BEVEL'); k.width=bev; k.segments=seg; k.limit_method='ANGLE'
    if parent: o.parent=parent
    return o
def plane(name,pts,m,parent=None):
    me=bpy.data.meshes.new(name); me.from_pydata(pts,[],[(0,1,2,3)]); u=me.uv_layers.new()
    for i,v in enumerate([(0,0),(1,0),(1,1),(0,1)]): u.data[i].uv=v
    o=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(o); me.materials.append(m)
    if parent: o.parent=parent
    return o
def cyl(name,c,r,h,m,rot=(0,0,0),parent=None,v=48,bev=.006):
    bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=h,location=c,rotation=rot,vertices=v); o=bpy.context.object; o.name=name; o.data.materials.append(m)
    for p in o.data.polygons: p.use_smooth=len(p.vertices)==4
    k=o.modifiers.new('b','BEVEL'); k.width=bev; k.segments=2; k.limit_method='ANGLE'
    if parent: o.parent=parent
    return o
def curve(name,pts,r,m,parent=None,res=24):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.bevel_depth=r; cu.bevel_resolution=2; cu.resolution_u=res
    s=cu.splines.new('BEZIER'); s.bezier_points.add(len(pts)-1)
    for p,(co,hl,hr) in zip(s.bezier_points,pts): p.co=co; p.handle_left=hl; p.handle_right=hr
    o=bpy.data.objects.new(name,cu); bpy.context.collection.objects.link(o); cu.materials.append(m)
    if parent: o.parent=parent
    return o
W,D,Z=4.5,4.6,.86   # width, depth, height; the front is at y=0, the back at y=D
GOLD=(1,.52,.12); RED=(1,.03,.015)
def materials():
    M={}
    M['silver']=mat('silver',(.62,.61,.59),1,.27,aniso=.5,noise=.09)
    M['dark']=mat('dark',(.05,.05,.052),1,.38)
    M['black']=mat('black',(.012,.012,.013),.3,.5)
    M['gold']=mat('gold',(.95,.58,.16),1,.22)
    M['grille']=mat('grille',(.3,.29,.27),.9,.34,img='hexc.png')
    M['pcb']=mat('pcb',metal=.35,rough=.42,img='pcb.png')
    M['fin']=mat('fin',(.72,.71,.69),1,.24)
    M['led']=mat('led',(1,.8,.5),0,.4,GOLD,7)
    M['lamp']=mat('lamp',(1,.9,.7),0,.4,(1,.78,.45),6)
    return M
def server(M):
    R=bpy.data.objects.new('server',None); bpy.context.collection.objects.link(R)
    t=.05
    box('tray',(0,D/2,.03),(W,D,.05),M['dark'],parent=R)
    for s in(-1,1): box('side',(s*(W/2-t/2),D/2,Z/2),(t,D,Z),M['silver'],.012,R)
    box('back',(0,D-t/2,Z/2),(W,t,Z),M['silver'],.012,R)
    plane('board',[(-W/2+.06,.75,.07),(W/2-.06,.75,.07),(W/2-.06,D-.1,.07),(-W/2+.06,D-.1,.07)],M['pcb'],R)
    # front: a frame with 24 drives
    box('ftop',(0,.06,Z-.03),(W,.16,.06),M['silver'],.014,R); box('fbot',(0,.06,.03),(W,.16,.06),M['silver'],.014,R)
    n=24; iw=W-.16; p=iw/n
    box('fback',(0,.5,Z/2),(iw,.02,Z-.1),M['black'],0,R)
    leds=[]
    for i in range(n):
        x=-iw/2+p*(i+.5); z0,z1=.075,Z-.075
        for s in(-1,1): box('dr',(x+s*(p/2-.011),.05,Z/2),(.016,.16,z1-z0),M['silver'],.004,R,1)
        box('drt',(x,.04,z1-.035),(p-.03,.1,.07),M['dark'],.006,R,1); box('latch',(x,.0,z0+.06),(p-.05,.07,.075),M['gold'] if 0 else M['silver'],.008,R,1)
        box('tab',(x,-.037,z0+.06),(p-.075,.006,.04),M['gold'],.002,R,1)
        plane('gr',[(x-p/2+.02,.03,z0+.1),(x+p/2-.02,.03,z0+.1),(x+p/2-.02,.03,z1-.07),(x-p/2+.02,.03,z1-.07)],M['grille'],R)
        box('led',(x,-.012,z1-.035),(.045,.006,.012),M['led'],0,R)
    for s in(-1,1):
        box('ear',(s*(W/2+.09),.0,Z/2),(.2,.1,Z),M['silver'],.016,R)
        box('lamp',(s*(W/2+.09),-.052,Z/2),(.05,.012,Z*.5),M['lamp'],.004,R)
        for z in(.09,Z-.09): cyl('screw',(s*(W/2+.09),-.055,z),.035,.02,M['gold'],(math.pi/2,0,0),R,6,.003)
    # fans behind the drives
    for i in range(5):
        x=-1.72+i*.86
        box('fanbox',(x,.78,.44),(.8,.3,.7),M['dark'],.02,R)
        cyl('fanring',(x,.78,.805),.27,.03,M['silver'],parent=R); cyl('fanhole',(x,.78,.815),.24,.03,M['black'],parent=R); cyl('hub',(x,.78,.83),.08,.03,M['dark'],parent=R)
        for k in range(7):
            b=box('blade',(x+.155*math.cos(k*.897),.78+.155*math.sin(k*.897),.833),(.15,.07,.008),M['dark'],0,R); b.rotation_euler=(.5,0,k*.897)
    # three blocks: worker, main process, worker
    cores=[]
    for i,x in enumerate((-1.35,0,1.35)):
        sink=mat(f'glow{i}',(.9,.6,.25),0,.4,GOLD,5); cores.append(sink)
        box('socket',(x,2.15,.1),(1.02,1.1,.06),M['silver'],.012,R)
        box('glow',(x,2.15,.155),(.94,1.02,.05),sink,.006,R)
        box('base',(x,2.15,.215),(.98,1.06,.06),M['fin'],.008,R)
        for k in range(23): box('fin',(x-.47+k*.0427,2.15,.45),(.012,1.04,.42),M['fin'],.002,R,1)
        box('cap',(x,2.15,.69),(.8,.72,.05),M['black'],.02,R); box('capg',(x,2.15,.72),(.7,.62,.012),sink,.012,R); box('capi',(x,2.15,.73),(.6,.52,.014),M['dark'],.012,R); box('capc',(x,2.15,.74),(.24,.2,.012),sink,.01,R)
        for sx in(-1,1):
            for sy in(-1,1): cyl('bolt',(x+sx*.5,2.15+sy*.56,.16),.035,.16,M['gold'],parent=R,v=16)
    # memory rows, between and beside
    for x0 in(-2.02,-.69,.66,2.0):
        for k in range(4 if abs(x0)<1 else 3):
            x=x0+(k-1.2)*.07*(1 if abs(x0)<1 else .8)
            box('dimm',(x,2.15,.3),(.02,1.15,.42),M['black'],.002,R,1); box('dimt',(x,2.15,.515),(.024,1.15,.02),M['gold'],.002,R,1)
    random.seed(7)
    for i,x in enumerate((-1.62,-.55,.5,1.58)):
        box('card',(x,3.72,.36),(.86,1.25,.52),M['silver'] if i in(0,3) else M['dark'],.02,R); box('vent',(x,3.72,.628),(.62,.95,.012),M['black'],.003,R)
        for k in range(9): box('slat',(x,3.3+k*.105,.637),(.6,.03,.012),M['silver'],.003,R,1)
    for k in range(26):
        x=random.uniform(-2.05,2.05); y=random.choice([1.18,1.3,1.42,2.9,2.98]); cyl('cap',(x,y,.14),.035,.15,random.choice([M['silver'],M['dark'],M['gold']]),parent=R,v=20)
    for s in(-1,1):
        for k in range(5):
            x=s*(2.13-k*.03)
            curve('cable',[((x,1.0,.3+.05*k),(x,.9,.3),(x,1.5,.2+.05*k)),((x-s*.02,3.1,.25+.05*k),(x,2.6,.2+.05*k),(x-s*.05,3.4,.3+.05*k))],.016,M['gold'] if k%2 else M['dark'],R)
    lid=bpy.data.objects.new('lid',None); bpy.context.collection.objects.link(lid); lid.parent=R
    box('lidp',(0,D/2+.07,Z+.012),(W,D-.14,.03),M['silver'],.01,lid)
    for x in(-1.5,1.5): box('lidr',(x,1.5,Z+.028),(1.1,1.9,.008),M['silver'],.006,lid)
    box('lidl',(0,.7,Z+.03),(.7,.14,.01),M['dark'],.006,lid)
    return R,lid,cores
def area(name,loc,target,size,power,col=(1,1,1)):
    d=bpy.data.lights.new(name,'AREA'); d.shape='RECTANGLE'; d.size,d.size_y=size; d.energy=power; d.color=col
    o=bpy.data.objects.new(name,d); bpy.context.collection.objects.link(o); o.location=loc; o.rotation_euler=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); o.visible_camera=False
    return o
