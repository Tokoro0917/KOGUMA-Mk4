"""タイヤ24mm の機体の一次スカート(2026-11-26、ユーザー「一次スカートを作ろうと」)。
t24v4(2026-12-16、ユーザー「一次スカートちゃんとした長方形にしてほしい、こちらで改良したいので」): 寸法は t24v3 のまま、
  きれいな長方形の枠(外の箱 − 内の箱、角は丸めない)にした。t24v3 はフレームの形(三角に分けた面)と重ねて角を丸めた
  折れ線から作っていたので、STEP の面が細かく分かれ、Fusion で寸法を直しにくかった。t24v4 の STEP は面が 10 枚だけ。
t24v3(2026-11-27、ユーザー「2.5mm にして」): 枠の幅を 2.0 → 2.5mm にした(外のふちはそのまま)。
t24v2(2026-11-26、ユーザー「それは吸着できない。ネジの内側に入れて」): 枠の横をマウントのねじの頭より内側に入れた。
  t24v1 は吸引する面(80 × 42.6mm)のふちに沿い、ねじの頭(床から 0.9mm、枠より低い)が囲む面の中に入っていた。
t24v1: 吸引する面のふちに沿った枠。
吸引する面(フレームの下、80 × 42.6mm)のまわりを囲む平らな枠。自分の 3D プリンタ(FDM)で印刷し、両面テープでフレームの下に貼る。
下に二次スカート(フィルム)を貼って床に近づける前提。
考え方は KOGUMA.MK3 の「一次スカート」(底板の下に貼る四角い枠、外 23 × 49.6mm・内 15 × 41.6mm・厚さ 1mm)と、
ToraNeko.Mk3 のスカート枠(mechanical/skirt_slider/、両面テープの厚さの分だけ低く作る)。
使い方(リポジトリの一番上で): python3 mechanical/skirt/skirt_t24.py
  → mechanical/skirt/skirt_t24v1.stl(印刷の向き: フレームに貼る面が下)
     mechanical/skirt/skirt_t24v1.step・mechanical/order_t24/14_skirt_t24v1.step(機体の座標)
     mechanical/skirt/skirt_t24v1.png(フレーム・ねじの頭・滑り板と重ねた図)

寸法の決め方(座標は機体と同じ。原点は車軸の真ん中の床、+x 前、+y 左、mm):
  - 高さ: 下の端を床から 1.0mm(ユーザー)。フレームの下の面は z 2.0 なので、両面テープ(厚さ TAPE_T)の分だけ低く作る(ToraNeko と同じ)
  - 枠の横(t24v2): マウントのねじの頭(鉄 低頭 M2、頭 φ3.8、(6.8, ±18.4)・(−21, ±18.4)、|y| 16.5〜20.3)の内側。
    外のふち |y| 16.2(ねじの頭と 0.3mm)、内のふち |y| 16.2 − W
  - 枠の前後: 外のふち x ±40(吸引する面のふち。そのすぐ外にフレームの窓がかかるので広げない)。内のふちは x ±(40 − W)
  - 前後の滑り板(カグスベール φ5、(±45, 0))のまわりは 0.5mm あける
  - 機体が加減速で 0.64° 傾いて滑り板が床に着いても、枠の前後の端(x ±40)は床から 0.56mm 残る(床に当たらない)"""
import os
import cadquery as cq
from shapely.geometry import box, Point, Polygon
from shapely.ops import unary_union
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

VER = 't24v4'
HERE = os.path.dirname(os.path.abspath(__file__))
FRAME_STEP = os.path.join(HERE, '..', 'order_t24', '01_frame_t24v10.step')

