# Section I scenes.  python s1.py dc|frb|frs|ab  percent samples [only=pass,pass] [lv=0,1,..]
import sys,os,json,math,random,time; H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
from model import *
from bpy_extras.object_utils import world_to_camera_view
AV=sys.argv[sys.argv.index('--'):] if '--' in sys.argv else sys.argv
shot,pct,spp=AV[1],int(AV[2]),int(AV[3])
opt=dict(a.split('=') for a in AV[4:])
reset(); M=materials()
s=bpy.context.scene; w=s.world=bpy.data.worlds.new('w'); w.use_nodes=True
for n in w.node_tree.nodes:
    if n.type=='BACKGROUND': n.inputs[1].default_value=0
c=bpy.data.cameras.new('c'); cam=bpy.data.objects.new('c',c); s.collection.objects.link(cam); s.camera=cam
def look(p,t,lens): cam.location=p; cam.rotation_euler=(Vector(t)-Vector(p)).to_track_quat('-Z','Y').to_euler(); c.lens=lens
r=s.render; r.engine='CYCLES'; cy=s.cycles; cy.device='CPU'; cy.samples=spp; cy.use_denoising=True; cy.denoiser='OPENIMAGEDENOISE'
cy.max_bounces=4; cy.diffuse_bounces=1; cy.glossy_bounces=4; cy.use_adaptive_sampling=True; cy.adaptive_threshold=.03; cy.sample_clamp_indirect=3; cy.caustics_reflective=cy.caustics_refractive=False
if opt.get('dev')=='gpu':
    pr=bpy.context.preferences.addons['cycles'].preferences
    for ty in('OPTIX','CUDA','METAL'):
        try:
            pr.compute_device_type=ty; pr.get_devices()
            if any(d.type==ty for d in pr.devices): break
        except Exception as ex: print('no',ty,ex)
    for d in pr.devices: d.use=(d.type!='CPU'); print('DEVICE',d.name,d.type,d.use,flush=True)
    cy.device='GPU'
r.use_persistent_data=True; r.resolution_percentage=pct
r.image_settings.file_format='OPEN_EXR'; r.image_settings.color_depth='16'; r.image_settings.exr_codec=opt.get('codec','ZIP')
OUT=f'{H}/out/{shot}{pct}'; os.makedirs(OUT,exist_ok=True)
L={}
def add(n,*a): L[n]=area(n,*a); return L[n]
def lights(on):
    for o in L.values(): o.hide_render=not on
EM={}   # emission materials: name -> (material, full strength)
def emit(**k):
    for n,(m,p) in EM.items(): bsdf(m).inputs['Emission Strength'].default_value=p*k.get(n,0)
def render(name):
    f=f'{OUT}/{name}.exr'
    if 'only' in opt and name.split('_')[0] not in opt['only'].split(','): return
    if os.path.exists(f): return
    t=time.time(); r.filepath=f; bpy.ops.render.render(write_still=True); print('DONE',name,round(time.time()-t,1),flush=True)
def scr(v):
    a=world_to_camera_view(s,cam,Vector(v)); return (a.x,1-a.y)
def collect(R,name):
    col=bpy.data.collections.new(name)
    def rec(o):
        for cc in list(o.users_collection): cc.objects.unlink(o)
        col.objects.link(o)
        for ch in o.children: rec(ch)
    rec(R); return col
def inst(col,loc):
    e=bpy.data.objects.new('i',None); e.instance_type='COLLECTION'; e.instance_collection=col; e.location=loc; s.collection.objects.link(e); return e
EM['led']=(M['led'],7); EM['lamp']=(M['lamp'],6)
M['floor']=mat('floor',(.006,.006,.007),0,.16)
M['gold2']=mat('gold2',(.83,.62,.27),1,.2,noise=.06)
M['copper']=mat('copper',(.9,.45,.27),1,.25)
M['plat']=mat('plat',(.78,.79,.8),1,.22,aniso=.4,noise=.07)
M['anod']=mat('anod',(.02,.02,.022),1,.42,noise=.08)

