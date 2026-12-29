"""タイヤ24mm 用のホイール。右側、左は y を反転(左右は同じ形で、左は 180° 回して付ける)。CadQuery で作る。
座標は機体と同じ(原点は車軸の真下の床、+x 前、+y 左、z 上、mm)。車軸 (0, y, 12.0)。
タイヤ(MK3 と同じ 24mm、内径・幅はミニッツのナローから推定 φ20 × 8.5mm)を y -33.3〜-24.8 に受ける。
71T(厚さ 2mm、y -24.8〜-22.8)はホイールの内側の面に接着する。車軸は **3×8 の平行ピン(y -28.0〜-20.0)** を内側から 4.8mm 圧入する。

t24v10(2026-12-04〜05、夜通しの改良。build_t24v10() と W): t24v9 と同じ「箱の形 + 外の面に 5 本スポーク」を、軽く・強く作り直した。
  1. 回る形(外の輪・内の円板・ハブ・外の面の円板)を、断面の図(半径 r と y)を 1 回まわして作る。断面の内の角は全部丸める
     (丸み 0.6mm、外の面の円板と外の輪の角は 0.75mm)。樹脂はもろいので、尖った角に力が集まらないようにするため
  2. 内の円板 1.2 → 0.9mm。ただしハブの所は 1.2mm で、半径 6.5 まで薄くなっていく(円すい)。横の力で強く曲げられるのはハブの近く
  3. 外の面の円板 0.8mm → ハブの所 1.1mm・外の輪の所 0.9mm(円すい)
  4. スポークを根元 2.2mm・先 1.6mm のテーパーに(t24v9 は 1.6mm 一定)。窓の角を丸める(内の端 0.7mm、外の端 1.2mm)
  5. 外の面のハブに、センターキャップのようなくぼみ(半径 1.5mm、底 y -29.6、底の角の丸み 0.4)。ピンの穴の底との間の板は 1.6mm
  6. くぼみの底とピンの穴の底をつなぐ逃げ穴 φ1.0。ピンを圧入するときの空気と、洗い残しの樹脂が抜ける
  7. スポークの向き: 真上がスポーク、真下が窓の真ん中(t24v9 は真上が窓)
  FEM(docs/calc/t24_wheel_detail.py、スポークの向きを 3 つ変えた悪い方。向きを変えた STEP は wheel_t24v10_phases.py、ログは fem_t24v10/): 重さ 1.21 → 1.12g、つまむと 5.8 → 8.1 µm/N、
  吸引 1,000g のターンの安全率 3.6 → 3.5(ピンの穴の底の尖った角を除くと 4.5)、外の端が横へ 59 → 71 µm。
  ピンの穴・71T の段・軸受の段・タイヤの座・外形は t24v9 と同じ。経緯は docs/spec.md の「ホイールの強さ」
t24v9(2026-12-04): 外の面に 5 本スポークの円板 0.8mm を足した(外の輪の端がつまむとたわむ。wheel_variants_t24.py の E)。
t24v8: ピンの穴 φ2.95 → φ2.99(2026-12-04、ピンが入らなかった)。t24v7: ピンの穴を 0.2mm 浅く(磁石を軸受の面にそろえる)。
t24v6: 71T の芯出しの段 φ8.05(少しきつめ)。t24v5: φ8.1。t24v4: φ8.0。t24v3、2026-11-24: 窓なし・円板 1.2mm・面取りなし。
t24v2 は窓 6つ・1.0mm、t24v1 は 2026-11-21。t24v9 までの形は build_t24v9() と W_T24V9 で作る(値を変えると t24v1〜v9 の形になる)。
t24v2(2026-11-24、ユーザー): ピンを 3×6 → 3×8 にし、ホイールの穴を 3 → 5mm に深くした(穴の縁の面圧 31 → 11MPa、docs/calc/t24_wheel_strength.py)。
ピンの内の端(y -20.0)と磁石・エンコーダの位置は t24v7 から同じ。
使い方(リポジトリの一番上で): python3 mechanical/wheel/wheel_t24.py"""
import math
import cadquery as cq
import os, sys
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import cq_arcs     # 丸い所を本当の円弧にする(2026-11-24)

