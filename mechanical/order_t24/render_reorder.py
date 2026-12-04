"""頼み直す部品(2026-12-04: モーターマウント t24v13・ホイール t24v9。2026-12-05: ホイールを t24v10 に)の絵を作る。
使い方(リポジトリの一番上で): python3 mechanical/order_t24/render_reorder.py  → mechanical/order_t24/reorder_20261204.png"""
import os
import struct
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HERE = os.path.dirname(os.path.abspath(__file__))


def load_stl(path):
    """STL(バイナリ)の三角形を (n, 3, 3) の配列で読む"""
    data = open(path, 'rb').read()
    n = struct.unpack('<I', data[80:84])[0]
    rows = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([('n', '<3f4'), ('v', '<9f4'), ('a', '<u2')]))
    return rows['v'].reshape(-1, 3, 3).astype(float)


def draw(ax, tri, title, elev, azim, base_rgb):
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal = normal / (np.linalg.norm(normal, axis=1, keepdims=True) + 1e-12)
    light = np.array([0.5, -0.6, 0.8])
    light = light / np.linalg.norm(light)
    shade = np.clip(np.abs(normal @ light), 0.25, 1.0)
    colors = np.zeros((len(tri), 4))
    for c in range(3):
        colors[:, c] = base_rgb[c] * (0.35 + 0.65 * shade)
    colors[:, 3] = 1.0
    ax.add_collection3d(Poly3DCollection(tri, facecolors=colors, edgecolors='none'))
    lo = tri.reshape(-1, 3).min(axis=0)
    hi = tri.reshape(-1, 3).max(axis=0)
    mid = (lo + hi) / 2
    half = (hi - lo).max() / 2
    ax.set_xlim(mid[0] - half, mid[0] + half)
    ax.set_ylim(mid[1] - half, mid[1] + half)
    ax.set_zlim(mid[2] - half, mid[2] + half)
    ax.set_box_aspect((1, 1, 1), zoom=1.45)
    ax.set_facecolor('#dfe5ea')
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_title(title, fontsize=11)


plt.rcParams['font.family'] = 'IPAPGothic'
fig = plt.figure(figsize=(14, 7.5))
mount = load_stl(os.path.join(HERE, '02_motor_mount_R_t24v13.stl'))
wheel = load_stl(os.path.join(HERE, '05_wheel_t24v10.stl'))
WHITE = (0.93, 0.93, 0.95)      # Temp Resin(真っ白)
BLACK = (0.62, 0.62, 0.68)      # Black Resin(見やすいように明るめ)
draw(fig.add_subplot(2, 2, 1, projection='3d'), mount, 'モーターマウント 右 t24v13(外から)\nモーター φ8.6・軸受 φ6.0 の当たり面を寸法どおりに', 20, -70, WHITE)
draw(fig.add_subplot(2, 2, 2, projection='3d'), mount, 'モーターマウント 右 t24v13(内から)\n左は鏡に映した形(03_motor_mount_L_t24v13)', 20, 110, WHITE)
draw(fig.add_subplot(2, 2, 3, projection='3d'), wheel, 'ホイール t24v10(外の面、5 本スポーク、くぼみと逃げ穴 φ1.0)', 15, -75, BLACK)
draw(fig.add_subplot(2, 2, 4, projection='3d'), wheel, 'ホイール t24v10(内の面: 71T を貼る円板とピンの穴 φ2.99)', 15, 105, BLACK)
fig.suptitle('JLC3DP に頼み直す部品(2026-12-04、ホイールは 2026-12-05 に t24v10)', fontsize=14)
fig.subplots_adjust(left=0, right=1, top=0.9, bottom=0.01, wspace=0, hspace=0.12)
out = os.path.join(HERE, 'reorder_20261204.png')
fig.savefig(out, dpi=110, facecolor='#dfe5ea')
print(out)
