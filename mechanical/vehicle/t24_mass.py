"""タイヤ24mm の機体(t24、2026-11-21、ブランチ claude/trusting-dirac-1tdt54)の質量・重心・慣性モーメント。
先に docs/calc/frame/t24.py(フレーム・ねじ・ファンの台の継ぎ目)と pcb_t24.py(基板の外形)を読み込んでから、
main の機体(vehicle.py v4、56.06g)の作り方で機体を作り(FAST=1)、足回り・モーターマウント・電池のホルダをタイヤ24mm のものに入れ替えて計算する。
入れ替えた部品とほかのすべての部品のすき間も調べる。
  入れ替えるもの: マウント(t24v6)、ホイール(t24v2、平行ピン 3×8)、タイヤ(24 × 8.5mm、ゴム)、71T(POM、厚さ2mm、穴φ8)、
                  走行用モーター・軸・ピニオン(新しい位置)、平行ピン・軸受・磁石(main から (0, ±3.5, +4.5))、エンコーダ基板(6.0 × 8.75mm)・MT6835
  vehicle.py が t24 の値で作るもの: フレーム(frame t24v10、0.8mm・吸引する面を埋めた、z 2.0〜2.8、2026-11-23)・スカート、基板(t24v1)、ねじ(新しい位置)、ファンの台(継ぎ目 (14, ±20.3))
  なくすもの: 電池のホルダ(BATTERY_HOLDER = False。電池は両面テープで基板に貼る)
  動かすもの: 電池を 1.5mm 上へ(BATTERY_LIFT。電池の下に高さ 1.2mm までの部品を置くので、スペーサーで浮かせる)
  電池: 2026-11-29 から Palm Power 3S 180mAh 45C(21.2 × 30 × 15mm、16.3g)に入れ替える
  そのまま: ファン(モーター・台)、壁センサ、配線、滑り板・スカート
  羽根: 2026-11-26 から、作った羽根 t24v6(mechanical/impeller/impeller_t24v6.step)に入れ替える
使い方(リポジトリの一番上で): python3 mechanical/vehicle/t24_mass.py → mechanical/vehicle/vehicle_t24_mass.json、mk4_vehicle_t24.step、vehicle_t24.png"""
import os, sys, json
import numpy as np
import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
SCRATCH = os.environ.get('T24_TMP', '/tmp')

