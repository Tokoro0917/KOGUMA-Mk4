"""FEM の結果(--save の npz)から、マウントの表面を最大主応力で色分けした図を描く(吸引 600g の値)"""
import sys, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from skfem import MeshTet
plt.rcParams['font.family']='IPAPGothic'
S='/tmp/claude-0/s/583728827157/scratchpad/npz/'
cases=[a.split(':') for a in sys.argv[2:]]   # name:label
out=sys.argv[1]
VMAX=41.0
cmap=plt.get_cmap('turbo')
views=[('車輪の側から(斜め上)',22,-62,(-9,9)),('内(機体の真ん中)の側から',22,118,(-9,9)),('全体(車輪の側から)',25,-60,(-23.5,17))]
fig=plt.figure(figsize=(5.2*len(cases),13.5))
for k,(name,label) in enumerate(cases):
    d=np.load(S+name+'.npz'); p=d['p']; t=d['t']; s1=d['s1']*float(d['scale600'])
    m=MeshTet(p,t); bf=m.boundary_facets(); F=m.facets[:,bf]; el=m.f2t[0,bf]
    P=p[:,F].transpose(2,1,0)       # (nf,3,3)
    val=s1[el]
    for r,(vl,elev,azim,xl) in enumerate(views):
        ax=fig.add_subplot(3,len(cases),r*len(cases)+k+1,projection='3d')
        sel=np.all((P[:,:,0]>xl[0]-0.5)&(P[:,:,0]<xl[1]+0.5),axis=1)
        c=cmap(np.clip(val[sel]/VMAX,0,1))
        c[val[sel]>VMAX]=(0.85,0,0.85,1)       # 41MPa を越えた所は紫
        ax.add_collection3d(Poly3DCollection(P[sel],facecolors=c,edgecolors='none'))
        ax.set_xlim(*xl); ax.set_ylim(-24,-14); ax.set_zlim(2.5,18)
        ax.set_box_aspect((xl[1]-xl[0],10,15.5)); ax.view_init(elev,azim); ax.set_axis_off()
        p999=np.percentile(s1,99.9)
        if r==0:
            ax.set_title(f'{label}\n目安 {p999:.1f}MPa・最大 {s1.max():.0f}MPa',fontsize=13)
        ax.text2D(0.02,0.02,vl,transform=ax.transAxes,fontsize=10)
sm=plt.cm.ScalarMappable(cmap=cmap,norm=plt.Normalize(0,VMAX))
cax=fig.add_axes([0.25,0.035,0.5,0.012]); cb=fig.colorbar(sm,cax=cax,orientation='horizontal')
cb.set_label('最大主応力(引っぱり)[MPa]、吸引 600g のターン。紫は 41MPa(安全率を数えるときの強さ)を越えた所')
fig.suptitle('モーターマウント(右)の応力。角を丸めていない形で計算(とがった角は高く出る)',fontsize=15)
fig.subplots_adjust(left=0.01,right=0.99,top=0.92,bottom=0.07,wspace=0.02,hspace=0.05)
fig.savefig(out,dpi=90)
