"""t24v15 と t24v16(軸受の輪の壁 1.0 → 2.5mm)の形を並べた図(2026-12-28)。リポジトリの一番上で走らせる"""
import numpy as np, cadquery as cq, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
plt.rcParams['font.family'] = 'IPAPGothic'
D = 'mechanical/motor_mount/'
cases = [('t24v15', 't24v15(今、壁 1.0mm)1.22g'), ('t24v16', 't24v16(壁 2.5mm)1.32g')]
light = np.array([0.4, -0.8, 0.6]); light = light / np.linalg.norm(light)
views = [(22, -62, (-9, 9)), (22, 118, (-9, 9)), (25, -60, (-23.5, 17))]
fig = plt.figure(figsize=(12, 15))
for k, (ver, label) in enumerate(cases):
    s = cq.importers.importStep(D + f'motor_mount_R_{ver}.step').val()
    v, f = s.tessellate(0.02, 0.2)
    v = np.array([[p.x, p.y, p.z] for p in v]); P = v[np.array(f)]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); n = n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)
    shade = 0.35 + 0.65 * np.abs(n @ light)
    for r, (elev, azim, xl) in enumerate(views):
        ax = fig.add_subplot(3, 2, r * 2 + k + 1, projection='3d')
        sel = np.all((P[:, :, 0] > xl[0] - 0.5) & (P[:, :, 0] < xl[1] + 0.5), axis=1)
        c = np.array([0.75, 0.8, 0.9])[None, :] * shade[sel][:, None]
        ax.add_collection3d(Poly3DCollection(P[sel], facecolors=np.clip(c, 0, 1), edgecolors='none'))
        ax.set_xlim(*xl); ax.set_ylim(-24, -14); ax.set_zlim(2.5, 18)
        ax.set_box_aspect((xl[1] - xl[0], 10, 15.5)); ax.view_init(elev, azim); ax.set_axis_off()
        if r == 0:
            ax.set_title(label, fontsize=14)
        ax.text2D(0.02, 0.02, ['車輪の側から', '内(機体の真ん中)の側から', '全体'][r], transform=ax.transAxes, fontsize=11)
fig.suptitle('モーターマウント(右)t24v15 → t24v16。軸受の輪の上の弧を太くした(基板の切り欠きの中だけ)', fontsize=14)
fig.subplots_adjust(left=0.01, right=0.99, top=0.94, bottom=0.01, wspace=0.02, hspace=0.04)
fig.savefig('mechanical/motor_mount/fem_t24v15/fig_t24v16.png', dpi=90)
