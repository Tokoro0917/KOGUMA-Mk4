import cadquery as cq, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse
plt.rcParams['font.family']='IPAPGothic'
D='mechanical/motor_mount/fem_t24v15/'
names=[('t24v15','壁 1.0mm(今)'),('wall15','壁 1.5mm'),('wall20','壁 2.0mm'),('wall25','壁 2.5mm')]
zs=[(14.0,'z 14.0(基板の下の面 13.6 のすぐ上)'),(16.7,'z 16.7(輪のてっぺん近く)')]
fig,axs=plt.subplots(2,4,figsize=(16,8.5))
for k,(name,label) in enumerate(names):
    sol=cq.importers.importStep(D+f'mount_R_{name}_nofillet.step').val()
    for r,(z,zl) in enumerate(zs):
        ax=axs[r,k]
        inter=sol.intersect(cq.Solid.makeBox(100,100,0.02,pnt=cq.Vector(-50,-50,z-0.01)))
        for fc in inter.Faces():
            if abs(fc.normalAt().z)<0.99 or fc.Center().z<z: continue
            vv,ff=fc.tessellate(0.01); vv=np.array([[p.x,p.y,p.z] for p in vv])
            for t in ff: ax.fill(vv[list(t),0],vv[list(t),1],color=(0.55,0.65,0.85),lw=0)
        ax.axhline(-19.6,color='gray',lw=0.6,ls='--')
        ax.set_xlim(-6,6); ax.set_ylim(-23.5,-16.5); ax.set_aspect('equal'); ax.grid(alpha=0.3)
        ax.set_title(f'{label}  {zl}',fontsize=10)
        ax.set_xlabel('x [mm]'); ax.set_ylabel('y [mm](下が車輪の側)')
        if r==0 and k>=1:
            for sx in (-4.15,4.15):
                ax.add_patch(Ellipse((sx,-18.5),1.2,2.8,fill=False,ec='r',lw=1.8))
            ax.text(0,-17.2,'薄いひれ(厚さ 0.3mm 以下)',color='r',ha='center',fontsize=10)
        if r==1 and k>=2:
            ax.annotate('内のつばの面(y −19.6)より\n内へ張り出している',xy=(0,-19.1),xytext=(0,-17.3),color='r',ha='center',fontsize=9,arrowprops=dict(color='r',arrowstyle='->'))
fig.suptitle('上から見た輪の断面。輪をそのまま厚くすると、2 つの所に余計な形ができる(作るときは消す)',fontsize=13)
fig.tight_layout(rect=(0,0,1,0.95))
fig.savefig(D+'fig_wall_slices.png',dpi=100)