DCM=shot=='dcm'
if shot in('dc','dcm'):
    R,lid,cores=server(M)
    for m_ in cores: bsdf(m_).inputs['Emission Strength'].default_value=0
    col=collect(R,'srv')
    NS=10; P=.92; Z0=.3; RW=5.3; OFF=W/2+.09     # the hero indicator sits at x=0
    HZ=Z0+5*P+Z/2
    for k in range(-8,9):
        x=k*RW+OFF
        for j in range(NS): inst(col,(x,0,Z0+j*P))
        for sd in(-1,1):
            box('post',(x+sd*2.58,-.03,5.1),(.1,.1,10.2),M['anod'],.01)
            box('sidep',(x+sd*2.6,2.4,5.1),(.06,4.8,10.2),M['anod'],.01)
        box('rtop',(x,2.3,10.05),(5.26,4.9,.3),M['anod'],.02); box('rbot',(x,2.3,.14),(5.26,4.9,.28),M['anod'],.02)
        box('badge',(x,-.09,10.05),(.9,.02,.07),M['gold2'],.004)
    # cable tray above the racks, and the one request on it
    for y in(.3,1.1): box('rail',(0,y,11.0),(100,.06,.16),M['plat'],.01)
    for k in range(-90,91): box('rung',(k*.55,.7,10.95),(.05,.86,.04),M['plat'],.0)
    for k in range(7): cyl('cab',(0,.42+k*.09,11.03),.035,100,M['anod'],(0,math.pi/2,0),v=10,bev=0)
    M['path']=mat('path',(1,.7,.3),0,.4,(1,.55,.14),9); EM['path']=(M['path'],9)
    xp=-2.58+OFF  # left post of the hero rack (its right post as seen is at +2.58)
    PATH=[(-48,-.02,11.0),(xp,-.02,11.0),(xp,-.1,10.9),(xp,-.1,HZ),(-.1,-.1,HZ)]
    for a,b in zip(PATH,PATH[1:]):
        a_,b_=Vector(a),Vector(b); d=b_-a_; o=cyl('pth',(a_+b_)/2,.016,d.length,M['path'],v=10,bev=0); o.rotation_euler=d.to_track_quat('Z','Y').to_euler()
    # the hero indicator: a gold ring with one warm-white light
    cyl('bez',(0,-.075,HZ),.088,.03,M['gold2'],(math.pi/2,0,0),v=96,bev=.006)
    cyl('bez2',(0,-.088,HZ),.062,.012,M['anod'],(math.pi/2,0,0),v=96,bev=.003)
    M['hero']=mat('hero',(1,.95,.85),0,.3,(1,.86,.66),14); EM['hero']=(M['hero'],14)
    cyl('hled',(0,-.093,HZ),.026,.006,M['hero'],(math.pi/2,0,0),v=64,bev=.002)
    plane('floor',[(-90,-70,0),(90,-70,0),(90,8,0),(-90,8,0)],M['floor'])
    add('key',(0,-10,17),(0,0,5),(20,2.2),1500,(1,.96,.9)); add('low',(0,-16,1.2),(0,0,4),(30,.8),260,(1,.9,.78))
    add('warm',(0,-3,14),(0,1,10),(40,.5),420,(1,.7,.4))
    add('mac',(-1.2,-3,HZ+1.4),(0,0,HZ),(.5,2.5),14,(1,.95,.9))      # a small light for the close pictures only
    if DCM:   # the true camera move: 150 pictures, from the one light back to the whole hall
        r.resolution_x,r.resolution_y=3840,2160; N=150
        e=lambda x:(lambda x:x*x*x*(x*(6*x-15)+10))(max(0,min(1,x)))
        c.dof.use_dof=True; c.dof.aperture_fstop=2.0
        def at(f):
            u=e(f/(N-1)); d=math.exp(math.log(1.5)+(math.log(38)-math.log(1.5))*u)
            look((.9*(1-u)**2*0+0,-d,HZ+1.2*u),(0,0,HZ+.2*u),100+(34-100)*u); c.dof.focus_distance=d
            k=e((f-31)/44); lights(True)
            for n_,o in L.items(): o.data.energy=BASE[n_]*k
            L['mac'].data.energy=14*e((f-25)/20)*(1-e((f-60)/30))
            emit(hero=1 if f>=13 else 0,led=e((f-56)/30),lamp=e((f-56)/30))
        BASE={n_:o.data.energy for n_,o in L.items()}; EM['lamp']=(M['lamp'],2.2)
        a,b=map(int,opt.get('fr','0-149').split('-')); st=int(opt.get('st',1)); G=[]
        for f in range(N):
            at(f); bpy.context.view_layer.update(); G.append([scr(Vector(p0).lerp(Vector(p1),j/40)) for p0,p1 in zip(PATH,PATH[1:]) for j in range(40)])
        json.dump(G,open(f'{OUT}/geo.json','w'))
        for f in range(a,b+1,st): at(f); render(f'{f:04d}')
        sys.exit(0)
    r.resolution_x,r.resolution_y=3200,1800
    LV=[40,100,250,625,1560]
    CP=(0,-40,HZ)
    geo={'lv':LV,'path':[],'hz':HZ}
    look(CP,(0,0,HZ),LV[0]); bpy.context.view_layer.update()
    for a,b in zip(PATH,PATH[1:]):
        for j in range(40): geo['path'].append(scr(Vector(a).lerp(Vector(b),j/40)))
    geo['racks']=[scr((k*RW+OFF,0,5)) for k in range(-8,9)]
    json.dump(geo,open(f'{OUT}/geo.json','w'))
    for i,f in enumerate(LV):
        if 'lv' in opt and str(i) not in opt['lv'].split(','): continue
        look(CP,(0,0,HZ),f)
        L['mac'].data.energy=14 if i>=3 else 0; EM['lamp']=(M['lamp'],2.2)
        lights(True); emit(); render(f'key_{i}')
        lights(False); emit(led=1,lamp=1); render(f'led_{i}')
        emit(hero=1); render(f'hero_{i}')
        if i<4: emit(path=1); render(f'path_{i}')