# ---- 先にタイヤ24mm の設定を読む: design.py(フレームの切り欠き・ねじ・ファンの台の継ぎ目)と pcb_shape.py(基板の外形)----
sys.path.insert(0, os.path.join(HERE, '../motor_mount')); sys.path.insert(0, os.path.join(HERE, '../wheel'))
sys.path.insert(0, os.path.join(HERE, '../battery_holder')); sys.path.insert(0, os.path.join(HERE, '../../docs/calc/frame'))
sys.path.insert(0, HERE)
import t24 as ft            # design.py の定数と build を t24 に
import pcb_t24              # pcb_shape.outline を t24v1 に
dz = ft.dz
# ---- 機体(vehicle.py v4 の作り方)を作る。FAST=1 だと質量を出したところで sys.exit するので、exec して変数を取り出す ----
os.environ['FAST'] = '1'
sys.argv = [os.path.join(HERE, 'vehicle.py'), SCRATCH, 'v4']
cwd = os.getcwd(); os.chdir(HERE); sys.path.insert(0, HERE)
V = {'__name__': '__main__', '__file__': os.path.join(HERE, 'vehicle.py')}
FRAME_PARAMS = os.path.join(HERE, '../../docs/calc/frame/results/t24v10_params.json')   # frame t24v10(2026-11-23: 吸引する面の窓をカーボンで埋めて 0.8mm に、塩ビなし。t24_outputs.py が書く。t24v9 は 1mm + 塩ビ)
_src = open(os.path.join(HERE, 'vehicle.py')).read()
_old = "FP = json.load(open(os.path.join(HERE, '../../docs/calc/frame/results/final_params.json')))"
assert _old in _src
_src = _src.replace(_old, f"FP = json.load(open({FRAME_PARAMS!r}))")
# main のマウント(v11 の形)は、t24 のねじの位置(t24v4 は |y| 17.7・18.4)では作れない(耳をつなぐ箱が裏返る)ので、t24 のマウントを作る(あとで入れ替えるのと同じもの)
# 2026-11-23(frame t24v10): フレームは 0.8mm(下の面 z 2.0 のまま、上の面 z 2.8)、塩ビのシートはない。ファンの台の輪はフレームの上(z 2.8)に載る
_old3 = "Z_FB, Z_FT = 2.0, 3.0"
assert _old3 in _src
_src = _src.replace(_old3, "Z_FB, Z_FT = 2.0, 2.8")
_old4 = "Z_PC = 3.2 "
assert _old4 in _src
_src = _src.replace(_old4, "Z_PC = 2.8 ")
# 2026-11-24(ファンの台 t24v4): ハブの底(モーターの前の面を受ける所)を 0.6 → 0.8mm に厚くする(ユーザー)。上の面(z 9.4)は同じで、下へ 0.2mm 伸ばす(z 8.6〜9.4)。
# 腕(z 8.8〜10.8)は同じ。羽根の上(z 8.0)とのすき間は、ハブの所だけ 0.8 → 0.6mm
_old6 = "Z_TOP1 = 9.4; Z_TOP0 = Z_ARM0             # モーターの前の面を受けるハブの底"
assert _old6 in _src
_src = _src.replace(_old6, "Z_TOP1 = 9.4; Z_TOP0 = Z_ARM0 - 0.2       # モーターの前の面を受けるハブの底(t24 のファンの台 t24v4: 厚さ 0.8mm)")
_old5 = "add('pc_sheet', poly_solid(sheet, Z_FT, Z_PC), 'pc')"
assert _old5 in _src
_src = _src.replace(_old5, "pass   # 塩ビのシートなし(t24v10)")
_old2 = "right['mount'] = (mm.build(P2).val(), 'resin')"
assert _old2 in _src
_src = _src.replace(_old2, "import mount_t24 as _mt; right['mount'] = (mm.build(_mt.P).val(), 'resin')")
# 2026-11-29(ユーザー「パルム」「おけ」): 電池を Palm Power 3S 180mAh 45C にする(Palm Beach Bots。30 × 15 × 21.2mm、16.3g、メーカーの値)。
# 21.2mm を前後、30mm を左右、15mm を高さにして、今までの電池の場所(22.5 × 32mm)の中に置く。それまでは 1S 180mAh(7.5 × 32 × 14)× 3 を立てて並べる仮の形・14.5g
_old7 = "BAT = dict(x=-5.0, lx=22.5, ly=32.0, lz=14.0)"
assert _old7 in _src
_src = _src.replace(_old7, "BAT = dict(x=-5.0, lx=21.2, ly=30.0, lz=15.0)")
_old8 = "battery=14.5,"
assert _old8 in _src
_src = _src.replace(_old8, "battery=16.3,")
try:
    exec(compile(_src, V['__file__'], 'exec'), V)
except SystemExit:
    pass
os.chdir(cwd)
rows_v, M_v, CG_v, Iz_v = V['rows'], V['M'], V['CG'], V['Izz']
M_main, CG_main, Iz_main = 56.06, np.array([0.68, 0.0, 12.71]), 265.0     # main(vehicle.py v4、2026-11-01)の値
props, RHO, FIXED, ycyl, mirror = V['props'], V['RHO'], V['FIXED'], V['ycyl'], V['mirror']
poly_solid, Z_FB, Z_FT = V['poly_solid'], V['Z_FB'], V['Z_FT']
assert V['dz'] is dz and V['dz'].MOUNT_SCREWS == [(-21.0, 18.4), (6.8, 18.4)]     # 2026-11-23(マウント t24v5)

# ---- 入れ替えるタイヤ24mm の部品(vehicle.py は main の足回り・マウント・電池のホルダを作るので、それを入れ替える)----
import mount as mm, mount_t24 as mt, wheel_t24 as wt, battery_holder as bh, battery_holder_t24 as bht