VER = 't24v10'
PIN_Y = (-28.0, -20.0)      # 平行ピン 3×8 の両端(機体のモデル・確かめるスクリプトが使う)。2026-11-24: ステンレス(SUS303・304)にする(磁石の磁束を吸わないように)。
                            # t24v7(2026-11-24): 0.2mm 内へ(-28.2〜-20.2 から)。端に貼る磁石(1mm)の面を、内の軸受の内の面(y -19.0)にそろえる(ユーザー)。
                            # 磁石と MT6835 のすき間 0.5 → 0.3mm、磁石が軸受の内輪に入る長さ 1.0 → 0.8mm
AX = (0.0, 12.0)            # 車軸 (x, z)

# ---- t24v10 の寸法(build_t24v10 が使う)----
# 夜通しの改良(2026-12-04〜05)の第 5 回の一番(案 r5a)。半径は車軸から、y は機体の座標 [mm]
W = dict(
    shape='t24v10',         # build() がどちらの作り方を使うか
    od=20.0,                # 外の輪の外径 = タイヤの内径(推定。実物で測る)
    y_out=-33.3,            # 外の面(タイヤをはめる側)
    y_glue=-24.8,           # 71T を貼る面(内の円板の内の面)。タイヤを受ける幅 8.5mm(推定)
    rim=0.8,                # 外の輪の厚さ(JLC のすすめる最小)
    web=0.9,                # 内の円板の厚さ(外の輪の側)。t24v9 は 1.2
    web_t_hub=1.2,          # 内の円板の厚さ(ハブの所)
    web_taper_r=6.5,        # 内の円板が web の厚さになる半径(ハブからここまで、厚さがまっすぐ変わる)
    hub_r=2.4,              # ハブの半径(ピンの穴 φ2.99 のまわりの肉 0.9mm)
    face_t_hub=1.1,         # 外の面の円板の厚さ: ハブの所
    face_t_rim=0.9,         # 外の面の円板の厚さ: 外の輪の所
    fillet=0.6,             # 断面の内の角(空きの角)の丸み
    fillet_rim_face=0.75,   # 外の面の円板と外の輪の内の角の丸み(つまんで曲げられる外の端の輪を太くする)
    n_spoke=5,              # スポークの数
    spoke_w_hub=2.2,        # スポークの幅: 根元(車軸から 3mm の所)
    spoke_w_rim=1.6,        # スポークの幅: 先(外の輪の内の面、半径 9.2 の所)
    win_r0=3.3,             # 窓の内の半径
    win_r1=8.6,             # 窓の外の半径(外の輪の内の面との間 0.6mm)
    win_round=0.7,          # 窓の内の端の角(スポークの根元)の丸み
    win_round_out=1.2,      # 窓の外の端の角(スポークの先と外の輪の間)の丸み。FEM でここに力が集まっていたので大きく
    win_round_split_r=6.0,  # 窓の内の端と外の端の丸みを切り替える半径(窓の縁がまっすぐな所)
    phase_deg=18.0,         # スポークの向き [度](xz 面で +x から z の側へ)。18° で真上がスポーク、真下が窓の真ん中
    cap_r=1.5,              # センターキャップのくぼみの半径(ハブの筒 0.9mm が残る)
    cap_y1=-29.6,           # くぼみの底の y(ピンの穴の底 -28.0 との間の板 1.6mm。ピンを押し込む力で割れないように)
    cap_round=0.4,          # くぼみの底の角の丸み
    vent_d=1.0,             # くぼみの底とピンの穴の底をつなぐ逃げ穴の直径(JLC3DP の光造形の最小の穴 φ1.0)
    boss_r=4.025, boss_y1=-23.4,     # 71T の芯出しの段 φ8.05(t24v6 から)
    spacer_r=1.9, spacer_y1=-23.2,   # 外の軸受の内輪に当たる段 φ3.8
    pin_r=1.495, pin_y0=-28.0,       # 平行ピン 3×8 の穴 φ2.99(内から止まり穴、圧入。t24v8 から)
)

