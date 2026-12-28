import numpy as np, cadquery as cq, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
plt.rcParams['font.family']='IPAPGothic'
D='/home/user/KOGUMA-Mk4/mechanical/motor_mount/fem_t24v15/'
cases=[('t24v15','壁 1.0mm(今)',1.22),('wall15','壁 1.5mm',1.25),('wall20','壁 2.0mm',1.28),('wall25','壁 2.5mm',1.31)]
def tri(name):
    s=cq.importers.importStep(D+f'mount_R_{name}_nofillet.step').val()
    v,f=s.tessellate(0.02,0.2)
    v=np.array([[p.x,p.y,p.z] for p in v]); f=np.array(f)
    return v,f
light=np.array([0.4,-0.8,0.6]); light/=np.linalg.norm(light)
def draw(ax,v,f,elev,azim,col=(0.75,0.8,0.9)):
    P=v[f]; n=np.cross(P[:,1]-P[:,0],P[:,2]-P[:,0]); n/=np.linalg.norm(n,axis=1)[:,None]+1e-12
    sh=0.35+0.65*np.abs(n@light)
    c=np.array(col)[None,:]*sh[:,None]
    pc=Poly3DCollection(P,facecolors=np.clip(c,0,1),edgecolors='none'); ax.add_collection3d(pc)
    ax.set_xlim(-9,9); ax.set_ylim(-24,-14); ax.set_zlim(2.5,18)
    ax.set_box_aspect((18,10,15.5)); ax.view_init(elev,azim); ax.set_axis_off()
fig=plt.figure(figsize=(16,14),dpi=110)
for k,(name,label,g) in enumerate(cases):
    v,f=tri(name)
    sel=np.all(np.abs(v[f][:,:,0])<9.5,axis=1)
    ax=fig.add_subplot(3,4,k+1,projection='3d'); draw(ax,v,f[sel],22,-62)
    ax.dist=6.5
    ax.set_title(f'{label}  {g}g',fontsize=14)
    # 車輪の側から(車軸の向きに)見た図:x-z 平面
    ax2=fig.add_subplot(3,4,k+5)
    P=v[f]; n=np.cross(P[:,1]-P[:,0],P[:,2]-P[:,0]); nn=np.linalg.norm(n,axis=1)+1e-12
    keep=n[:,1]/nn< -0.5   # 外(-y)を向く面
    for tr in P[keep]:
        ax2.fill(tr[:,0],tr[:,2],color=(0.55,0.65,0.85),lw=0)
    th=np.linspace(0,2*np.pi,100)
    ax2.plot(3.0*np.cos(th),12+3.0*np.sin(th),'k-',lw=0.8)
    ax2.plot(3.6*np.cos(th),12+3.6*np.sin(th),'k--',lw=0.6)
    ax2.set_xlim(-8,8); ax2.set_ylim(2.5,18); ax2.set_aspect('equal'); ax2.grid(alpha=0.3)
    ax2.set_title('車輪の側から見た軸受の輪',fontsize=11); ax2.set_xlabel('x [mm]'); ax2.set_ylabel('z [mm]')
    ax2.axhline(12+3+[1.0,1.5,2.0,2.5][k],color='r',lw=0.6,ls=':')
    ax2.text(-7.5,12+3+[1.0,1.5,2.0,2.5][k]+0.3,f'輪の上 z {15+[1.0,1.5,2.0,2.5][k]:.1f}',color='r',fontsize=9)
    # 断面 x=0(車軸を通る縦の断面)
    ax3=fig.add_subplot(3,4,k+9)
    sol=cq.importers.importStep(D+f'mount_R_{name}_nofillet.step').val()
    inter=sol.intersect(cq.Solid.makeBox(0.02,100,100,pnt=cq.Vector(-0.01,-50,-50)))
    for fc in inter.Faces():
        if abs(fc.normalAt().x)<0.99 or fc.Center().x<0: continue
        vv,ff=fc.tessellate(0.02); vv=np.array([[p.x,p.y,p.z] for p in vv])
        for t in ff: ax3.fill(vv[list(t),1],vv[list(t),2],color=(0.55,0.65,0.85),lw=0)
    ax3.set_xlim(-24,-14); ax3.set_ylim(2.5,18); ax3.set_aspect('equal'); ax3.grid(alpha=0.3)
    ax3.set_title('車軸を通る縦の断面(x=0)',fontsize=11); ax3.set_xlabel('y [mm](左が車輪の側)'); ax3.set_ylabel('z [mm]')
    if k==0:
        ax2.plot([-3.8,3.8],[13.5,13.5],'o',mfc='none',mec='r',ms=14,mew=2)
        ax2.text(0,9.2,'○ 今の弱い所\n(弧の根元)',color='r',ha='center',fontsize=9)
fig.suptitle('モーターマウント(右)の軸受の輪の壁の厚さ。厚くするのは輪の上の弧だけで、ほかの形は同じ',fontsize=15)
fig.tight_layout(rect=(0,0,1,0.96))
fig.savefig('/home/user/KOGUMA-Mk4/mechanical/motor_mount/fem_t24v15/fig_wall_shapes.png')
print('done')