P = mt.P
ax, az = P['axle']; mx, mz = mm.motor_center(P)
right = {}
right['mount'] = (mm.build(P).val(), 'resin')
right['wheel'] = (wt.build().val(), 'resin')
right['tire'] = (ycyl(12.0, -33.3, -24.8, ax, az).cut(ycyl(10.0, -33.4, -24.7, ax, az)).val(), 'rubber')
right['spur71'] = (ycyl(10.65, -24.8, -22.8, ax, az).cut(ycyl(4.0, -24.9, -22.7, ax, az)).val(), 'pom')   # 歯の分を平均して半径 10.65(ピッチ円 10.65)
right['motor'] = (ycyl(4.3, P['motor_face'], P['motor_face'] + 20.0, mx, mz).union(ycyl(1.2, P['motor_face'] - 0.3, P['motor_face'], mx, mz)).val(), 'motor')
right['shaft'] = (ycyl(0.6, P['motor_face'] - 0.3, -24.4, mx, mz).val(), 'steel')
right['pinion'] = (ycyl(2.25, -22.4, -24.4, mx, mz).cut(ycyl(0.6, -22.3, -24.5, mx, mz)).val(), 'brass')
right['enc_board'] = (cq.Solid.makeBox(6.0, 0.6, 8.75, cq.Vector(-3.0, -17.5, 8.15)), 'fr4')   # hardware/kicad/KOGUMA-Mk4_Encoder_t24
right['mt6835'] = (cq.Solid.makeBox(4.4, 1.2, 5.0, cq.Vector(-2.2, -18.7, 9.5)), 'resin')
for r in rows_v:      # 平行ピン・軸受・磁石は main のものを動かす
    for k in ('pin', 'brg_out', 'brg_in', 'magnet'):
        if r['name'] == k + '_R':
            right[k] = (V['parts'][r['name']][0].translate(cq.Vector(0, 3.5, 4.5)), V['parts'][r['name']][1])
import wheel_t24 as _wt
right['pin'] = (ycyl(1.5, _wt.PIN_Y[0], _wt.PIN_Y[1], ax, az).val(), right['pin'][1])
right['magnet'] = (ycyl(1.5, _wt.PIN_Y[1], _wt.PIN_Y[1] + 1.0, ax, az).val(), right['magnet'][1])   # 2026-11-24: 磁石はピンの端(面を内の軸受の面 y -19.0 にそろえる)   # 2026-11-24: 平行ピン 3×8(ホイール t24v2。main は 3×6)
assert (dz.SX, dz.SY) == (40.0, 21.3), '吸引する面が 80 × 42.6mm でない'     # 2026-11-23(frame t24v4)
new_parts = {}   # 2026-11-23(frame t24v10): 塩ビのシートはない(t24v9 まではマウントが載る所を切ったシートをここで足していた)
for k, (s, m) in right.items():
    new_parts[k + '_R'] = (s, m); new_parts[k + '_L'] = (mirror(s), m)
# 2026-11-26: 吸引ファンの羽根を、vehicle.py の仮の形(φ32・8 枚)から、作った羽根 t24v6(mechanical/impeller/impeller_t24.py)に入れ替える
_imp = cq.importers.importStep(os.path.join(HERE, '../impeller/impeller_t24v6.step')).val()
new_parts['impeller'] = (_imp.translate(cq.Vector(dz.FAN_X, 0, 0)), 'resin')
BATTERY_HOLDER = False      # 2026-11-21: 電池のホルダはやめ、電池の底を両面テープで基板に貼るだけにする(−0.46g)
if BATTERY_HOLDER:
    for sy, nm in ((1, 'L'), (-1, 'R')):
        new_parts[f'battery_holder_{nm}'] = (bh.holder(sy, bht.P, z0=V['Z_PCBT']).val(), 'resin')

DROP = ('impeller', 'pc_sheet', 'mount_', 'wheel_', 'tire_', 'spur41_', 'motor_', 'shaft_', 'pinion_', 'enc_board_', 'as5047p_', 'pin_', 'brg_', 'magnet_', 'battery_holder_')
rows = [dict(r) for r in rows_v if not any(r['name'].startswith(k) for k in DROP)]
BATTERY_LIFT = 1.5     # 2026-11-23: 電池の下に背の低い部品(高さ 1.2mm まで)を置くので、電池を厚さ 1.5mm のスペーサーで浮かせる
for r in rows:
    if r['name'] == 'battery':
        r['c'] = r['c'] + np.array([0.0, 0.0, BATTERY_LIFT]); r['lifted'] = True