# ---- t24v9 までの寸法(build_t24v9 が使う)----
W_T24V9 = dict(
    shape='t24v9',
    od=20.0,                # ホイールの外径 = タイヤの内径(推定。実物で測る)
    y_out=-33.3, y_in=-24.8,   # タイヤを受ける幅 8.5mm(推定)
    rim=0.8,                # 外の輪の厚さ(JLC のすすめる最小)
    web=1.2, web_y=-24.8,   # 円板(内側の面、71T を貼る面)の厚さ。t24v3: 1.0 → 1.2mm(docs/calc/t24_wheel_fem.py で安全率 3.8 / 2.4)
    win_fix=True,
    hub_r=2.5,              # ピンを囲むハブ
    hub_y0=-29.2,           # ハブの外の端(ピンの穴の底 1.0mm)。t24v1 は -27.2
    boss_r=4.025, boss_y1=-23.4,   # 71T の穴の中に入る段: 71T の芯を出す。外の軸受(-23.2)から 0.2mm。
                                 # t24v4(2026-11-24): φ7.6 → φ8.0(MK3 の京商のホイールのギアがはまる所が φ8 だった。ユーザー)。
                                 # t24v5: φ8.1。t24v6: **φ8.05**(71T の穴 φ8 に半径で 0.025mm きつめ。ユーザー)。入らなければ紙やすりで合わせる
    spacer_r=1.9, spacer_y1=-23.2,   # 外の軸受の内輪に当たる段(内輪だけに当たり、外輪とつばには触れない)
    pin_r=1.5, pin_y0=-28.0, pin_clear=-0.01,   # t24v8(2026-12-04): φ2.95 → **φ2.99**(届いた t24v7 に平行ピン 3×8 が入らなかった。ユーザー)。t24v7: 穴の底 -28.2 → -28.0(深さ 4.8mm)。   # 平行ピンの穴(圧入。φ2.95、深さ 5mm)。t24v1 は -26.2(深さ 3mm)
    holes=0, hole_r0=3.6, hole_r1=8.6, spoke_w=1.4,   # t24v3(2026-11-24): 窓なし(t24v2 までは扇形の窓 6つ、スポーク 1.4mm。ターンの横の力で安全率 0.7 だった)
    # t24v9(2026-12-04): 外の面に 5 本スポークの円板(厚さ 0.8mm、スポークの幅 1.6mm、窓の内の半径 3.4mm)。外の輪の端をつまんだときの
    #   たわみ 100 → 6 µm/N、吸引 1,000g のターンの安全率 2.8 → 3.6(docs/calc/t24_wheel_compare.py)。片側 +0.21g。ユーザー「5 本スポーク」
    face=(0.8, 5, 1.6, 3.4),
    chamfer=0.0,            # t24v3: ピンの穴の入口の面取りをやめる(マウントと同じ。t24v2 までは 0.3)
)

def ycyl(r, y0, y1, x=AX[0], z=AX[1]):
    lo, hi = min(y0, y1), max(y0, y1)
    return cq.Workplane('XZ', origin=(x, 0, z)).circle(r).extrude(-(hi - lo)).translate((0, lo, 0))