SUCTION_X = 40.0          # 吸引する面の半分(前後)
SUCTION_Y = 21.3          # 吸引する面の半分(左右)
W = 2.5                   # 枠の幅(t24v3、ユーザー。t24v2 は 2.0mm)
X_OUT = 40.0              # 枠の前後の外のふち(吸引する面のふち x ±40。その外はフレームの窓がかかるので広げない)
Y_OUT = 16.2              # 枠の横の外のふち(t24v2: ねじの頭 |y| 16.5 の 0.3mm 内)
Z_FRAME_BOTTOM = 2.0      # フレームの下の面
Z_BOTTOM = 1.0            # 枠の下の端(床から、ユーザー)
TAPE_T = 0.15             # 両面テープの厚さ(パッケージの厚さに合わせて変える)
THICK = Z_FRAME_BOTTOM - Z_BOTTOM - TAPE_T   # 印刷する厚さ(0.85mm)
SCREWS = [(6.8, 18.4), (6.8, -18.4), (-21.0, 18.4), (-21.0, -18.4)]
SCREW_HEAD_R = 1.9        # 低頭 M2 の頭 φ3.8
SCREW_CLEAR = 0.3
SKIDS = [(45.0, 0.0), (-45.0, 0.0)]
SKID_R = 2.5
SKID_CLEAR = 0.5


def frame_bottom_outline():
    """フレームの下の面(z 2.0)で、カーボンがある所の形(shapely)"""
    frame = cq.importers.importStep(FRAME_STEP).val()
    cut = frame.intersect(cq.Solid.makeBox(200, 200, 0.02, cq.Vector(-100, -100, Z_FRAME_BOTTOM + 0.1)))
    # 切り口の面を三角に分けて、三角を全部つなげる(面のふちをたどると、辺の向きがそろわず形がゆがむため)
    polys = []
    for face in cut.Faces():
        if abs(face.normalAt().z) < 0.5:
            continue
        verts, tris = face.tessellate(0.01, 0.1)
        for t in tris:
            polys.append(Polygon([(verts[n].x, verts[n].y) for n in t]))
    return unary_union(polys).buffer(0.001).buffer(-0.001)


def skirt_outline(carbon):
    """枠の形(上から見た形、shapely)。外の長方形から内の長方形を抜いただけ(t24v4)"""
    outer = box(-X_OUT, -Y_OUT, X_OUT, Y_OUT)
    inner = box(-X_OUT + W, -Y_OUT + W, X_OUT - W, Y_OUT - W)
    ring = outer.difference(inner)
    # 枠がフレームのカーボンの上にほぼ全部乗ること。前の端 x 40 の y 12.4〜13.7 で、フレームの窓の角の丸みに
    # 0.02mm だけかかる(0.02mm²。t24v3 はここをフレームの形で切っていた)。貼るのには困らない
    off_area = ring.difference(carbon).area
    print(f'フレームの窓にかかる面積 {off_area:.3f} mm²')
    assert off_area < 0.1, 'フレームの窓にかかる'
    for x, y in SCREWS:      # ねじの頭とは重ならないはず(t24v2 から枠の外)
        assert ring.distance(Point(x, y).buffer(SCREW_HEAD_R, 64)) >= SCREW_CLEAR - 1e-6, 'ねじの頭に近すぎる'
    for x, y in SKIDS:       # 滑り板とも重ならないはず(x ±45、枠の外のふちは x ±40)
        assert ring.distance(Point(x, y).buffer(SKID_R, 64)) >= SKID_CLEAR - 1e-6, '滑り板に近すぎる'
    return ring


def min_width(ring):
    """枠の一番細い所の幅のおおよその値(内へ少しずつ削って、切れるまでの量 × 2)"""
    w = 0.0
    while True:
        test = ring.buffer(-(w + 0.05))
        if test.is_empty or test.geom_type == 'MultiPolygon' or len(test.interiors) == 0:
            return 2 * (w + 0.05)
        w += 0.05


carbon = frame_bottom_outline()
ring = skirt_outline(carbon)
print(f'枠 {VER}: 面積 {ring.area:.0f} mm²、厚さ {THICK:.2f}mm、体積 {ring.area * THICK:.0f} mm³、'
      f'重さ {ring.area * THICK * 1.27 / 1000:.2f} g(PETG 1.27 g/cm³)、一番細い所 約 {min_width(ring):.1f}mm')
inner_area = Polygon(ring.interiors[0]).area
print(f'囲む面積 {inner_area:.0f} mm²(フレームの吸引する面 80 × 42.6 = 3,408mm²。t24v1 は 3,035mm²)')