if shot in('frb','frs','frm'):
    gold=mat('fgold',(.92,.66,.26),1,.17,noise=.05); gold.name='fgold'
    sil=M['plat']; cop=M['copper']
    zs=[11.0,9.2,7.4,5.8,4.4]; rs=[3.0,2.75,2.5,2.25,2.0]
    cyl('flange',(0,0,12.5),3.3,.26,sil,v=160,bev=.02); cyl('neck',(0,0,13.4),1.2,1.6,M['anod'],v=96,bev=.03)
    for k in range(24): a=k*math.tau/24; cyl('fb',(3.1*math.cos(a),3.1*math.sin(a),12.66),.07,.08,sil,v=6,bev=.004)
    for i,(z,rr) in enumerate(zip(zs,rs)):
        cyl('plate',(0,0,z),rr,.15,gold,v=192,bev=.018)
        cyl('rim',(0,0,z-.1),rr-.12,.06,gold,v=192,bev=.01)
        zt=12.5 if i==0 else zs[i-1]
        for k in range(6):
            a=k*math.tau/6+i*.31; cyl('rod',((rr-.22)*math.cos(a),(rr-.22)*math.sin(a),(z+zt)/2),.055,zt-z,sil,v=16,bev=0)
            cyl('nut',((rr-.22)*math.cos(a),(rr-.22)*math.sin(a),z+.13),.1,.1,gold,v=6,bev=.006)
        for k in range(int(rr*14)):
            a=k*math.tau/int(rr*14); cyl('bolt',((rr-.07)*math.cos(a),(rr-.07)*math.sin(a),z+.085),.028,.03,sil,v=6,bev=0)
    random.seed(11); nl=44
    for k in range(nl):
        a=k*math.tau/nl+random.uniform(-.03,.03); rho=random.choice([.95,1.2,1.45,1.7]); m_=random.choice([cop,sil,gold,cop,M['plat']])
        last=random.choice([3,4,4,4]); pts=[]; zz=[12.5]+zs[:last+1]
        for j,z in enumerate(zz):
            p=Vector((rho*math.cos(a),rho*math.sin(a),z+.08)); pts.append((p,p+Vector((0,0,.35)),p-Vector((0,0,.35))))
            if j<len(zz)-1:
                zm=(z+zz[j+1])/2; b=(.10+.05*random.random())*((j+k)%2); q=Vector(((rho+b)*math.cos(a+.04),(rho+b)*math.sin(a+.04),zm)); pts.append((q,q+Vector((0,0,.3)),q-Vector((0,0,.3))))
        curve('coax',pts,.026,m_)
        for j,z in enumerate(zz[1:]):
            if (k+j)%2==0: cyl('att',(rho*math.cos(a),rho*math.sin(a),z+.26),.055,.3,gold if j%2 else sil,v=12,bev=.006)
            cyl('sma',(rho*math.cos(a),rho*math.sin(a),z-.12),.045,.1,gold,v=6,bev=.004)
    # the middle: still, heat exchanger, mixing chamber, sample mount
    cyl('pulse',(0,0,10.1),.38,1.6,sil,v=64,bev=.02); cyl('pulse2',(0,0,8.3),.3,1.6,sil,v=64,bev=.02)
    cyl('still',(0,0,6.75),.62,1.0,cop,v=96,bev=.03); cyl('stillc',(0,0,6.2),.7,.08,gold,v=96,bev=.01)
    hp=[]; n=9*16
    for k in range(n+1):
        a=k*math.tau/16; z=5.72-1.1*k/n; p=Vector((.48*math.cos(a),.48*math.sin(a),z)); t_=Vector((-math.sin(a),math.cos(a),-.02))*.12; hp.append((p,p-t_,p+t_))
    curve('helix',hp,.034,cop,res=6)
    cyl('mix',(0,0,3.95),.6,.62,gold,v=96,bev=.03); cyl('mixc',(0,0,3.6),.68,.06,gold,v=96,bev=.01)
    cyl('finger',(0,0,3.1),.09,1.0,gold,v=24,bev=.004)
    box('mount',(0,0,2.55),(.9,.9,.42),gold,.03); box('chip',(0,-.452,2.55),(.42,.02,.24),M['anod'],.004); box('chipg',(0,-.46,2.55),(.2,.01,.1),sil,.002)
    cyl('mountb',(0,0,2.3),.5,.08,gold,v=96,bev=.01)
    for k in range(8):
        a=k*math.tau/8+.2; cyl('sm',(.56*math.cos(a),.56*math.sin(a),2.62),.04,.22,sil,(0,math.pi/2,a),v=8,bev=.004)
    for k in range(10):
        a=k*math.tau/10+.1; rr=1.45
        o=box('iso',(rr*math.cos(a),rr*math.sin(a),4.0),(.3,.42,.55),sil if k%2 else M['anod'],.02); o.rotation_euler=(0,0,a)
        p0=Vector((rr*math.cos(a),rr*math.sin(a),3.72)); p1=Vector((.5*math.cos(a),.5*math.sin(a),2.75))
        curve('lead',[(p0,p0+Vector((0,0,.3)),p0-Vector((0,0,.45))),(p1,p1+(p0-p1).normalized()*.5,p1)],.018,gold if k%2 else cop)
    for k in range(6):
        a=k*math.tau/6+.5; o=box('amp',(1.9*math.cos(a),1.9*math.sin(a),5.45),(.36,.5,.5),gold,.02); o.rotation_euler=(0,0,a)
    if shot=='frm':   # the true camera move of shot 3: frames 172 to 254 of the film, rising along the tower
        add('key',(-11,-12,9),(0,0,7.5),(4,13),2600,(1,.97,.93)); add('rim',(10,8,10),(0,0,7.5),(3,13),3000,(1,.72,.42))
        add('fill',(6,-14,3),(0,0,6),(3,8),500,(1,.9,.8)); add('under',(0,-7,-1),(0,0,4),(8,3),400,(1,.85,.65)); add('topl',(0,-4,18),(0,0,11),(8,3),450,(1,.95,.9))
        BASE={n_:o.data.energy for n_,o in L.items()}
        r.resolution_x,r.resolution_y=3840,2160; c.sensor_fit='VERTICAL'; c.sensor_height=36; LN=36*27/11.8
        e=lambda x:(lambda x:x*x*x*(x*(6*x-15)+10))(max(0,min(1,x))); sm_=lambda a_,b_,x:(lambda v:v*v*(3-2*v))(max(0,min(1,(x-a_)/(b_-a_))))
        def at(f):
            u=e((f-172)/58); dr=(f-172)/82
            d=27/(1.0+1.15*(1-u)+.025*(1-dr)); h=4.1+(7.5-4.1)*u; a=math.radians(-32*(1-u)-3*(1-dr))
            look((d*math.sin(a),-d*math.cos(a),h+.6*(1-u)),(0,0,h),LN)
            for n_,o in L.items(): o.data.energy=BASE[n_]*((.5+.5*sm_(172,215,f)) if n_ in('key','fill','topl') else sm_(176,226,f))
        a_,b_=map(int,opt.get('fr','172-254').split('-'))
        for f in range(a_,b_+1,int(opt.get('st',1))): at(f); render(f'{f:04d}')
        sys.exit(0)
    if shot=='frs':
        add('key',(-11,-12,9),(0,0,7.5),(4,13),2600,(1,.97,.93)); add('rim',(10,8,10),(0,0,7.5),(3,13),3000,(1,.72,.42))
        add('fill',(6,-14,3),(0,0,6),(3,8),500,(1,.9,.8)); add('under',(0,-7,-1),(0,0,4),(8,3),400,(1,.85,.65))
        add('topl',(0,-4,18),(0,0,11),(8,3),450,(1,.95,.9))
        r.resolution_x,r.resolution_y=2640,4320; c.sensor_fit='VERTICAL'; c.sensor_height=36
        look((0,-27,7.5),(0,0,7.5),36*27/11.8)
        bpy.context.view_layer.update(); json.dump({'z0':scr((0,0,2.1)),'z1':scr((0,0,12.6)),'mix':scr((0,-.6,3.95)),'p1':scr((3.0,0,11.0))},open(f'{OUT}/geo.json','w'))
        for n_ in('key','rim'):
            for k_,o in L.items(): o.hide_render=not((n_=='key' and k_ in('key','fill','topl')) or (n_=='rim' and k_ in('rim','under')))
            render(n_)
    else:
        add('b1',(-7,-7,-7),(0,0,5),(6,6),1300,(1,.96,.9)); add('b2',(8,5,-5),(0,0,6),(3,9),1300,(1,.72,.42)); add('b3',(0,9,-2),(0,0,7),(10,2),800,(1,.9,.8))
        r.resolution_x,r.resolution_y=3840,2160
        look((0,0,-11.5),(0,0,5),50); cam.rotation_euler=(math.pi,0,math.pi)
        bpy.context.view_layer.update(); json.dump({'c':scr((0,0,4.4)),'r':scr((3.0,0,11.0)),'r5':scr((2.0,0,4.4))},open(f'{OUT}/geo.json','w'))
        render('key')