assert any(r.get('lifted') for r in rows), '電池が見つからない'
for name, (shape, mat) in new_parts.items():
    v, c, I = props(shape)
    if mat in FIXED:
        m = FIXED[mat]; rho = m / v
    else:
        rho = RHO[mat]; m = v * rho
    rows.append(dict(name=name, mat=mat, vol=v, m=m, c=c, I=I * rho, new=True))
M = sum(r['m'] for r in rows)
CG = sum(r['m'] * r['c'] for r in rows) / M
Izz = sum(r['I'][2, 2] + r['m'] * ((r['c'][0] - CG[0])**2 + (r['c'][1] - CG[1])**2) for r in rows) / 100
GROUP = [('フレーム・シート・スカート・滑り板', ('frame', 'pc_sheet', 'skirt', 'skid')),
         ('モーターマウント × 2', ('mount_',)), ('走行用モーター × 2', ('motor_',)),
         ('車輪・タイヤ・71T・ピニオン・軸・軸受・磁石・エンコーダ', ('wheel', 'tire', 'spur71', 'pinion', 'pin_', 'shaft_', 'brg_', 'magnet', 'enc_board', 'mt6835')),
         ('吸引ファン', ('fan_', 'impeller')), ('基板 + 部品', ('pcb',)), ('電池 + ホルダ', ('battery',)),
         ('壁センサ × 4', ('sensor_',)), ('ねじ・ナット', ('screw_', 'nut_')), ('配線', ('wiring',))]
def group(rows, CG, name_map=None):
    out = []
    for gname, keys in GROUP:
        keys2 = tuple(k.replace('spur71', 'spur41').replace('mt6835', 'as5047p') for k in keys) if name_map else keys
        sel = [r for r in rows if any(r['name'].startswith(k) for k in keys2)]
        out.append(dict(group=gname, m=round(sum(r['m'] for r in sel), 2),
                        iz=round(sum(r['I'][2, 2] + r['m'] * ((r['c'][0] - CG[0])**2 + (r['c'][1] - CG[1])**2) for r in sel) / 100, 1)))
    return out
gt = group(rows, CG)
print(f'main(v4): {M_main:.2f} g、重心 ({CG_main[0]:.2f}, {CG_main[1]:.2f}, {CG_main[2]:.2f}) mm、慣性モーメント {Iz_main:.0f} g·cm²')
print(f't24     : {M:.2f} g、重心 ({CG[0]:.2f}, {CG[1]:.2f}, {CG[2]:.2f}) mm、慣性モーメント {Izz:.0f} g·cm²')
for b in gt:
    print(f"  {b['group']:28s} {b['m']:6.2f} g   {b['iz']:6.1f} g·cm²")
parts_new = {r['name']: round(r['m'], 3) for r in rows if r.get('new')}
print('入れ替えた部品', parts_new)

# ---- ぶつかり: 入れ替えた部品と、ほかのすべての部品のすき間 ----
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
shapes = {k: v[0] for k, v in V['parts'].items() if not any(k.startswith(d) for d in DROP)}
shapes['battery'] = shapes['battery'].translate(cq.Vector(0, 0, BATTERY_LIFT))
shapes.update({k: v[0] for k, v in new_parts.items()})
IGN = {frozenset(p) for p in [('pinion_R', 'spur71_R'), ('pinion_L', 'spur71_L')]}
for sd in 'RL':     # 組み合わせて使う所(圧入・はめ合い・接着・載せる)
    for a, b in (('pin', 'wheel'), ('pin', 'brg_out'), ('pin', 'brg_in'), ('magnet', 'brg_in'), ('magnet', 'pin'), ('brg_out', 'spur71'), ('spur71', 'wheel'),
                 ('tire', 'wheel'), ('shaft', 'pinion'), ('motor', 'shaft'), ('enc_board', 'mt6835'), ('brg_in', 'brg_out'), ('pin', 'spur71'), ('wheel', 'brg_out')):
        IGN.add(frozenset((f'{a}_{sd}', f'{b}_{sd}')))
