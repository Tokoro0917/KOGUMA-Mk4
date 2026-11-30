"""基板の上に置いてある部品と、基板の外に並べた部品(IC ごとのグループ)の絵を描く(2026-11-30)
位置が決まっている部品だけを置いた基板(make_main.py → place_caps.py のあと)を見るため。
使い方(リポジトリの一番上で): python3 hardware/kicad/draw_fixed.py → hardware/kicad/KOGUMA-Mk4/fixed_parts.png"""
import os
import pcbnew
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, 'KOGUMA-Mk4', 'KOGUMA-Mk4.kicad_pcb')
OUT = os.path.join(HERE, 'KOGUMA-Mk4', 'fixed_parts.png')
OX, OY = 150.0, 100.0          # 機体の (x, y) → KiCad の (OX + x, OY − y)

import logging
logging.getLogger('matplotlib.font_manager').setLevel(logging.ERROR)   # 見つからないフォントの知らせを出さない
plt.rcParams['font.family'] = ['WenQuanYi Zen Hei', 'Meiryo']   # Ubuntu のフォント、なければ Windows の Meiryo
board = pcbnew.LoadBoard(PCB)
fig, ax = plt.subplots(figsize=(16, 9))

# 外形(Edge.Cuts)。KiCad の座標のまま描き、y は下向きなので軸を逆にする
xs = []
for d in board.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_SEGMENT:
        a, b = d.GetStart(), d.GetEnd()
        ax.plot([a.x / 1e6, b.x / 1e6], [a.y / 1e6, b.y / 1e6], color='black', lw=0.8)
        xs.append(a.x / 1e6)
edge_right = max(xs)

# 部品: 基板の上(外形の右の端より左)は面ごとの色、基板の外は灰色
on_board = []
for f in board.GetFootprints():
    bb = f.GetCourtyard(f.GetLayer()).BBox() if f.GetCourtyard(f.GetLayer()).OutlineCount() else f.GetBoundingBox(False)
    x0, y0, w, h = bb.GetX() / 1e6, bb.GetY() / 1e6, bb.GetWidth() / 1e6, bb.GetHeight() / 1e6
    ref = f.GetReference()
    if f.GetPosition().x / 1e6 < edge_right:
        on_board.append(ref)
        color = '#d9822b' if f.GetLayer() == pcbnew.F_Cu else '#3b7dd8'
        ax.add_patch(Rectangle((x0, y0), w, h, fc=color, ec='black', lw=0.3, alpha=0.6))
        ax.text(x0 + w / 2, y0 + h / 2, ref, fontsize=4.5, ha='center', va='center')
    else:
        ax.add_patch(Rectangle((x0, y0), w, h, fc='#bbbbbb', ec='#777777', lw=0.2, alpha=0.6))
        if w * h > 6:
            ax.text(x0 + w / 2, y0 + h / 2, ref, fontsize=4, ha='center', va='center', color='#333333')

ax.set_aspect('equal'); ax.invert_yaxis(); ax.autoscale()
ax.set_title(f'位置が決まっている部品だけを置いた基板(上の面 = 橙、裏の面 = 青、基板の外のグループ = 灰)。基板の上 {len(on_board)} 個', fontsize=11)
fig.savefig(OUT, dpi=130, bbox_inches='tight')
print(OUT); print('基板の上:', ' '.join(sorted(on_board)))
