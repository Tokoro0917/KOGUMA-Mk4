"""メイン基板(部品つき)とエンコーダ基板2枚を、機体の位置に並べた STEP を作る(2026-12-07)。

なぜ自分で作るか: メイン基板は KiCad 10 で保存されていて、ここ(クラウド)の KiCad 9 の kicad-cli では開けない。
そこで .kicad_pcb を直接読み、次のものを1つの STEP にまとめる。
  1. 基板の形(Edge.Cuts の線と、穴のあるパッドの穴)を厚さ 0.6mm で押し出す
  2. 部品の 3D モデル(KiCad のライブラリの STEP)を、KiCad の 3D ビューアと同じ置き方で並べる
     モデルのない部品(MP6551・HY0020・LXDC55・ブザー・スイッチなど)は、データシートの外形の箱で代わりにする
  3. 壁センサのホルダとセンサ(mechanical/sensor_holder と mechanical/vehicle/vehicle.py と同じ置き方)
  4. エンコーダ基板(KiCad 9 の形式なので kicad-cli で STEP にできる)を、右と左に1枚ずつ
座標は機体の座標(mechanical/vehicle と同じ): x 前、y 左、z 上 [mm]。基板の下面 z 13.6、上面 z 14.2。
  メイン基板: KiCad の (X, Y) → 機体 (X − 150, 100 − Y)
  エンコーダ基板(右): KiCad の (X, Y) → 機体 x = X − 100、z = 116.9 − Y。F の面が外(y −17.5)、B の面が y −16.9
  左のエンコーダ基板は、右のものを機体の真ん中(x = 0)の縦の軸のまわりに 180° 回したもの

使い方(リポジトリの一番上で):
  python3 hardware/kicad/export_main_step.py メイン基板.kicad_pcb 出力.step
  (メイン基板を省くと hardware/kicad/KOGUMA-Mk4/KOGUMA-Mk4.kicad_pcb。出力を省くと KOGUMA-Mk4_with_encoder.step)
3D モデルは https://gitlab.com/kicad/libraries/kicad-packages3D から ~/.cache/kicad3d に取ってくる(1回だけ)。
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import cadquery as cq
from shapely.geometry import LineString
from shapely.ops import polygonize, unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
MAIN_PCB = os.path.join(HERE, 'KOGUMA-Mk4', 'KOGUMA-Mk4.kicad_pcb')
ENC_PCB = os.path.join(HERE, 'KOGUMA-Mk4_Encoder', 'KOGUMA-Mk4_Encoder.kicad_pcb')
MODEL_DIR = os.path.expanduser('~/.cache/kicad3d')
MODEL_URL = 'https://gitlab.com/kicad/libraries/kicad-packages3D/-/raw/master/'

PCB_T_MM = 0.6          # 基板の厚さ
PCB_BOTTOM_Z_MM = 13.6  # 基板の下面の高さ(機体の座標)
ORIGIN_X = 150.0        # KiCad の X から 150 を引くと機体の x
ORIGIN_Y = 100.0        # 100 から KiCad の Y を引くと機体の y

# 小さい部品は入れない: 上から見た部品の長い方の辺がこれより短いもの(0402・0603・0805 の R・C・LED、SOD-323、SOT-23 など)。
# 0 にすると全部入れる(2026-12-07、ユーザー「細かすぎる、大き目のパーツのみでいい」)
MIN_PART_MM = 3.0

# 色(赤, 緑, 青)。0〜1
COLOR_BOARD = (0.10, 0.35, 0.15)
COLOR_BLACK = (0.12, 0.12, 0.12)
COLOR_METAL = (0.75, 0.75, 0.78)
COLOR_HOLDER = (0.10, 0.10, 0.10)
COLOR_SENSOR = (0.85, 0.20, 0.20)

# 3D モデルのない部品の代わりの箱: フットプリントの名前 → (x の幅, y の幅, 高さ, 色)。
# 箱の真ん中はコートヤード(部品の外の枠)の真ん中に置く。寸法はデータシート(docs/reference/datasheets/)
FALLBACK_BOX = {
    'MPS_QFN-14_2.5x3mm': (2.5, 3.0, 1.0, COLOR_BLACK),                   # MP6551(最大 1.00mm)
    'Resonator_Murata_CSTNE-3Pin_3.2x1.3mm': (3.2, 1.3, 1.0, COLOR_METAL),  # CSTNE(0.90 ± 0.10mm)
    'FDK_HY0020': (10.0, 3.5, 1.0, COLOR_METAL),                          # HY0020(3.5 × 10 × 1mm)
    'LXDC55FAAA-203': (5.7, 5.0, 2.1, COLOR_BLACK),                       # LXDC55(5.7 × 5.0、最大 2.1mm)
    'Buzzer_PUI_SMT-0540': (5.0, 5.0, 2.0, COLOR_BLACK),                  # SMT-0540(5 × 5 × 2mm)
    'SW_Slide_SPDT_Alps_SSSS8': (6.7, 2.6, 1.4, COLOR_METAL),             # SSSS8(高さ 1.4mm)
    'SW_Push_Jianfu_TVAF06': (3.0, 3.9, 2.0, COLOR_METAL),                # TS-1088(3.0 × 3.9 × 2.0mm)
    'QFN-68-1EP_8x8mm_P0.4mm_EP6.4x6.4mm': (8.0, 8.0, 1.0, COLOR_BLACK),  # STM32H562(VFQFPN68、最大 1.00mm)。ライブラリにモデルがない
    'Texas_RUK0020B_WQFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm': (3.0, 3.0, 0.8, COLOR_BLACK),  # ライブラリにモデルがない
}


# ---------------- .kicad_pcb を読む ----------------

def parse_sexpr(text):
    """KiCad のファイル(S 式: かっこの入れ子)を、入れ子のリストにする。文字列は "" をはずした str"""
    tokens = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', text)
    stack = [[]]
    for token in tokens:
        if token == '(':
            stack.append([])
        elif token == ')':
            done = stack.pop()
            stack[-1].append(done)
        elif token.startswith('"'):
            stack[-1].append(token[1:-1])
        else:
            stack[-1].append(token)
    return stack[0][0]


def children(node, key):
    """node の中で、先頭が key のリストをすべて返す"""
    found = []
    for item in node:
        if isinstance(item, list) and len(item) > 0 and item[0] == key:
            found.append(item)
    return found


def child(node, key):
    """node の中で、先頭が key の最初のリスト(なければ None)"""
    found = children(node, key)
    if len(found) == 0:
        return None
    return found[0]


def xy_of(node, key):
    """(key x y) の x, y を float で返す"""
    item = child(node, key)
    return float(item[1]), float(item[2])


def layer_of(node):
    item = child(node, 'layer')
    if item is None:
        return ''
    return item[1]


# ---------------- 座標 ----------------

def footprint_to_board(local_x, local_y, fp_x, fp_y, fp_angle_deg):
    """フットプリントの中の座標を、基板(KiCad)の座標にする。
    KiCad の Y は下向きで、角度は画面の上で左回りなので、回し方は次の式になる"""
    a = math.radians(fp_angle_deg)
    board_x = fp_x + local_x * math.cos(a) + local_y * math.sin(a)
    board_y = fp_y - local_x * math.sin(a) + local_y * math.cos(a)
    return board_x, board_y


def kicad_to_vehicle(board_x, board_y):
    """KiCad の (X, Y) → 機体の (x, y)"""
    return board_x - ORIGIN_X, ORIGIN_Y - board_y


# ---------------- 基板の形 ----------------

def arc_points(start, mid, end, step_deg=5.0):
    """3点(始め・中・終わり)を通る円弧を、折れ線の点にする"""
    (x1, y1), (x2, y2), (x3, y3) = start, mid, end
    d = 2.0 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    cx = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / d
    cy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / d
    radius = math.hypot(x1 - cx, y1 - cy)
    a1 = math.atan2(y1 - cy, x1 - cx)
    a2 = math.atan2(y2 - cy, x2 - cx)
    a3 = math.atan2(y3 - cy, x3 - cx)
    # 始め → 中 → 終わりの順に回る向きを決める(左回りで中を通るか)
    sweep = a3 - a1
    while sweep <= 0:
        sweep += 2 * math.pi
    to_mid = a2 - a1
    while to_mid <= 0:
        to_mid += 2 * math.pi
    if to_mid > sweep:
        sweep = sweep - 2 * math.pi
    count = max(2, int(abs(math.degrees(sweep)) / step_deg) + 1)
    points = [start]
    for i in range(1, count):
        a = a1 + sweep * i / count
        points.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    points.append(end)
    return points


def circle_points(center, radius, count=72):
    points = []
    for i in range(count):
        a = 2 * math.pi * i / count
        points.append((center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)))
    points.append(points[0])
    return points


def edge_shape_lines(item, to_board):
    """Edge.Cuts の図形1つを、折れ線(点のリスト)のリストにする。to_board は座標を基板の座標にする関数"""
    kind = item[0]
    lines = []
    if kind in ('gr_line', 'fp_line'):
        lines.append([xy_of(item, 'start'), xy_of(item, 'end')])
    elif kind in ('gr_arc', 'fp_arc'):
        lines.append(arc_points(xy_of(item, 'start'), xy_of(item, 'mid'), xy_of(item, 'end')))
    elif kind in ('gr_circle', 'fp_circle'):
        center = xy_of(item, 'center')
        end = xy_of(item, 'end')
        lines.append(circle_points(center, math.hypot(end[0] - center[0], end[1] - center[1])))
    elif kind in ('gr_rect', 'fp_rect'):
        (x1, y1), (x2, y2) = xy_of(item, 'start'), xy_of(item, 'end')
        lines.append([(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)])
    elif kind in ('gr_poly', 'fp_poly'):
        points = []
        for xy in children(child(item, 'pts'), 'xy'):
            points.append((float(xy[1]), float(xy[2])))
        points.append(points[0])
        lines.append(points)
    converted = []
    for line in lines:
        new_line = []
        for x, y in line:
            bx, by = to_board(x, y)
            vx, vy = kicad_to_vehicle(bx, by)
            new_line.append((round(vx, 4), round(vy, 4)))   # 端の点がぴったり合うように丸める
        converted.append(new_line)
    return converted


def footprint_place(fp):
    """フットプリントの (X, Y, 角度)"""
    at = child(fp, 'at')
    angle = 0.0
    if len(at) > 3:
        angle = float(at[3])
    return float(at[1]), float(at[2]), angle


def board_outline(pcb):
    """Edge.Cuts の線を全部集め、つないで基板の形(shapely の Polygon、機体の座標)にする"""
    lines = []
    same = lambda x, y: (x, y)   # 基板の図形はそのまま基板の座標
    for kind in ('gr_line', 'gr_arc', 'gr_circle', 'gr_rect', 'gr_poly'):
        for item in children(pcb, kind):
            if layer_of(item) == 'Edge.Cuts':
                lines += edge_shape_lines(item, same)
    for fp in children(pcb, 'footprint'):
        fp_x, fp_y, fp_angle = footprint_place(fp)
        to_board = lambda x, y, fx=fp_x, fy=fp_y, fa=fp_angle: footprint_to_board(x, y, fx, fy, fa)
        for kind in ('fp_line', 'fp_arc', 'fp_circle', 'fp_rect', 'fp_poly'):
            for item in children(fp, kind):
                if layer_of(item) == 'Edge.Cuts':
                    lines += edge_shape_lines(item, to_board)
    merged = unary_union([LineString(line) for line in lines])   # 交わる所で線を切る
    faces = sorted(polygonize(merged), key=lambda p: p.area, reverse=True)
    board = faces[0]
    for face in faces[1:]:
        if board.contains(face.representative_point()):
            board = board.difference(face)       # 外の形の中の閉じた線は穴
    print(f'基板の形: 線 {len(lines)} 本、面積 {board.area:.1f} mm²')
    return board


def drill_holes(pcb):
    """穴のあるパッド(ねじの穴、センサの足など)の穴を、機体の座標の (x, y, 直径) のリストで返す"""
    holes = []
    for fp in children(pcb, 'footprint'):
        fp_x, fp_y, fp_angle = footprint_place(fp)
        for pad in children(fp, 'pad'):
            drill = child(pad, 'drill')
            if drill is None or len(drill) < 2:
                continue
            if drill[1] == 'oval':
                diameter = min(float(drill[2]), float(drill[3]))   # 長穴は短い方の直径の丸で代わりにする
            else:
                diameter = float(drill[1])
            pad_x, pad_y = xy_of(pad, 'at')
            bx, by = footprint_to_board(pad_x, pad_y, fp_x, fp_y, fp_angle)
            vx, vy = kicad_to_vehicle(bx, by)
            holes.append((vx, vy, diameter))
    return holes


ARC_TOL_MM = 0.003      # 点が円からこれ以内なら、同じ円弧の上とみなす
ARC_MAX_R_MM = 100.0    # これより大きい円は、まっすぐな線とみなす(円弧にしない)


def circle_through(p1, p2, p3):
    """3点を通る円の (中心 x, 中心 y, 半径)。3点が一直線なら None"""
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3
    d = 2.0 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return None
    cx = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / d
    cy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / d
    return cx, cy, math.hypot(x1 - cx, y1 - cy)


def on_one_arc(points):
    """点の並び(4つ以上)が1つの円弧の上にあれば、その円 (中心 x, 中心 y, 半径) を返す。なければ None"""
    if len(points) < 4:
        return None
    circle = circle_through(points[0], points[len(points) // 2], points[-1])
    if circle is None:
        return None
    cx, cy, radius = circle
    if radius > ARC_MAX_R_MM:
        return None
    for x, y in points:
        if abs(math.hypot(x - cx, y - cy) - radius) > ARC_TOL_MM:
            return None
    return circle


def ring_to_wire(coords):
    """基板の形の輪(短い直線の並び)を、cadquery の線(Wire)にする。
    基板のファイルの外形は、DXF から作った短い直線(0.1〜0.3mm)の並びなので、そのままだと円がギザギザになる。
    同じ円の上に乗る点の並びを探し、本当の円弧に置き換える"""
    points = list(coords)[:-1]            # 最後の点は最初の点と同じ
    # 輪全体が1つの円(ファンの穴など)なら、円そのもの
    whole = on_one_arc(points + [points[0]])
    if whole is not None:
        cx, cy, radius = whole
        return cq.Wire.assembleEdges([cq.Edge.makeCircle(radius, cq.Vector(cx, cy, 0))])
    # 一番長い直線の始めから回り始める(円弧の途中から始めないように)
    longest = 0
    longest_length = 0.0
    for i in range(len(points)):
        a = points[i]
        b = points[(i + 1) % len(points)]
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length > longest_length:
            longest = i
            longest_length = length
    points = points[longest + 1:] + points[:longest + 1]
    points.append(points[0])
    edges = []
    i = 0
    while i < len(points) - 1:
        # i から、できるだけ先まで同じ円弧に乗るかを調べる
        end = i
        j = i + 3
        while j < len(points) and on_one_arc(points[i:j + 1]) is not None:
            end = j
            j += 1
        start_v = cq.Vector(points[i][0], points[i][1], 0)
        if end > i:
            mid = points[(i + end) // 2]
            end_v = cq.Vector(points[end][0], points[end][1], 0)
            edges.append(cq.Edge.makeThreePointArc(start_v, cq.Vector(mid[0], mid[1], 0), end_v))
            i = end
        else:
            next_v = cq.Vector(points[i + 1][0], points[i + 1][1], 0)
            edges.append(cq.Edge.makeLine(start_v, next_v))
            i += 1
    return cq.Wire.assembleEdges(edges)


def polygon_to_solid(polygon, z0, height):
    """shapely の Polygon(穴つき)を、z0 から height だけ押し出した立体にする(円弧は本当の円弧)"""
    outer = ring_to_wire(polygon.exterior.coords)
    inners = []
    for ring in polygon.interiors:
        inners.append(ring_to_wire(ring.coords))
    face = cq.Face.makeFromWires(outer, inners)
    print(f'  輪 {1 + len(inners)} 個 → 線 {len(outer.Edges()) + sum(len(w.Edges()) for w in inners)} 本')
    return cq.Solid.extrudeLinear(face, cq.Vector(0, 0, height)).translate(cq.Vector(0, 0, z0))


def board_solid(pcb):
    board = board_outline(pcb)
    polygons = [board]
    if board.geom_type == 'MultiPolygon':
        polygons = list(board.geoms)
    solid = None
    for polygon in polygons:
        part = polygon_to_solid(polygon, PCB_BOTTOM_Z_MM, PCB_T_MM)
        if solid is None:
            solid = part
        else:
            solid = solid.fuse(part)
    # 穴は本当の円柱で抜く
    holes = drill_holes(pcb)
    cylinders = []
    for x, y, diameter in holes:
        cylinders.append(cq.Solid.makeCylinder(diameter / 2, PCB_T_MM + 0.2, cq.Vector(x, y, PCB_BOTTOM_Z_MM - 0.1)))
    solid = solid.cut(cq.Compound.makeCompound(cylinders))
    print(f'穴 {len(holes)} 個')
    return solid


# ---------------- 部品の 3D モデル ----------------

def model_file(model_path):
    """フットプリントのモデルのパス(${KICAD10_3DMODEL_DIR}/…)を、手元のファイルにする。なければ取ってくる"""
    relative = re.sub(r'^\$\{[A-Z0-9_]+\}/', '', model_path)
    relative = re.sub(r'\.wrl$', '.step', relative)
    local = os.path.join(MODEL_DIR, relative)
    if os.path.exists(local) and os.path.getsize(local) > 0:
        return local
    os.makedirs(os.path.dirname(local), exist_ok=True)
    try:
        with urllib.request.urlopen(MODEL_URL + relative, timeout=60) as response:
            data = response.read()
    except Exception:
        return None     # ライブラリにない
    with open(local, 'wb') as f:
        f.write(data)
    return local


MODEL_CACHE = {}


def read_colored_step(path):
    """STEP を、面ごとの色つきで読む。KiCad の部品のモデルは1つの立体で、色は面ごとに付いている
    (cq.Assembly.importStep は「組立」の STEP しか読めないので、OCP の XCAF で読む)。
    返すのは (形, [(面, 色), …])"""
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
    from OCP.TDF import TDF_LabelSequence
    from OCP.Quantity import Quantity_Color
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    doc = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    reader = STEPCAFControl_Reader()
    reader.SetColorMode(True)
    reader.ReadFile(path)
    reader.Transfer(doc)
    shape_tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    color_tool = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    labels = TDF_LabelSequence()
    shape_tool.GetFreeShapes(labels)
    # ファイルの中の形を全部1つにまとめる
    compound = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(compound)
    for i in range(1, labels.Length() + 1):
        builder.Add(compound, shape_tool.GetShape_s(labels.Value(i)))
    # 面を1つずつ見て、色があれば覚える
    face_colors = []
    explorer = TopExp_Explorer(compound, TopAbs_FACE)
    while explorer.More():
        face = explorer.Current()
        color = Quantity_Color()
        if color_tool.GetColor(face, XCAFDoc_ColorType.XCAFDoc_ColorSurf, color):
            face_colors.append((cq.Face(face), cq.Color(color.Red(), color.Green(), color.Blue())))
        explorer.Next()
    return cq.Shape.cast(compound), face_colors


def load_model(path):
    """STEP のモデルを、面の色つきの Assembly にする(同じモデルは1回だけ読む)"""
    if path not in MODEL_CACHE:
        shape, face_colors = read_colored_step(path)
        model = cq.Assembly(shape, name=os.path.splitext(os.path.basename(path))[0], color=cq.Color(*COLOR_BLACK))
        for face, color in face_colors:
            model.addSubshape(face, color=color)
        MODEL_CACHE[path] = model
    return MODEL_CACHE[path]


def model_size_mm(path):
    """モデルを上から見たときの、長い方の辺の長さ"""
    box = load_model(path).toCompound().BoundingBox()
    return max(box.xlen, box.ylen)


def footprint_location(fp_x, fp_y, fp_angle, flipped, z):
    """KiCad の 3D ビューアと同じ部品の置き方を、機体の座標の Location にする。
    KiCad: 位置 (X, −Y, 面の高さ) へ移す · 角度で z のまわりに回す · 裏の部品は x のまわりに 180° 回す(裏返す)
    Location の a * b は「b をしてから a」"""
    vx, vy = kicad_to_vehicle(fp_x, fp_y)
    move = cq.Location(cq.Vector(vx, vy, z))
    turn = cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), fp_angle)
    location = move * turn
    if flipped:
        location = location * cq.Location(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180)
    return location


def model_location(model):
    """フットプリントの中のモデルの位置・回転(offset・rotate)。KiCad では x、y、z の順に回してから offset だけ動かす"""
    offset = child(child(model, 'offset'), 'xyz')
    rotate = child(child(model, 'rotate'), 'xyz')
    dx, dy, dz = float(offset[1]), float(offset[2]), float(offset[3])
    rx, ry, rz = float(rotate[1]), float(rotate[2]), float(rotate[3])
    location = cq.Location(cq.Vector(dx, dy, dz))
    location = location * cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), -rz)
    location = location * cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), -ry)
    location = location * cq.Location(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -rx)
    return location


def courtyard_center(fp):
    """コートヤード(F.CrtYd・B.CrtYd)の枠の真ん中(フットプリントの中の座標)"""
    xs = []
    ys = []
    for kind in ('fp_line', 'fp_rect'):
        for item in children(fp, kind):
            if layer_of(item) in ('F.CrtYd', 'B.CrtYd'):
                for key in ('start', 'end'):
                    x, y = xy_of(item, key)
                    xs.append(x)
                    ys.append(y)
    if len(xs) == 0:
        return 0.0, 0.0
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def fallback_box(fp, size):
    """モデルのない部品の箱(フットプリントの中の座標で、基板の面から上へ)"""
    width_x, width_y, height, color = size
    cx, cy = courtyard_center(fp)
    # フットプリントの中の座標は Y が下向き。3D(モデルの座標)は y が上向きなので −cy
    box = cq.Workplane('XY').box(width_x, width_y, height, centered=(True, True, False)).translate((cx, -cy, 0)).val()
    return box, color


def add_parts(assy, pcb):
    """部品のモデル(なければ箱)を assy に足す"""
    with_model = 0
    with_box = 0
    small = 0
    nothing = []
    for fp in children(pcb, 'footprint'):
        name = fp[1].split(':')[-1]
        ref = ''
        for prop in children(fp, 'property'):
            if prop[1] == 'Reference':
                ref = prop[2]
        fp_x, fp_y, fp_angle = footprint_place(fp)
        flipped = layer_of(fp) == 'B.Cu'
        if flipped:
            z = PCB_BOTTOM_Z_MM
        else:
            z = PCB_BOTTOM_Z_MM + PCB_T_MM
        place = footprint_location(fp_x, fp_y, fp_angle, flipped, z)
        placed = False
        for model in children(fp, 'model'):
            if child(model, 'hide') is not None:
                continue
            path = model_file(model[1])
            if path is None:
                continue
            placed = True
            if model_size_mm(path) < MIN_PART_MM:
                small += 1
                continue
            assy.add(load_model(path), loc=place * model_location(model), name=f'{ref}_{name}')
            with_model += 1
        if placed:
            continue
        model_name = ''
        if len(children(fp, 'model')) > 0:
            model_name = os.path.splitext(os.path.basename(children(fp, 'model')[0][1]))[0]
        size = FALLBACK_BOX.get(name)
        if size is None:
            size = FALLBACK_BOX.get(model_name)
        if size is None:
            nothing.append(f'{ref}({name})')
            continue
        if max(size[0], size[1]) < MIN_PART_MM:
            small += 1
            continue
        box, color = fallback_box(fp, size)
        assy.add(box, loc=place, name=f'{ref}_{name}_box', color=cq.Color(*color))
        with_box += 1
    print(f'部品: モデル {with_model} 個、箱 {with_box} 個、小さいので外した {small} 個、形なし {len(nothing)} 個: {" ".join(nothing)}')


# ---------------- 壁センサ ----------------

def wall_sensor_places(pcb):
    """壁センサのホルダの位置と向き。フットプリント WallSensor_Holder_Emitter の原点がホルダの前の面の真ん中、
    角度が光の向き(機体の x から左回り)。返すのは {名前: ((x, y), 角度)}(機体の座標)"""
    places = {}
    for fp in children(pcb, 'footprint'):
        if not fp[1].endswith('WallSensor_Holder_Emitter'):
            continue
        ref = ''
        for prop in children(fp, 'property'):
            if prop[1] == 'Reference':
                ref = prop[2]
        fp_x, fp_y, fp_angle = footprint_place(fp)
        places[ref] = (kicad_to_vehicle(fp_x, fp_y), fp_angle)
    return places


def add_wall_sensors(assy, pcb):
    """壁センサのホルダとセンサ(φ3)を、mechanical/vehicle/vehicle.py と同じ置き方で足す(基板の裏に、さかさまに付ける)。
    位置は基板のフットプリントから取る(2026-12-07 の基板では、前の2本が pcb_shape.SENS より 3.8mm 前にある)"""
    sys.path.insert(0, os.path.join(REPO, 'mechanical', 'sensor_holder'))
    import sensor_holder as sh
    for name, ((sensor_x, sensor_y), angle_deg) in wall_sensor_places(pcb).items():
        def place(work, sx=sensor_x, sy=sensor_y, ang=angle_deg):
            # 光の向きの軸で 180° 回して基板の下面に、向きを回して、位置へ
            return work.rotate((0, 0, 0), (0, 1, 0), 180).rotate((0, 0, 0), (0, 0, 1), ang - 90).translate((sx, sy, PCB_BOTTOM_Z_MM))
        assy.add(place(sh.holder()).val(), name=f'sensor_holder_{name}', color=cq.Color(*COLOR_HOLDER))
        for kind, z in (('emit', sh.P['z_emit']), ('recv', sh.P['z_recv'])):
            body = cq.Workplane('XZ').circle(1.5).extrude(-(sh.P['d'] + 0.5)).translate((0, -sh.P['d'], z))   # T-1(φ3)。前の面から 0.5mm 出る
            assy.add(place(body).val(), name=f'sensor_{name}_{kind}', color=cq.Color(*COLOR_SENSOR))


# ---------------- エンコーダ基板 ----------------

def encoder_step():
    """エンコーダ基板を kicad-cli(KiCad 9)で STEP にし、色つきで読む。
    リポジトリのファイルを KiCad が保存し直さないように、コピーにかける"""
    # 大きい部品だけを入れる(kicad-cli の --component-filter に部品の番号を並べる)
    big_refs = []
    for fp in children(parse_sexpr(open(ENC_PCB).read()), 'footprint'):
        ref = ''
        for prop in children(fp, 'property'):
            if prop[1] == 'Reference':
                ref = prop[2]
        for model in children(fp, 'model'):
            path = model_file(model[1])     # モデルを先に取ってくる
            if path is not None and model_size_mm(path) >= MIN_PART_MM:
                big_refs.append(ref)
    print(f'エンコーダ基板の部品: {" ".join(big_refs)}')
    work = tempfile.mkdtemp()
    copy = os.path.join(work, 'encoder.kicad_pcb')
    shutil.copy(ENC_PCB, copy)
    out = os.path.join(work, 'encoder.step')
    env = dict(os.environ, KICAD9_3DMODEL_DIR=MODEL_DIR, KICAD10_3DMODEL_DIR=MODEL_DIR)
    command = ['kicad-cli', 'pcb', 'export', 'step', '--user-origin', '0x0mm', '--subst-models', '-f', '-o', out]
    if len(big_refs) > 0:
        command += ['--component-filter', ','.join(big_refs)]
    else:
        command += ['--no-components']
    subprocess.run(command + [copy], env=env, check=True, capture_output=True)
    return cq.Assembly.importStep(out)


def add_encoders(assy):
    """エンコーダ基板を右と左に置く。
    kicad-cli の STEP(原点 0,0)では、KiCad の (X, Y) → (X, −Y)、基板の B の面が z 0、F の面が z 0.6。
    右: 機体 = (Xs − 100, −16.9 − Zs, 116.9 + Ys)。これは x の軸のまわりに +90° 回して、(−100, −16.9, 116.9) 動かすのと同じ
    左: 右を z の軸のまわりに 180° 回す"""
    encoder = encoder_step()
    right = cq.Location(cq.Vector(-100.0, -16.9, 116.9)) * cq.Location(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 90)
    left = cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 180) * right
    assy.add(encoder, loc=right, name='encoder_R')
    assy.add(encoder, loc=left, name='encoder_L')


def main():
    pcb_path = MAIN_PCB
    out_path = 'KOGUMA-Mk4_with_encoder.step'
    if len(sys.argv) > 1:
        pcb_path = sys.argv[1]
    if len(sys.argv) > 2:
        out_path = sys.argv[2]
    pcb = parse_sexpr(open(pcb_path, encoding='utf-8').read())
    assy = cq.Assembly(name='KOGUMA-Mk4')
    assy.add(board_solid(pcb), name='main_board', color=cq.Color(*COLOR_BOARD))
    add_parts(assy, pcb)
    add_wall_sensors(assy, pcb)
    add_encoders(assy)
    assy.export(out_path)
    print(f'書いた: {out_path}({os.path.getsize(out_path) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