def dist(a, b):
    d = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped); d.Perform(); return d.Value()
rows_c = []
names = list(shapes)
for i, a in enumerate(names):
    for b in names[i + 1:]:
        if not (a in new_parts or b in new_parts) or frozenset((a, b)) in IGN:
            continue
        ba, bb_ = shapes[a].BoundingBox(), shapes[b].BoundingBox()
        if ba.xmin > bb_.xmax + 1 or bb_.xmin > ba.xmax + 1 or ba.ymin > bb_.ymax + 1 or bb_.ymin > ba.ymax + 1 or ba.zmin > bb_.zmax + 1 or bb_.zmin > ba.zmax + 1:
            continue
        d = dist(shapes[a], shapes[b])
        if d < 0.5:
            ov = shapes[a].intersect(shapes[b]).Volume() if d < 1e-6 else 0.0
            rows_c.append((a, b, round(d, 3), round(ov, 3)))
rows_c.sort(key=lambda r: (r[2], -r[3]))
print('すき間 0.5mm 未満(入れ替えた部品とほか):')
for a, b, d, ov in rows_c:
    pair = {a.rsplit('_', 1)[0], b.rsplit('_', 1)[0]}
    if ov > 1e-3 and 'mount' in pair and any(x.startswith('screw') for x in pair):
        kind = '  ねじ山(下穴 φ1.6 に M2 をねじ込む分)'
    elif ov > 1e-3 and pair in ({'mount', 'motor'}, {'mount', 'brg_out'}, {'mount', 'brg_in'}):
        kind = '  しまりばめ(当たり面)'
    else:
        kind = '  ぶつかる' if ov > 1e-3 else ('  接している' if d < 1e-6 else '')
    print(f'  {a:18s} - {b:18s} すき間 {d:6.3f} mm  重なり {ov:7.3f} mm³' + kind)
json.dump(dict(main=dict(mass=M_main, cg=list(CG_main), iz=Iz_main),
               t24=dict(mass=round(M, 2), cg=[round(c, 2) for c in CG], iz=round(Izz, 1), groups=gt, new_parts=parts_new),
               clearances=[dict(a=a, b=b, gap=d, overlap=ov) for a, b, d, ov in rows_c]),
          open(os.path.join(HERE, 'vehicle_t24_mass.json'), 'w'), ensure_ascii=False, indent=1, default=float)
cq.exporters.export(cq.Compound.makeCompound(list(shapes.values())), os.path.join(HERE, 'mk4_vehicle_t24.step'))

# ---- 絵: 斜め前から・横から(材料ごとの色)----
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
plt.rcParams['font.family'] = 'WenQuanYi Zen Hei'; plt.rcParams['axes.unicode_minus'] = False
mats = {k: v[1] for k, v in V['parts'].items() if not any(k.startswith(d) for d in DROP)}
mats.update({k: v[1] for k, v in new_parts.items()})
COLM = dict(carbon='#4a463f', pc='#9ecae1', film='#e8e8b0', skid='#f0f0f0', resin='#f28e2b', motor='#a0a0a0', fan_motor='#a0a0a0', steel='#666666',
            brass='#d4af37', pom='#d9822b', rubber='#262626', ndfeb='#e15759', fr4='#2e8b57', battery='#e0c060', sensor='#5aa0ff', nylon='#eeeeee',
            pa12='#888888', titanium='#999999', aluminum='#bbbbbb', ptfe='#ffffff')
def tris(shape, tol=0.08):
    v, t = shape.tessellate(tol, 0.4)
    v = np.array([(p.x, p.y, p.z) for p in v])
    return v[np.array(t)] if len(t) else np.zeros((0, 3, 3))
from matplotlib.colors import to_rgba
TT, CC = [], []
for k, s in shapes.items():
    T = tris(s)
    if len(T):
        alpha = 1.0
        if k == 'pcb':
            alpha = 0.35     # 2026-11-26: 基板を半分すかして、下の羽根・ファンの台を見えるようにする
        TT.append(T); CC += [to_rgba(COLM.get(mats.get(k), '#cccccc'), alpha)] * len(T)