def window(r0, r1, a0, a1, y0, y1):
    """xz 面の扇形の窓(半径 r0〜r1、角度 a0〜a1)を y 方向に伸ばした形"""
    n = 16
    pts = [(r1 * math.cos(a0 + (a1 - a0) * k / n), r1 * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]
    pts += [(r0 * math.cos(a1 - (a1 - a0) * k / n), r0 * math.sin(a1 - (a1 - a0) * k / n)) for k in range(n + 1)]
    # 2026-11-24: 円弧の所を本当の円弧にして作る(STEP がギザギザにならないように、cq_arcs.py)
    return cq_arcs.prism_xz([(AX[0] + u, AX[1] + v) for u, v in pts], y0, y1)


def build(W=W):
    """ホイールを作る。W の shape が 't24v10' なら t24v10 の作り方、そうでなければ t24v9 までの作り方"""
    if W.get('shape') == 't24v10':
        return build_t24v10(W)
    return build_t24v9(W)


# ======== t24v10 の作り方 ========

def hollow_corners(W):
    """断面(r, y)の空き(外の面の円板と内の円板の間の中空の所)の角の点を、ぐるりと反時計回りに返す(丸める前)。
    外の面の円板の空き側の面は、ハブ(face_t_hub)から外の輪(face_t_rim)までまっすぐ変わる。
    内の円板の空き側の面は、外の輪から web_taper_r までは平ら(厚さ web)、そこからハブまでまっすぐ厚くなる(web_t_hub)"""
    r_in = W['od'] / 2 - W['rim']                  # 外の輪の内の面の半径
    y_face_hub = W['y_out'] + W['face_t_hub']      # 外の面の円板の空き側の面(ハブの所)
    y_face_rim = W['y_out'] + W['face_t_rim']      # 外の面の円板の空き側の面(外の輪の所)
    y_web = W['y_glue'] - W['web']                 # 内の円板の空き側の面(平らな所)
    y_web_hub = W['y_glue'] - W['web_t_hub']       # 内の円板の空き側の面(ハブの所)
    return [(W['hub_r'], y_face_hub),      # 0: ハブと外の面の円板の角
            (r_in, y_face_rim),            # 1: 外の面の円板と外の輪の角
            (r_in, y_web),                 # 2: 外の輪と内の円板の角
            (W['web_taper_r'], y_web),     # 3: 内の円板が厚くなり始める折れ目(約 176° のゆるい角)
            (W['hub_r'], y_web_hub)]       # 4: 内の円板とハブの角


def unit(dx, dy):
    """向き (dx, dy) を長さ 1 にする"""
    length = math.hypot(dx, dy)
    return (dx / length, dy / length)


def rounded_corner(p_prev, p, p_next, rad):
    """角 p(前の点 p_prev、次の点 p_next)を半径 rad の円弧で丸めるときの、円弧の始まり・真ん中・終わりの点を返す。
    角の 2 本の辺に接する円を置き、接する点が始まりと終わりになる"""
    u1 = unit(p_prev[0] - p[0], p_prev[1] - p[1])     # 角から前の点への向き
    u2 = unit(p_next[0] - p[0], p_next[1] - p[1])     # 角から次の点への向き
    cos_angle = u1[0] * u2[0] + u1[1] * u2[1]
    # 計算の誤差で cos が -1〜1 の外へ少しはみ出すと acos が失敗するので、-1〜1 に収める
    if cos_angle > 1.0:
        cos_angle = 1.0
    if cos_angle < -1.0:
        cos_angle = -1.0
    angle = math.acos(cos_angle)                             # 角の大きさ [rad]
    half = angle / 2                                         # 角の大きさの半分
    d = rad / math.tan(half)                                 # 角から接する点までの長さ
    start = (p[0] + u1[0] * d, p[1] + u1[1] * d)
    end = (p[0] + u2[0] * d, p[1] + u2[1] * d)
    bisector = unit(u1[0] + u2[0], u1[1] + u2[1])            # 角を 2 つに分ける向き(円の中心の側)
    h = rad / math.sin(half) - rad                           # 角から円弧の真ん中までの長さ
    middle = (p[0] + bisector[0] * h, p[1] + bisector[1] * h)
    return start, middle, end


def hollow_wire(W):
    """空きの輪郭の線(CadQuery の Wire、xy 面に r → x、y → y)を、直線と本当の円弧で作る。
    空きの角は 5 つとも出っぱった角なので、全部丸める(= 本体の内の角の丸み)。
    角 1(外の面の円板と外の輪)だけ fillet_rim_face、ほかは fillet。角 3 はゆるい角なので円弧はとても短い"""
    pts = hollow_corners(W)
    n = len(pts)
    arcs = []
    for k in range(n):
        k_prev = k - 1
        if k_prev < 0:
            k_prev = n - 1
        k_next = k + 1
        if k_next >= n:
            k_next = 0
        rad = W['fillet']
        if k == 1:
            rad = W['fillet_rim_face']
        arcs.append(rounded_corner(pts[k_prev], pts[k], pts[k_next], rad))
    # 線をつなぐ: 角 k の円弧 → 角 k の終わりから角 k+1 の始まりまで直線
    edges = []
    for k in range(n):
        k_next = k + 1
        if k_next >= n:
            k_next = 0
        start, middle, end = arcs[k]
        next_start = arcs[k_next][0]
        v_start = cq.Vector(start[0], start[1], 0)
        v_middle = cq.Vector(middle[0], middle[1], 0)
        v_end = cq.Vector(end[0], end[1], 0)
        v_next_start = cq.Vector(next_start[0], next_start[1], 0)
        edges.append(cq.Edge.makeThreePointArc(v_start, v_middle, v_end))
        edges.append(cq.Edge.makeLine(v_end, v_next_start))
    return cq.Wire.assembleEdges(edges)


def revolve_body(W):
    """回る形(外の輪・内の円板・ハブ・外の面の円板)を作る。
    断面 = 長方形(半径 0〜外の輪の外の面、y_out〜y_glue)から空きを除いた形。これを車軸のまわりに 1 回まわす。
    断面は xy 面に描く(x が半径、y が y)ので、y 軸のまわりにまわしてから、車軸の位置 (x 0, z 12) へ動かす"""
    R = W['od'] / 2
    corners = [(0, W['y_out']), (R, W['y_out']), (R, W['y_glue']), (0, W['y_glue'])]
    outer_wire = cq.Wire.makePolygon([cq.Vector(r, y, 0) for r, y in corners], close=True)
    face = cq.Face.makeFromWires(outer_wire, [hollow_wire(W)])
    solid = cq.Solid.revolve(face, 360, cq.Vector(0, 0, 0), cq.Vector(0, 1, 0))
    return cq.Workplane().add(solid).translate((AX[0], 0, AX[1]))


def spoke_strip(W, angle):
    """1 本のスポーク(xz 面の多角形、車軸が原点、shapely)。幅は根元(半径 3)で spoke_w_hub、外の輪の内の面で spoke_w_rim、
    間はまっすぐ変わる。窓を切り抜くのに使うので、半径 0〜10 まで伸ばした台形にしておく"""
    r_a = 3.0
    r_b = W['od'] / 2 - W['rim']
    slope = (W['spoke_w_rim'] - W['spoke_w_hub']) / (r_b - r_a)      # 半径 1mm あたりの幅の変わり方
    half_0 = (W['spoke_w_hub'] - slope * r_a) / 2                    # 半径 0 の所の幅の半分
    half_10 = (W['spoke_w_hub'] + slope * (10.0 - r_a)) / 2          # 半径 10 の所の幅の半分
    c = math.cos(angle)
    s = math.sin(angle)
    pts = [(0, -half_0), (10.0, -half_10), (10.0, half_10), (0, half_0)]
    return Polygon([(u * c - v * s, u * s + v * c) for u, v in pts])


def spoke_windows(W):
    """外の面の窓(xz 面の多角形のリスト、車軸が原点、shapely)。輪(win_r0〜win_r1)からスポークを除き、角を丸める。
    丸め方: 一度 rad だけ縮めてから rad だけふくらませると、出っぱった角だけが半径 rad の円弧になる。
    内の側(半径 win_round_split_r より内)は win_round で丸めた窓、外の側は win_round_out で丸めた窓を使い、2 つをつなぐ。
    切り替える半径では窓の縁がまっすぐ(スポークの縁)なので、どちらの丸めでも同じ線になり、段はできない"""
    ring = Point(0, 0).buffer(W['win_r1'], quad_segs=64).difference(Point(0, 0).buffer(W['win_r0'], quad_segs=64))
    spokes = []
    for k in range(W['n_spoke']):
        angle = 2 * math.pi * k / W['n_spoke'] + math.radians(W['phase_deg'])
        spokes.append(spoke_strip(W, angle))
    win = ring.difference(unary_union(spokes))
    inner_disk = Point(0, 0).buffer(W['win_round_split_r'], quad_segs=64)
    out = []
    for p in win.geoms:
        round_in = p.buffer(-W['win_round'], quad_segs=32).buffer(W['win_round'], quad_segs=32)
        round_out = p.buffer(-W['win_round_out'], quad_segs=32).buffer(W['win_round_out'], quad_segs=32)
        rounded = unary_union([round_in.intersection(inner_disk), round_out.difference(inner_disk)])
        rounded = rounded.buffer(0.001).buffer(-0.001)       # つないだ所に残る細いすきま(数値の誤差)を消す
        out.append(rounded)
    return out


def inner_windows(W):
    """内の円板(71T を貼る側)の窓(xz 面の多角形のリスト、車軸が原点、shapely)。t24v11 の案(2026-12-27、ユーザー: 機体から見て内側を肉抜き)。
    外の面の窓と同じ作り方(spoke_windows)で、半径を in_win_r0〜in_win_r1 に、スポークの向きを in_phase_offset_deg だけずらす"""
    w = dict(W)
    w['win_r0'] = W['in_win_r0']
    w['win_r1'] = W['in_win_r1']
    w['phase_deg'] = W['phase_deg'] + W['in_phase_offset_deg']
    return spoke_windows(w)


def cap_bottom_round(W):
    """くぼみの底の角(半径 cap_r、y cap_y1)を埋める丸み。
    角の四角の輪(半径 cap_r - rad〜cap_r、y cap_y1 - rad〜cap_y1)から、断面が円の輪(トーラス)を引いて作る"""
    rad = W['cap_round']
    r_c = W['cap_r'] - rad          # 丸みの円の中心の半径
    y_c = W['cap_y1'] - rad         # 丸みの円の中心の y(外の面の側)
    band = ycyl(W['cap_r'], y_c, W['cap_y1']).cut(ycyl(r_c, y_c - 1, W['cap_y1'] + 1))
    torus = cq.Solid.makeTorus(r_c, rad, cq.Vector(AX[0], y_c, AX[1]), cq.Vector(0, 1, 0))
    return band.cut(cq.Workplane().add(torus))


def build_t24v10(W):
    """t24v10 のホイールを作る(右の車輪)"""
    body = revolve_body(W)
    # 外の面の窓を抜く(外の面の円板の一番厚い所 + 少し)。窓の奥は箱の中の空きなので、深く抜いても形は同じ
    y0 = W['y_out'] - 0.1
    y1 = W['y_out'] + max(W['face_t_hub'], W['face_t_rim']) + 0.05
    for p in spoke_windows(W):
        pts = [(AX[0] + u, AX[1] + v) for u, v in p.exterior.coords]
        body = body.cut(cq_arcs.prism_xz(pts, y0, y1))
    # 内の円板の窓(in_win が True のとき、t24v11 の案)。71T を貼る面から、内の円板の一番厚い所(ハブの側)+ 少しまで抜く。
    # 窓の奥は箱の中の空きなので、深く抜いても形は同じ(窓の外の端 in_win_r1 は、外の輪の角の丸みの始まりより内)
    if W.get('in_win'):
        y0_in = W['y_glue'] - W['web_t_hub'] - 0.05
        y1_in = W['y_glue'] + 0.1
        for p in inner_windows(W):
            pts = [(AX[0] + u, AX[1] + v) for u, v in p.exterior.coords]
            body = body.cut(cq_arcs.prism_xz(pts, y0_in, y1_in))
    # 71T の芯出しの段と、軸受の内輪に当たる段(角は丸めない: 71T の穴と軸受がここに当たる)
    body = body.union(ycyl(W['boss_r'], W['y_glue'], W['boss_y1']))
    body = body.union(ycyl(W['spacer_r'], W['boss_y1'], W['spacer_y1']))
    # ピンの穴(内から止まり穴)
    body = body.cut(ycyl(W['pin_r'], W['pin_y0'], W['spacer_y1'] + 0.1))
    # センターキャップのくぼみ(外から)と、その底の角の丸み
    body = body.cut(ycyl(W['cap_r'], W['y_out'] - 0.1, W['cap_y1']))
    body = body.union(cap_bottom_round(W))
    # 逃げ穴: くぼみの底からピンの穴の底まで(両側に 0.1 ずつ長くして、確実に抜ける)
    body = body.cut(ycyl(W['vent_d'] / 2, W['cap_y1'] - 0.1, W['pin_y0'] + 0.1))
    return body


# ======== t24v9 までの作り方 ========

def build_t24v9(W=W_T24V9):
    R = W['od'] / 2
    body = ycyl(R, W['y_out'], W['y_in']).cut(ycyl(R - W['rim'], W['y_out'] - 1, W['y_in'] + 1))   # 外の輪
    body = body.union(ycyl(R - W['rim'] + 0.01, W['web_y'] - W['web'], W['web_y']))                  # 円板
    if W.get('web2'):    # 2026-11-24: 外の面にも円板(厚さ web2)を付け、外の輪を両端で支える(箱の形にする)
        body = body.union(ycyl(R - W['rim'] + 0.01, W['y_out'], W['y_out'] + W['web2']))
        body = body.union(ycyl(W['hub_r'], W['y_out'], W['web_y']))
    body = body.union(ycyl(W['hub_r'], W['hub_y0'], W['web_y']))                                      # ハブ
    # 2026-12-04: 外の輪の外の端(円板のない側)を硬くする案(ユーザー「外の輪の端がたわむ」「車のホイールのようにする」)
    if W.get('lip_in'):     # 外の輪の端の内側に輪(リブ)を足す: (半径の向きの高さ, 幅)
        h, w = W['lip_in']
        body = body.union(ycyl(R - W['rim'] + 0.01, W['y_out'], W['y_out'] + w).cut(ycyl(R - W['rim'] - h, W['y_out'] - 1, W['y_out'] + w + 1)))
    if W.get('flange'):     # 外の輪の外の端に、車のホイールのリムのような縁(フランジ)を足す: (高さ, 幅)。タイヤの外の面に沿い、幅は外へ広がる
        h, w = W['flange']
        body = body.union(ycyl(R + h, W['y_out'] - w, W['y_out'] + 0.01).cut(ycyl(R - W['rim'] - 0.01, W['y_out'] - w - 1, W['y_out'] + 1)))
    if W.get('face'):       # 外の面に、スポークの円板を足す(車のホイールの顔): (厚さ, スポークの数, スポークの幅, 窓の内の半径)
        t, n_sp, sw, r0 = W['face']
        r1 = R - W['rim'] - 0.6
        body = body.union(ycyl(R - W['rim'] + 0.01, W['y_out'], W['y_out'] + t))
        body = body.union(ycyl(W['hub_r'], W['y_out'], W['hub_y0'] + 0.01))       # ハブを外の面まで伸ばす
        for k in range(n_sp):
            c = 2 * math.pi * k / n_sp + math.pi / n_sp
            half = math.pi / n_sp - (sw / 2) / r0
            body = body.cut(window(r0, r1, c - half, c + half, W['y_out'] - 0.1, W['y_out'] + t + 0.01))
    body = body.union(ycyl(W['boss_r'], W['web_y'], W['boss_y1']))                                   # 71T の芯出しの段
    body = body.union(ycyl(W['spacer_r'], W['boss_y1'], W['spacer_y1']))                             # 軸受の内輪に当たる段
    # 円板の窓: スポークの幅が一定になるよう、内と外で角度を変えた扇形の近似(内の半径でスポーク幅を確保)
    n = W['holes']
    for k in range(n):
        c = 2 * math.pi * k / n + math.pi / n
        half = math.pi / n - (W['spoke_w'] / 2) / W['hole_r0']
        # 2026-11-24: t24v2 までは窓を円板の面から 0.1mm 先(71T の芯出しの段の根元)まで抜いていて、段に切り欠きができていた(t24_wheel_fem.py で
        # 応力が集まる所)。win_fix が True なら、窓は円板の厚さの中だけ抜く
        y_hi = W['web_y'] if W.get('win_fix') else W['web_y'] + 0.1
        body = body.cut(window(W['hole_r0'], W['hole_r1'], c - half, c + half, W['web_y'] - W['web'] - 0.1, y_hi))
    pr = W['pin_r'] + W['pin_clear'] / 2
    body = body.cut(ycyl(pr, W['pin_y0'], W['spacer_y1'] + 0.1))                                     # ピンの穴(内側から、止まり穴)
    c = W['chamfer']
    if c > 0:
        body = body.cut(cq.Workplane().add(cq.Solid.makeCone(pr + c, pr, c, cq.Vector(AX[0], W['spacer_y1'], AX[1]), cq.Vector(0, -1, 0))))
    return body

if __name__ == '__main__':
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    m = build()
    v = m.val().Volume(); bb = m.val().BoundingBox()
    print(f'体積 {v:.0f} mm³、樹脂(1.2 g/cm³)で {v * 1.2e-3:.3f} g')
    print('外形', [round(x, 2) for x in (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)])
    for side, part in (('R', m), ('L', m.mirror('XZ'))):
        cq.exporters.export(part, os.path.join(here, f'wheel_{side}_{VER}.step'))
        # t24v10(2026-12-05): 角の丸み(回した形のトーラスの面)が細かく割られて STL が 10MB になったので、角度の細かさを 0.05 → 0.1 に
        # (2.8MB)。面からのずれ(tolerance 0.005mm)は同じなので、形の細かさは変わらない
        cq.exporters.export(part, os.path.join(here, f'wheel_{side}_{VER}.stl'), tolerance=0.005, angularTolerance=0.1)
