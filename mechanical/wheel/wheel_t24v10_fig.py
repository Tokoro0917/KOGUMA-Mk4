"""ホイール t24v9 と t24v10 を並べた絵を作る(2026-12-05)。外から・内から・断面(車軸を通る縦の面)と、FEM の数字。
使い方(リポジトリの一番上で): python3 mechanical/wheel/wheel_t24v10_fig.py  → docs/img/tire24/wheel_t24v10.png
FEM の数字は docs/calc/t24_wheel_detail.py の結果(ログは fem_t24v10/)を下の NUMBERS に書き写したもの(t24v10 はスポークの向きを 3 つ変えた悪い方)"""
import os
import sys
import numpy as np
import cadquery as cq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wheel_t24 as wt

OUT = os.path.join(HERE, '../../docs/img/tire24/wheel_t24v10.png')
# 名前 → (重さ g, つまむ µm/N, ターンの安全率, ピンの穴の底の角を除いた安全率, ターンで外の端が横へ µm)
NUMBERS = {
    't24v9': (1.21, 5.8, 3.6, None, 59),        # 3.6 は外の面の窓の内の端の尖った角の値(ピンの穴の底の角ではない)
    't24v10': (1.12, 8.1, 3.5, 4.5, 71),
}
BLACK = (0.62, 0.62, 0.68)      # Black Resin(見やすいように明るめ)


def triangles(shape):
    """形を三角形の配列 (n, 3, 3) にする"""
    verts, tris = shape.val().tessellate(0.01, 0.1)
    v = np.array([[p.x, p.y, p.z] for p in verts])
    return v[np.array(tris)]


def draw3d(ax, tri, title, elev, azim):
    """三角形を光の向きで濃淡を付けて描く"""
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal = normal / (np.linalg.norm(normal, axis=1, keepdims=True) + 1e-12)
    light = np.array([0.5, -0.6, 0.8])
    light = light / np.linalg.norm(light)
    shade = np.clip(np.abs(normal @ light), 0.25, 1.0)
    colors = np.zeros((len(tri), 4))
    for c in range(3):
        colors[:, c] = BLACK[c] * (0.35 + 0.65 * shade)
    colors[:, 3] = 1.0
    ax.add_collection3d(Poly3DCollection(tri, facecolors=colors, edgecolors='none'))
    ax.set_xlim(-10.5, 10.5)
    ax.set_ylim(-38.8, -17.8)
    ax.set_zlim(1.5, 22.5)
    ax.set_box_aspect((1, 1, 1), zoom=1.6)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_title(title, fontsize=10.5)


def draw_section(ax, shape, title):
    """車軸を通る縦の面(x = 0)の断面を、0.06mm の点の格子で塗る(点が形の中なら黒)"""
    solid = shape.val()
    ys = np.arange(-33.6, -22.9, 0.06)
    zs = np.arange(1.7, 22.3, 0.06)
    img = np.zeros((len(zs), len(ys)))
    for i in range(len(zs)):
        for j in range(len(ys)):
            if solid.isInside(cq.Vector(0.0, ys[j], zs[i]), 1e-4):
                img[i, j] = 1
    ax.imshow(img, origin='lower', extent=(ys[0], ys[-1], zs[0], zs[-1]), cmap='Greys', vmin=0, vmax=1.25)
    ax.set_xlabel('y [mm](左が外の面、右が 71T を貼る側)', fontsize=9)
    ax.set_ylabel('z [mm](車軸 12.0)', fontsize=9)
    ax.tick_params(labelsize=8)
    ax.set_title(title, fontsize=10.5)


def numbers_text(name):
    mass_g, pinch, sf, sf_excl, side = NUMBERS[name]
    text = f'{mass_g:.2f}g、つまむ {pinch} μm/N、ターンの安全率 {sf}'
    if sf_excl is not None:
        text = text + f'(ピンの穴の底の角を除くと {sf_excl})'
    text = text + f'、横へ {side} μm'
    return text


def main():
    plt.rcParams['font.family'] = 'IPAPGothic'
    fig = plt.figure(figsize=(15, 11))
    grid = fig.add_gridspec(2, 3, width_ratios=[1.25, 1.25, 0.75])
    rows = [('t24v9', wt.build(wt.W_T24V9), '外の面に 5 本スポークの円板 0.8mm(1 枚の板、角は尖ったまま)'),
            ('t24v10', wt.build(wt.W), '断面を回して内の角を丸め、内の円板 0.9(ハブで 1.2)、外の面 1.1/0.9、テーパーのスポーク')]
    for i, (name, shape, label) in enumerate(rows):
        tri = triangles(shape)
        draw3d(fig.add_subplot(grid[i, 0], projection='3d'), tri, '外(タイヤをはめる側)から', 15, -70)
        draw3d(fig.add_subplot(grid[i, 1], projection='3d'), tri, '内(71T を貼る側)から', 15, 110)
        draw_section(fig.add_subplot(grid[i, 2]), shape, '断面(x = 0、車軸を通る縦の面)')
        # 行の上に、名前・何を変えたか・FEM の数字を書く
        fig.text(0.5, 0.925 - 0.47 * i, f'{name}: {label}\n{numbers_text(name)}', ha='center', va='top', fontsize=12)
    fig.suptitle('ホイール t24v9 → t24v10(2026-12-05)\nFEM: つまむ = 外の端の上下を 1N ずつ内へ押して直径が縮む量。'
                 '安全率・横へ = 吸引 1,000g のターンの外の車輪(t24v10 はスポークの向き 3 つの悪い方)', fontsize=12)
    fig.subplots_adjust(left=0.01, right=0.98, top=0.855, bottom=0.04, wspace=0.05, hspace=0.3)
    fig.savefig(OUT, dpi=90)
    print(OUT)


if __name__ == '__main__':
    main()