TT = np.concatenate(TT)
fig = plt.figure(figsize=(16, 18))
for i, (el, az, ttl) in enumerate(((26, -130, '斜め前(右)から(基板はすかして描く)'), (32, 50, '斜め後ろ(左)から'), (0, -90, '右から(横)'), (90, -90, '上から'))):
    ax = fig.add_subplot(3, 2, i + 1, projection='3d')
    ax.add_collection3d(Poly3DCollection(TT, facecolors=CC, edgecolor='none'))
    ax.set_xlim(-52, 52); ax.set_ylim(-40, 40); ax.set_zlim(0, 35); ax.set_box_aspect((104, 80, 35), zoom=1.2 if el != 90 else 1.1)
    ax.view_init(el, az); ax.set_title(ttl, fontsize=11); ax.set_axis_off()
# 2026-11-26: ファンの中心を通る前後の断面(y = 0 で切って、右から見る)。羽根・ファンの台・モーター・フレーム・基板の高さの関係を見る
from matplotlib.patches import Polygon as MplPolygon
ax = fig.add_subplot(3, 1, 3)
slab = cq.Solid.makeBox(140, 0.02, 60, cq.Vector(-70, -0.01, -5))
for k, s in shapes.items():
    bb = s.BoundingBox()
    if bb.ymin > 0.01 or bb.ymax < -0.01:
        continue
    sec = s.intersect(slab)
    for f in sec.Faces():
        if abs(f.normalAt().y) < 0.5:
            continue
        # 切り口の面を三角に分けて描く(面のふちをたどると、辺の向きがそろわず形がゆがむため)
        fv, ft = f.tessellate(0.01, 0.2)
        for tri in ft:
            pts = [(fv[n].x, fv[n].z) for n in tri]
            ax.add_patch(MplPolygon(pts, closed=True, fc=COLM.get(mats.get(k), '#cccccc'), ec=COLM.get(mats.get(k), '#cccccc'), lw=0.3))
ax.set_xlim(-52, 52); ax.set_ylim(0, 32); ax.set_aspect('equal')
ax.set_xlabel('x [mm](前が +)'); ax.set_ylabel('z [mm](床から)')
ax.set_title('ファンの中心を通る断面(y = 0、右から見る)。羽根(z 3.3〜8.9)・ファンの台・ファンのモーター・フレーム・基板', fontsize=11)
fig.suptitle(f'タイヤ24mm の機体 t24: {M:.1f}g、重心 ({CG[0]:.2f}, {CG[1]:.2f}, {CG[2]:.2f}) mm、慣性モーメント {Izz:.0f} g·cm²', fontsize=12)
fig.tight_layout(rect=(0, 0, 1, 0.97)); fig.savefig(os.path.join(HERE, 'vehicle_t24.png'), dpi=100)
print('絵', os.path.join(HERE, 'vehicle_t24.png'))

# ---- 絵(2026-11-27、ユーザー「今わかってる色で機体を見せて」): 注文した材料の色で描く。一次スカート・二次スカート(袋)も足す ----
# 色が決まっていないもの(基板・一次スカートのフィラメント・電池など)は仮の色。部品の名前の頭で色を決める
REAL = [('frame', '#262626'),                      # カーボン
        ('mount_', '#e6d39a'), ('fan_case', '#e6d39a'),   # JLC Temp Resin(薄い黄色)
        ('wheel_', '#1a1a1a'), ('sensor_holder_', '#1a1a1a'),   # JLC Black Resin
        ('impeller', '#f4f4f4'),                   # DMM 高精細プラスチック(白、仮)
        ('tire_', '#3b3b3b'), ('spur71_', '#f0f0f0'),     # タイヤ(ゴム)、71T(白、仮)
        ('motor_', '#b8b8b8'), ('fan_motor', '#b8b8b8'),
        ('pcb', '#f2f2f2'), ('enc_board_', '#f2f2f2'), ('mt6835_', '#202020'),   # 基板(2026-11-27: 白のレジストで描く、ユーザー「基板白にしてみて」)
        ('battery', '#9aa0a6'),                    # 電池(仮)
        ('sensor_', '#5aa0ff'),
        ('skid_', '#f5f5f5'),                      # カグスベール
        ('screw_', '#777777'), ('nut_', '#777777'), ('pin_', '#9a9a9a'), ('shaft_', '#9a9a9a'), ('fan_shaft', '#9a9a9a'),
        ('brg_', '#9a9a9a'), ('magnet_', '#8a8a8a'), ('pinion_', '#c9a227'),
        ('skirt1', '#a0a0a0'),                     # 一次スカート(PETG、色は未定)
        ('film', '#7fb3e6')]                       # 二次スカート(Digi-Key の青い袋)


