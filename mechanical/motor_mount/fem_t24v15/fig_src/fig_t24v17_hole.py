"""t24v16 と t24v17 の、モーターの前の壁(y -22.1〜-21.3)の軸の穴を比べる図(2026-12-29)。リポジトリの一番上で走らせる"""
import numpy as np, cadquery as cq, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
plt.rcParams['font.family'] = 'IPAPGothic'
MX, MZ = -12.013, 8.2
fig, axs = plt.subplots(1, 2, figsize=(12, 6.2))
for ax, ver, label in ((axs[0], 't24v16', 't24v16(穴 φ3.2)'), (axs[1], 't24v17', 't24v17(穴 φ5.0)')):
    sol = cq.importers.importStep(f'mechanical/motor_mount/motor_mount_R_{ver}.step').val()
    y = -21.7      # 前の壁の厚さの真ん中
    inter = sol.intersect(cq.Solid.makeBox(100, 0.02, 100, pnt=cq.Vector(-50, y - 0.01, -50)))
    for fc in inter.Faces():
        if abs(fc.normalAt().y) < 0.99 or fc.Center().y > y:
            continue
        vv, ff = fc.tessellate(0.01)
        vv = np.array([[p.x, p.y, p.z] for p in vv])
        for t in ff:
            ax.fill(vv[list(t), 0], vv[list(t), 2], color=(1.0, 0.6, 0.25), lw=0)
    th = np.linspace(0, 2 * np.pi, 200)
    ax.plot(MX + 2.25 * np.cos(th), MZ + 2.25 * np.sin(th), 'b--', lw=1.5, label='ピニオン 13T(φ4.5)')
    ax.plot(MX + 4.3 * np.cos(th), MZ + 4.3 * np.sin(th), 'k:', lw=1.0, label='モーター(φ8.6)')
    ax.set_xlim(MX - 7, MX + 7); ax.set_ylim(MZ - 6, MZ + 6); ax.set_aspect('equal'); ax.grid(alpha=0.3)
    ax.set_title(label + '  車輪の側から、前の壁の断面', fontsize=12); ax.set_xlabel('x [mm]'); ax.set_ylabel('z [mm]')
    ax.legend(loc='lower right', fontsize=9)
fig.suptitle('モーターの前の面を受ける壁の、軸の穴。φ5.0 にしてピニオンを付けたまま通す', fontsize=14)
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig('mechanical/motor_mount/fem_t24v15/fig_t24v17_hole.png', dpi=100)
