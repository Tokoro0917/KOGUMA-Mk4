"""ホイールの外の輪の端(円板のない側)を硬くする案を作り、絵と FEM の結果を 1 枚にする(2026-12-04、ユーザー「ホイールは触るとたわむ」
「外の輪の端」「計算して車のホイールのようにする」)。
使い方(リポジトリの一番上で):
    python3 mechanical/wheel/wheel_variants_t24.py 形のフォルダ   → 形のフォルダに 名前.step を書く
    (gmsh のある Python で)python docs/calc/t24_wheel_compare.py 形のフォルダ  → 数字(下の RESULTS に書き写す)
    python3 mechanical/wheel/wheel_variants_t24.py --fig        → docs/img/tire24/wheel_compare.png"""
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
sys.path.insert(0, os.path.join(HERE, '..'))
import wheel_t24 as wt

# 名前 → (説明, wheel_t24.W_T24V9 に足す値)
VARIANTS = [
    ('A_t24v8', '今の t24v8', {}),
    ('B_rim1.0', '外の輪を 1.0mm に厚く', dict(rim=1.0)),
    ('C_lip_in', '外の端の内側に輪(0.8 × 0.8mm)', dict(lip_in=(0.8, 0.8))),
    ('D_flange', '外の端に車のリムのような縁\n(高さ 0.5・幅 0.6mm、外へ 0.6mm 広がる)', dict(flange=(0.5, 0.6))),
    ('E_face5', '外の面に 5 本スポークの円板(0.8mm)', dict(face=(0.8, 5, 1.6, 3.4))),
    ('F_car', '縁 + 5 本スポーク(車のホイール)', dict(flange=(0.5, 0.6), face=(0.8, 5, 1.6, 3.4))),
]
# docs/calc/t24_wheel_compare.py の結果(2026-12-04): 名前 → (つまむと直径が縮む [μm/N], 吸引 1,000g のターンの安全率, そのとき外の端が横へ [μm])
RESULTS = {
    'A_t24v8': (100, 2.8, 108),
    'B_rim1.0': (62, 2.6, 98),
    'C_lip_in': (59, 2.8, 107),
    'D_flange': (68, 2.5, 108),
    'E_face5': (6, 3.6, 59),
    'F_car': (5, 4.0, 58),
}


def build(extra):
    W = dict(wt.W_T24V9)      # 2026-12-05: wt.W は t24v10(作り方が違う)になったので、t24v9 までの寸法から始める
    W['face'] = None          # t24v9 から face が入ったので、比べは face なしから始める
    W.update(extra)
    return wt.build(W)


def triangles(shape):
    """形を三角形の配列 (n, 3, 3) にする"""
    verts, tris = shape.val().tessellate(0.02, 0.2)
    v = np.array([[p.x, p.y, p.z] for p in verts])
    return v[np.array(tris)]


def draw(ax, tri, title):
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal = normal / (np.linalg.norm(normal, axis=1, keepdims=True) + 1e-12)
    light = np.array([0.4, -1.0, 0.6])
    light = light / np.linalg.norm(light)
    shade = np.clip(np.abs(normal @ light), 0.2, 1.0)
    colors = np.zeros((len(tri), 4))
    colors[:, 0] = 0.15 + 0.55 * shade        # Black Resin を少し明るい灰色で
    colors[:, 1] = 0.15 + 0.55 * shade
    colors[:, 2] = 0.17 + 0.58 * shade
    colors[:, 3] = 1.0
    ax.add_collection3d(Poly3DCollection(tri, facecolors=colors, edgecolors='none'))
    ax.set_xlim(-11, 11)
    ax.set_ylim(-39.5, -17.5)
    ax.set_zlim(1, 23)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=18, azim=-60)            # 外(-y)の斜め前から
    ax.set_axis_off()
    ax.set_title(title, fontsize=10.5)


def figure():
    plt.rcParams['font.family'] = 'IPAPGothic'
    fig = plt.figure(figsize=(15, 9.5))
    for i, (name, label, extra) in enumerate(VARIANTS):
        shape = build(extra)
        grams = shape.val().Volume() * 1.2e-3
        ax = fig.add_subplot(2, 3, i + 1, projection='3d')
        text = f'{label}\n{grams:.2f} g(片側)'
        if name in RESULTS:
            pinch, sf, side = RESULTS[name]
            text += f'\nつまむと {pinch} μm/N・ターンの安全率 {sf}・横へ {side} μm'
        draw(ax, triangles(shape), text)
    fig.suptitle('ホイールの外の輪の端を硬くする案(右の車輪を外の斜め前から。JLC Black Resin、FEM: docs/calc/t24_wheel_compare.py)', fontsize=13, y=0.985)
    fig.text(0.02, 0.015, 'つまむ: 外の輪の端(円板のない側、外の面から 1mm)の上と下を 1N ずつ内へ押したときに直径が縮む量(指でつまむと 10N ほど)。\n'
             'ターン: 吸引 1,000g でターンの外の車輪が滑る限界(縦 9.0N・横 13.6N)。安全率は引っ張り強さ 41MPa に対して。横へ: そのとき外の輪の端が横へ動く量',
             fontsize=9.5, color='#444444')
    fig.subplots_adjust(left=0.0, right=1.0, top=0.88, bottom=0.07, wspace=0.0, hspace=0.18)
    out = os.path.join(HERE, '..', '..', 'docs', 'img', 'tire24', 'wheel_compare.png')
    fig.savefig(out, dpi=110)
    print(out)


if __name__ == '__main__':
    if sys.argv[1] == '--fig':
        figure()
    else:
        for name, label, extra in VARIANTS:
            shape = build(extra)
            cq.exporters.export(shape, os.path.join(sys.argv[1], f'{name}.step'))
            print(name, f'{shape.val().Volume() * 1.2e-3:.2f} g')