def real_color(name):
    for head, c in REAL:
        if name.startswith(head):
            return c
    return '#cccccc'


shapes2 = {k: v for k, v in shapes.items() if k != 'skirt'}       # 機体のモデルの仮のスカートは描かない
shapes2['skirt1'] = cq.importers.importStep(os.path.join(HERE, '../skirt/skirt_t24v3.step')).val()
sys.path.insert(0, os.path.join(HERE, '../skirt'))
import film_t24
_film2d = film_t24.film_outline()
_zf = 1.0 - 0.15 - 0.05
_film = cq.Workplane('XY').workplane(offset=_zf).polyline(list(_film2d.exterior.coords)[:-1]).close().extrude(0.05)
for _h in _film2d.interiors:
    _film = _film.cut(cq.Workplane('XY').workplane(offset=_zf - 0.1).polyline(list(_h.coords)[:-1]).close().extrude(0.25))
shapes2['film'] = _film.val()
TT2, CC2 = [], []
for k, s in shapes2.items():
    T = tris(s)
    if len(T):
        a = 1.0
        if k == 'pcb':
            a = 0.85     # 白い基板は、ほとんどすかさない(下のファンの台が少し見える程度)
        if k == 'film':
            a = 0.75
        TT2.append(T); CC2 += [to_rgba(real_color(k), a)] * len(T)
TT2 = np.concatenate(TT2)
fig = plt.figure(figsize=(16, 12), facecolor='#dfe5ea')     # 白い基板が見えるよう、背景をうすい灰色に
for i, (el, az, ttl) in enumerate(((26, -130, '斜め前(右)から'), (32, 50, '斜め後ろ(左)から'), (0, -90, '右から(横)'), (-90, -90, '真下から(右が前)'))):
    ax = fig.add_subplot(2, 2, i + 1, projection='3d')
    ax.set_facecolor('#dfe5ea')
    ax.add_collection3d(Poly3DCollection(TT2, facecolors=CC2, edgecolor='none'))
    ax.set_xlim(-52, 52); ax.set_ylim(-40, 40); ax.set_zlim(0, 35); ax.set_box_aspect((104, 80, 35), zoom=1.2)
    ax.view_init(el, az); ax.set_title(ttl, fontsize=11); ax.set_axis_off()
fig.suptitle('注文した材料の色: カーボン(黒)、Temp Resin(薄い黄: マウント・ファンの台)、Black Resin(黒: ホイール・壁センサのホルダ)、'
             '羽根(白、仮)、青い袋(二次スカート)、基板(白のレジスト、ためし)。\n一次スカート(灰)・電池・71T(白)は色が決まっていない仮の色', fontsize=11)
fig.tight_layout(rect=(0, 0, 1, 0.95)); fig.savefig(os.path.join(HERE, 'vehicle_t24_colors.png'), dpi=100, facecolor=fig.get_facecolor())
print('絵', os.path.join(HERE, 'vehicle_t24_colors.png'))
# 2026-11-27: 色の図の三角(TT2)と色(CC2)を書き出す(mechanical/vehicle/led_colors.py が LED の色を変えて描くのに使う)
np.savez_compressed(os.path.join(SCRATCH, 'vehicle_t24_colors.npz'), tris=TT2, colors=np.array(CC2))
print('三角と色', os.path.join(SCRATCH, 'vehicle_t24_colors.npz'))