if shot=='ab':
    def srv(tag,x):
        Mx=dict(M); Mx['silver']=mat('silver'+tag,(.62,.61,.59),1,.27,aniso=.5,noise=.09); Mx['fin']=Mx['silver']
        Mx['led']=mat('led'+tag,(1,.8,.5),0,.4,GOLD,7); Mx['lamp']=mat('lamp'+tag,(1,.9,.7),0,.4,(1,.78,.45),6)
        EM['led'+tag]=(Mx['led'],7); EM['lamp'+tag]=(Mx['lamp'],6)
        R,lid,cores=server(Mx); R.location=(x,0,0)
        for m_ in cores: bsdf(m_).inputs['Emission Strength'].default_value=0
        return Mx
    XA=3.1; MA=srv('A',-XA); MB=srv('B',XA)
    plane('floor',[(-60,-40,-.06),(60,-40,-.06),(60,60,-.06),(-60,60,-.06)],M['floor'])
    add('top',(0,1.5,6.5),(0,1.5,0),(13,1.6),16,(1,.96,.9)); add('front',(0,-10,4.2),(0,0,.4),(15,1.2),520,(1,.96,.9))
    add('back',(0,10,2.8),(0,2,.5),(16,.5),240,(1,.82,.58)); add('l',(-11,-3,2.4),(-3,.6,.4),(.8,5),230,(1,.92,.82)); add('rr',(11,-3,2.4),(3,.6,.4),(.8,5),230,(1,.92,.82))
    rc=bpy.data.collections.new('lit')
    for o in bpy.data.objects:
        if o.type in('MESH','CURVE') and o.name!='floor': rc.objects.link(o)
    for o in L.values(): o.light_linking.receiver_collection=rc
    r.resolution_x,r.resolution_y=4224,2376
    look((0,-18,2.25),(0,0,1.8),50)
    bpy.context.view_layer.update()
    json.dump({'A':scr((-XA,0,Z)),'B':scr((XA,0,Z)),'A0':scr((-XA-W/2-.2,0,0)),'A1':scr((-XA+W/2+.2,0,0)),'B0':scr((XA-W/2-.2,0,0)),'B1':scr((XA+W/2+.2,0,0)),
               'Ab':scr((-XA,-.2,0)),'Bb':scr((XA,-.2,0)),'At':scr((-XA,D/2,Z)),'Bt':scr((XA,D/2,Z)),'mid':scr((0,0,Z/2)),'Ar':scr((-XA+W/2+.2,0,Z/2)),'Bl':scr((XA-W/2-.2,0,Z/2))},open(f'{OUT}/geo.json','w'))
    lights(True); emit(); render('plat')
    b=bsdf(MA['silver']); b.inputs['Base Color'].default_value=(.88,.62,.22,1); render('gold')
    lights(False); emit(ledA=1,lampA=1); render('ledA'); emit(ledB=1,lampB=1); render('ledB')