# 立体: 機体の座標(枠は z 1.0〜1.85。上にテープ 0.15mm)。
# 外の長方形と内の長方形を同じ面に描き(内の長方形は穴になる)、そのまま押し出す。箱から箱を抜く(ブール演算)と、
# STEP の辺に余計な曲線の情報が付くので、押し出しだけで作る(2026-12-16、ユーザー「内側の角も」「作り直して」)
solid = (cq.Workplane('XY').workplane(offset=Z_BOTTOM)
         .rect(2 * X_OUT, 2 * Y_OUT)
         .rect(2 * (X_OUT - W), 2 * (Y_OUT - W))
         .extrude(THICK))
assert solid.val().isValid()
# 角がすべて直角であること: 辺は直線だけで、上の面の角は外 4 つ・内 4 つ
assert set(e.geomType() for e in solid.edges().vals()) == {'LINE'}
top_face = solid.faces('>Z').val()
assert len(top_face.outerWire().Vertices()) == 4 and len(top_face.innerWires()) == 1
assert len(top_face.innerWires()[0].Vertices()) == 4
print(f'面の数 {len(solid.faces().vals())}、外 {2 * X_OUT:.1f} × {2 * Y_OUT:.1f}mm、内 {2 * (X_OUT - W):.1f} × {2 * (Y_OUT - W):.1f}mm')
cq.exporters.export(solid, os.path.join(HERE, f'skirt_{VER}.step'))
cq.exporters.export(solid, os.path.join(HERE, '..', 'order_t24', f'14_skirt_{VER}.step'))
# 印刷の向き: フレームに貼る面(上の面)を下にする(裏返して、下の面を z 0 に)
printed = solid.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, Z_BOTTOM + THICK))
cq.exporters.export(printed, os.path.join(HERE, f'skirt_{VER}.stl'), tolerance=0.01, angularTolerance=0.1)

# 図: 上から見た図(フレーム・ねじの頭・滑り板・ファンの穴と重ねる)
plt.rcParams['font.family'] = 'IPAPGothic'
fig, ax = plt.subplots(figsize=(11, 8))
from matplotlib.path import Path
from matplotlib.patches import PathPatch


def fill(geom, color, alpha, label=None):
    """穴のある形を、穴を抜いて塗る"""
    geoms = [geom] if geom.geom_type == 'Polygon' else list(geom.geoms)
    for k, g in enumerate(geoms):
        verts = []
        codes = []
        for ringline in [g.exterior] + list(g.interiors):
            xy = list(ringline.coords)
            verts += xy
            codes += [Path.MOVETO] + [Path.LINETO] * (len(xy) - 2) + [Path.CLOSEPOLY]
        ax.add_patch(PathPatch(Path(verts, codes), fc=color, ec='none', alpha=alpha, label=label if k == 0 else None))


fill(carbon, '#4a463f', 0.35, 'フレーム(上から見た向き)')
fill(ring, '#f28e2b', 0.95, f'一次スカート {VER}')
sx, sy = box(-SUCTION_X, -SUCTION_Y, SUCTION_X, SUCTION_Y).exterior.xy
ax.plot(sx, sy, color='#257de0', lw=1, ls='--', label='フレームの吸引する面(80 × 42.6mm、カーボンで埋めた所)')
for k, (x, y) in enumerate(SCREWS):
    ax.add_patch(plt.Circle((x, y), SCREW_HEAD_R, color='#666666', label='マウントのねじの頭(低頭 M2)' if k == 0 else None))
for k, (x, y) in enumerate(SKIDS):
    ax.add_patch(plt.Circle((x, y), SKID_R, color='#9ecae1', label='滑り板(カグスベール φ5)' if k == 0 else None))
ax.set_aspect('equal')
ax.set_xlim(-52, 52)
ax.set_ylim(-37, 37)
ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.08), ncol=2, frameon=False, fontsize=9)
ax.set_title(f'一次スカート {VER}(上から見た図。厚さ {THICK:.2f}mm + 両面テープ {TAPE_T}mm、下の端は床から {Z_BOTTOM}mm)', fontsize=12)
ax.set_xlabel('x [mm](前が +)')
ax.set_ylabel('y [mm](左が +)')
fig.tight_layout()
fig.savefig(os.path.join(HERE, f'skirt_{VER}.png'), dpi=120)
print('書き出した')
