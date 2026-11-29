"""充電器(KOGUMA-Mk4_Charger)の基板に線を引くスクリプト(2026-11-29)

gen_charger_pcb.py で部品を置いた基板を読み、
1. GND: IC の裏のパッドにビア、ほかの GND のパッドはそばにビアを打ち、表と裏の全面の GND のベタへつなぐ
2. GND 以外のネット: 0.05mm の格子の上で道を探して(A*)、線とビアを置く。見つけた道は、まっすぐ・45° の線に
   ならし直し(ジグザグを消す)、線の端はパッドの真ん中にする
3. シャントの熱を広げるベタ(PNP のコレクタ、逃がす抵抗のまわり)を足す
4. ベタを塗り、保存して DRC を走らせる

道の探し方(A*):
- 基板を 0.05mm の升目に分け、升目ごとに「どのネットの銅があるか」を覚える(表と裏の 2 枚)
- 線を引くネットから見て「ほかのネットの銅」から (線の幅の半分 + 間 0.2mm + 余裕 0.025mm) より近い升目は通れない
- いまのネットの銅(つないだパッド・引いた線)から、まだつないでいないパッドまで、いちばん安い道を探す。
  縦横は 1、斜めは 1.41、裏の面は 1.5 倍(裏はなるべく GND のベタのままにしたい)、ビアは 20
- ビアはどのパッドにも重ねない(はんだが穴に吸われないように)。IC の下にはビアも裏の線も置かない

走らせ方(リポジトリの一番上で。gen_charger_pcb.py のあとに):
  /usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/route_charger_pcb.py
注意: 走らせると KOGUMA-Mk4_Charger.kicad_pcb の線・ビア・ベタを作り直す(gen_charger_pcb.py から始め直す)。
作者が KiCad で手を入れたら、このスクリプトは走らせない。
"""
import heapq
import math
import os
import sys

import numpy
import pcbnew
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_charger_pcb as placer  # noqa: E402  部品を置くスクリプト(基板の大きさ・部品の位置・プロジェクト・DRC)

GRID = 0.05            # 升目の大きさ(mm)
CLEARANCE = 0.2        # 銅と銅の間(mm)。ネットクラスと同じ
MARGIN = 0.025         # 升目で丸めるぶんの余裕(mm)。銅は「中心が銅の中の升目」で書くので、本当の縁は升目の半分まで外にある
EDGE_CLEARANCE = 0.3   # 基板の縁から銅まで(mm)
HOLE_CLEARANCE = 0.3   # 穴(取り付けの穴・USB-C の位置決めの穴)から銅まで(mm)
WIDTH_SIGNAL = 0.25    # ふつうの線の幅(mm)
WIDTH_POWER = 0.5      # Power のネットの線の幅(mm)。通れないときは 0.25 で引き直す
WIDTH_GND = 0.3        # GND のパッドからビアまでの線の幅(mm)
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
COST_DIAGONAL = 1.414  # 斜めに 1 升進むと √2 = 1.414 升分の長さ
COST_BACK = 1.5        # 裏の面は 1.5 倍
COST_VIA = 20.0
LAYERS = [pcbnew.F_Cu, pcbnew.B_Cu]

FREE = 0               # 何もない升目
BLOCKED = -1           # どのネットも通れない升目(穴・縁・つながないパッド)

# 裏のパッド(EP)に打つビア: {部品: [(x, y), ...]}(部品の中心からの mm)
EP_VIAS = {
    # LTC4079: 熱を裏の GND へ逃がす(約 1W)。裏のパッドの真ん中に 1 列 × 3 個(はんだのペーストの窓は左右の縦長 2 本にして、ビアから外す。gen_charger_pcb.py)、
    # IC の上と下(ピンの列の外)に 2 個ずつ
    "U100": [(0.0, -0.9), (0.0, 0.0), (0.0, 0.9),
             (-0.5, -2.3), (0.5, -2.3), (-0.5, 2.3), (0.5, 2.3)],
}
# HUSB238・BQ7718 の裏のパッドにはビアを打たない(熱はほとんどない。はんだがビアに吸われないように)。
# 表の GND のベタでつなぐ
# なるべく表で引くネット: 電池の線のヒューズの前(J2 → ヒューズ・見張りの入力)。ヒューズで守られない電池の銅なので、
# 裏の GND のベタのすぐそば(0.2mm)はなるべく通さない(裏は 6 倍の重さ。表だけに限ると J2 のまわりで交差が解けない)
TOP_PREFERRED_NETS = ["/BAT_P", "/BAT_B1", "/BAT_B2"]
COST_BACK_TOP_PREFERRED = 6.0
# 電池の線(ヒューズの前)とほかの銅の間(mm)。ふつうの 0.2mm より広く(ヒューズで守られない電池の銅なので、
# 製造の欠陥でほかのネットとつながりにくいように)。.kicad_pro のネットクラス Battery と同じ
BATTERY_CLEARANCE = 0.45

# 最初に引くネット(LTC4079 のピンのまわり)
FIRST_NETS = ["/FB", "/FBG", "/TIMER", "/PROG", "/EN", "/NTCBIAS", "/NTC", "/CHRG"]

# 裏のパッド(EP)の番号
EP_PAD = {"U100": "11", "U3": "11", "U200": "9"}
# ビアを置かない所(IC・ヒューズ・ダイオードの本体の下): {部品: 中心からの半分の大きさ(mm)}
VIA_KEEPOUT = {"U100": 1.8, "U3": 1.8, "U200": 1.6, "F2": 1.0, "F3": 1.0, "F4": 1.0, "D1": 1.0, "D202": 1.0}
# 裏の線を通さない所(LTC4079 の下。裏の GND のベタを切らないように): {部品: 中心からの半分の大きさ(mm)}
BACK_KEEPOUT = {"U100": 3.5}


def mm(value):
    """mm → KiCad の内部の単位"""
    return pcbnew.FromMM(value)


def to_mm(value):
    """KiCad の内部の単位 → mm"""
    return pcbnew.ToMM(value)


class Board:
    """基板と升目(表と裏)"""

    def __init__(self, board):
        self.board = board
        self.nx = int(round(placer.BOARD_W / GRID)) + 1
        self.ny = int(round(placer.BOARD_H / GRID)) + 1
        # owner[面][x, y] = ネットの番号(0 は何もない、-1 は通れない)
        self.owner = numpy.zeros((2, self.nx, self.ny), dtype=numpy.int32)
        # パッドのある升目(ネットによらない。ビアをパッドに重ねないために使う)
        self.pad_cells_any = numpy.zeros((self.nx, self.ny), dtype=bool)
        # ビアを置いてはいけない升目(IC の本体の下)
        self.via_keepout = numpy.zeros((self.nx, self.ny), dtype=bool)
        self.net_items = {}
        self.battery_codes = []
        # GND をもうつないだパッドの位置(stitch_ground が使う)
        self.ground_done = []
        # 通れない升目の地図の使い回し: 銅を書くたびに version を 1 つ進め、同じ version なら前に作った地図を使う
        self.version = 0
        self.map_cache = {}
        self.via_cache = {}
        for name, item in board.GetNetInfo().NetsByName().items():
            self.net_items[str(name)] = item
            if str(name) in TOP_PREFERRED_NETS:
                self.battery_codes.append(item.GetNetCode())
        self.mark_edges()

    # --- 座標の変換 ---
    def cell(self, x_mm, y_mm):
        """基板の左上からの mm → 升目の番号"""
        return int(round(x_mm / GRID)), int(round(y_mm / GRID))

    def point(self, i, j):
        """升目の番号 → KiCad の座標"""
        return pcbnew.VECTOR2I(mm(placer.ORIGIN_X + i * GRID), mm(placer.ORIGIN_Y + j * GRID))

    def cells_in_box(self, box):
        """KiCad の四角(BOX2I)の中に中心がある升目の範囲: (i0, i1, j0, j1)(i1・j1 は含まない)"""
        x0 = to_mm(box.GetX()) - placer.ORIGIN_X
        y0 = to_mm(box.GetY()) - placer.ORIGIN_Y
        x1 = x0 + to_mm(box.GetWidth())
        y1 = y0 + to_mm(box.GetHeight())
        i0 = max(0, int(math.ceil(x0 / GRID - 1e-6)))
        i1 = min(self.nx, int(math.floor(x1 / GRID + 1e-6)) + 1)
        j0 = max(0, int(math.ceil(y0 / GRID - 1e-6)))
        j1 = min(self.ny, int(math.floor(y1 / GRID + 1e-6)) + 1)
        return i0, i1, j0, j1

    def square(self, center, half):
        """部品の中心(KiCad の座標)から ±half(mm)の四角の升目の範囲: (i0, i1, j0, j1)"""
        cx = to_mm(center.x) - placer.ORIGIN_X
        cy = to_mm(center.y) - placer.ORIGIN_Y
        i0 = max(0, int(round((cx - half) / GRID)))
        i1 = min(self.nx, int(round((cx + half) / GRID)) + 1)
        j0 = max(0, int(round((cy - half) / GRID)))
        j1 = min(self.ny, int(round((cy + half) / GRID)) + 1)
        return i0, i1, j0, j1

    # --- 銅を升目に書く ---
    def mark_edges(self):
        """基板の縁から EDGE_CLEARANCE までを通れなくする"""
        margin = int(math.ceil(EDGE_CLEARANCE / GRID))
        for layer in [0, 1]:
            self.owner[layer, :margin, :] = BLOCKED
            self.owner[layer, -margin:, :] = BLOCKED
            self.owner[layer, :, :margin] = BLOCKED
            self.owner[layer, :, -margin:] = BLOCKED

    def mark_pads(self):
        """すべてのパッドを升目に書く。つながないパッド・穴だけのパッドは「通れない」"""
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                self.mark_pad(pad)

    def mark_pad(self, pad):
        """パッドを 1 つ升目に書く"""
        net = pad.GetNetCode()
        name = pad.GetNetname()
        if net == 0 or name.startswith("unconnected-"):
            net = BLOCKED
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            # 穴だけ(取り付けの穴・位置決めの穴): 穴のまわり HOLE_CLEARANCE も通れない
            box = pad.GetBoundingBox()
            box.Inflate(mm(HOLE_CLEARANCE))
            i0, i1, j0, j1 = self.cells_in_box(box)
            self.owner[:, i0:i1, j0:j1] = BLOCKED
            return
        box = pad.GetBoundingBox()
        # まわりから広く離すパッド(J2 の電池の線): 離す分だけ大きなパッドとして書く(ほかのネットが近寄れない)
        extra = to_mm(pad.GetLocalClearance()) - CLEARANCE
        if extra > 0:
            box.Inflate(mm(extra))
        i0, i1, j0, j1 = self.cells_in_box(box)
        on_copper = False
        for layer_index, layer in enumerate(LAYERS):
            if pad.IsOnLayer(layer):
                self.owner[layer_index, i0:i1, j0:j1] = net
                on_copper = True
        if on_copper:
            self.pad_cells_any[i0:i1, j0:j1] = True

    def mark_keepouts(self):
        """IC の下: ビアを置かない所と、裏の線を通さない所"""
        for fp in self.board.GetFootprints():
            ref = fp.GetReference()
            if ref in VIA_KEEPOUT:
                i0, i1, j0, j1 = self.square(fp.GetPosition(), VIA_KEEPOUT[ref])
                self.via_keepout[i0:i1, j0:j1] = True
            if ref in BACK_KEEPOUT:
                i0, i1, j0, j1 = self.square(fp.GetPosition(), BACK_KEEPOUT[ref])
                area = self.owner[1, i0:i1, j0:j1]
                area[area == FREE] = BLOCKED

    def mark_segment(self, layer_index, x0, y0, x1, y1, width, net):
        """線(中心線と幅)を升目に書く。x・y は升目の番号(小数でもよい)"""
        # 0.3 / 0.05 は小数の計算で 5.999… になるので、少し足して 6 にする
        radius = width / 2 / GRID + 1e-6
        i0 = max(0, int(min(x0, x1) - radius) - 1)
        i1 = min(self.nx, int(max(x0, x1) + radius) + 2)
        j0 = max(0, int(min(y0, y1) - radius) - 1)
        j1 = min(self.ny, int(max(y0, y1) + radius) + 2)
        # ii・jj: 線のまわりの四角の中の、すべての升目の番号(ii[a, b] = i0 + a、jj[a, b] = j0 + b)
        ii, jj = numpy.meshgrid(numpy.arange(i0, i1), numpy.arange(j0, j1), indexing="ij")
        dx = x1 - x0
        dy = y1 - y0
        length2 = dx * dx + dy * dy
        if length2 == 0:
            t = numpy.zeros(ii.shape)
        else:
            t = numpy.clip(((ii - x0) * dx + (jj - y0) * dy) / length2, 0, 1)
        # t: それぞれの升目から見て、線の上でいちばん近い点の位置(0 = 始まり、1 = 終わり)。dist: その点までの距離
        dist = numpy.hypot(ii - (x0 + t * dx), jj - (y0 + t * dy))
        # area は owner の一部を指している(numpy の「ビュー」)。area に書くと owner も書きかわる
        area = self.owner[layer_index, i0:i1, j0:j1]
        mask = (dist <= radius) & (area == FREE)
        area[mask] = net
        self.version = self.version + 1

    # --- 通れる升目 ---
    # numpy の配列の書き方(この先で使う):
    #   a & b  … 升目ごとに「a も b も True」なら True(ビットの演算ではなく、升目ごとの「かつ」)
    #   a | b  … 升目ごとに「a か b のどちらかが True」なら True(「または」)
    #   ~a     … 升目ごとに True と False を入れかえる(「でない」)
    #   ndimage.distance_transform_edt(m) … m が False の升目(ここでは「銅のある升目」)から、
    #            それぞれの升目までのいちばん近い距離(升目の数)を、全部の升目について一度に出す
    def blocked_map(self, net, width):
        """net を幅 width で引くときに、線の中心が通れない升目: [表, 裏](True が通れない)"""
        key = ("blocked", net, width, self.version)
        if key in self.map_cache:
            return self.map_cache[key]
        # 間の決まり: ふつうは CLEARANCE。電池の線(TOP_PREFERRED_NETS)とほかのネットの間は BATTERY_CLEARANCE
        clearance = CLEARANCE
        if net in self.battery_codes:
            clearance = BATTERY_CLEARANCE
        limit = (width / 2 + clearance + MARGIN) / GRID
        limit_battery = (width / 2 + BATTERY_CLEARANCE + MARGIN) / GRID
        maps = []
        for layer_index in [0, 1]:
            owner = self.owner[layer_index]
            other = (owner != FREE) & (owner != net)
            distance = ndimage.distance_transform_edt(~other)
            blocked = distance < limit
            # 電池の線からは、どのネットも BATTERY_CLEARANCE 離す
            battery = numpy.isin(owner, self.battery_codes) & (owner != net)
            if battery.any():
                distance_battery = ndimage.distance_transform_edt(~battery)
                blocked = blocked | (distance_battery < limit_battery)
            maps.append(blocked)
        self.map_cache = {key: maps}
        return maps

    def via_ok_map(self, net):
        """net のビアを置ける升目(True が置ける)。ほかのネットの銅から離し、どのパッドにも重ねない"""
        key = ("via", net, self.version)
        if key in self.via_cache:
            return self.via_cache[key]
        clearance = CLEARANCE
        if net in self.battery_codes:
            clearance = BATTERY_CLEARANCE
        limit = (VIA_DIAMETER / 2 + clearance + MARGIN) / GRID
        limit_battery = (VIA_DIAMETER / 2 + BATTERY_CLEARANCE + MARGIN) / GRID
        ok = numpy.ones((self.nx, self.ny), dtype=bool)
        for layer_index in [0, 1]:
            owner = self.owner[layer_index]
            other = (owner != FREE) & (owner != net)
            distance = ndimage.distance_transform_edt(~other)
            ok &= distance >= limit
            # 電池の線からは BATTERY_CLEARANCE 離す
            battery = numpy.isin(owner, self.battery_codes) & (owner != net)
            if battery.any():
                ok &= ndimage.distance_transform_edt(~battery) >= limit_battery
        pad_distance = ndimage.distance_transform_edt(~self.pad_cells_any)
        ok &= pad_distance >= limit
        ok &= ~self.via_keepout
        self.via_cache = {key: ok}
        return ok


# ---------------------------------------------------------------------------
# 道を探す(A*)
# ---------------------------------------------------------------------------

STEPS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
         (1, 1, COST_DIAGONAL), (1, -1, COST_DIAGONAL), (-1, 1, COST_DIAGONAL), (-1, -1, COST_DIAGONAL)]


def find_path(grid, net, width, sources, goals, goal_center, layers_allowed=(0, 1), back_cost=COST_BACK):
    """sources(升目の一覧)から goals(升目の集合)までのいちばん安い道を探す(A*)。
    見つかれば ([(面, i, j), ...], 通れない升目の地図) を、なければ (None, 地図) を返す"""
    blocked = grid.blocked_map(net, width)
    via_ok = grid.via_ok_map(net)
    best = numpy.full((2, grid.nx, grid.ny), numpy.inf, dtype=numpy.float64)
    came = {}
    heap = []
    gx, gy = goal_center

    def guess(i, j):
        """残りの道の見積もり(斜めも使う最短の長さ)"""
        dx = abs(i - gx)
        dy = abs(j - gy)
        return max(dx, dy) + (COST_DIAGONAL - 1) * min(dx, dy)

    for layer, i, j in sources:
        if layer not in layers_allowed or blocked[layer][i, j]:
            continue
        best[layer, i, j] = 0
        heapq.heappush(heap, (guess(i, j), 0.0, layer, i, j))
    while heap:
        _, cost, layer, i, j = heapq.heappop(heap)
        if cost > best[layer, i, j]:
            continue
        if (layer, i, j) in goals:
            path = [(layer, i, j)]
            while (layer, i, j) in came:
                layer, i, j = came[(layer, i, j)]
                path.append((layer, i, j))
            path.reverse()
            return path, blocked
        factor = 1.0
        if layer == 1:
            factor = back_cost
        for di, dj, step_cost in STEPS:
            ni = i + di
            nj = j + dj
            if ni < 0 or nj < 0 or ni >= grid.nx or nj >= grid.ny:
                continue
            if blocked[layer][ni, nj]:
                continue
            # 斜めに進むときは、角の 2 つの升目も通れること(角をかすめないように)
            if di != 0 and dj != 0:
                if blocked[layer][i + di, j] or blocked[layer][i, j + dj]:
                    continue
            new_cost = cost + step_cost * factor
            if new_cost < best[layer, ni, nj]:
                best[layer, ni, nj] = new_cost
                came[(layer, ni, nj)] = (layer, i, j)
                heapq.heappush(heap, (new_cost + guess(ni, nj), new_cost, layer, ni, nj))
        # ビアで面を変える
        other = 1 - layer
        if other in layers_allowed and via_ok[i, j] and not blocked[other][i, j]:
            new_cost = cost + COST_VIA
            if new_cost < best[other, i, j]:
                best[other, i, j] = new_cost
                came[(other, i, j)] = (layer, i, j)
                heapq.heappush(heap, (new_cost + guess(i, j), new_cost, other, i, j))
    return None, blocked


# ---------------------------------------------------------------------------
# 道をならす(ジグザグを消す)
# ---------------------------------------------------------------------------

def sign(value):
    """value の向き: 正なら 1、負なら −1、0 なら 0"""
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def straight_free(blocked_layer, a, b):
    """a から b へ、縦・横・45° の 1 本の線で、通れない升目を通らずに行けるか"""
    i0, j0 = a
    i1, j1 = b
    dx = i1 - i0
    dy = j1 - j0
    if dx != 0 and dy != 0 and abs(dx) != abs(dy):
        return False
    steps = max(abs(dx), abs(dy))
    if steps == 0:
        return True
    si = sign(dx)
    sj = sign(dy)
    i = i0
    j = j0
    for _ in range(steps):
        if si != 0 and sj != 0:
            if blocked_layer[i + si, j] or blocked_layer[i, j + sj]:
                return False
        i = i + si
        j = j + sj
        if blocked_layer[i, j]:
            return False
    return True


def two_segment_corner(blocked_layer, a, b):
    """a から b へ、45° の線と縦か横の線の 2 本で行けるなら、曲がる所を返す。行けなければ None"""
    i0, j0 = a
    i1, j1 = b
    dx = i1 - i0
    dy = j1 - j0
    si = sign(dx)
    sj = sign(dy)
    diagonal = min(abs(dx), abs(dy))
    corners = [(i0 + si * diagonal, j0 + sj * diagonal), (i1 - si * diagonal, j1 - sj * diagonal)]
    for corner in corners:
        if straight_free(blocked_layer, a, corner) and straight_free(blocked_layer, corner, b):
            return corner
    return None


def smooth_run(blocked_layer, cells):
    """同じ面の升目の並びを、できるだけ長い縦・横・45° の線でつなぎ直す。曲がる所の一覧を返す"""
    window = 400
    corners = [cells[0]]
    index = 0
    last = len(cells) - 1
    while index < last:
        moved = False
        for target in range(min(last, index + window), index, -1):
            a = cells[index]
            b = cells[target]
            if straight_free(blocked_layer, a, b):
                corners.append(b)
                index = target
                moved = True
                break
            corner = two_segment_corner(blocked_layer, a, b)
            if corner is not None:
                if corner != a and corner != b:
                    corners.append(corner)
                corners.append(b)
                index = target
                moved = True
                break
        if not moved:
            index = index + 1
            corners.append(cells[index])
    return corners


# ---------------------------------------------------------------------------
# 線とビアを置く
# ---------------------------------------------------------------------------

def add_track(grid, layer, start, end, width, net_name):
    """線を 1 本置き、升目にも書く。start・end は升目の番号(小数でもよい)"""
    net_item = grid.net_items[net_name]
    if start == end:
        return
    track = pcbnew.PCB_TRACK(grid.board)
    track.SetStart(grid.point(start[0], start[1]))
    track.SetEnd(grid.point(end[0], end[1]))
    track.SetWidth(mm(width))
    track.SetLayer(LAYERS[layer])
    track.SetNet(net_item)
    grid.board.Add(track)
    grid.mark_segment(layer, start[0], start[1], end[0], end[1], width, net_item.GetNetCode())


def add_via(grid, i, j, net_name):
    """(i, j) にビアを置き、升目にも書く"""
    net_item = grid.net_items[net_name]
    via = pcbnew.PCB_VIA(grid.board)
    via.SetPosition(grid.point(i, j))
    via.SetWidth(mm(VIA_DIAMETER))
    via.SetDrill(mm(VIA_DRILL))
    via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    via.SetNet(net_item)
    grid.board.Add(via)
    for layer in [0, 1]:
        grid.mark_segment(layer, i, j, i, j, VIA_DIAMETER, net_item.GetNetCode())


def pad_center_cell(grid, pad):
    """パッドの中心(升目の番号。小数)"""
    pos = pad.GetPosition()
    return ((to_mm(pos.x) - placer.ORIGIN_X) / GRID, (to_mm(pos.y) - placer.ORIGIN_Y) / GRID)


def pad_containing(grid, pads, layer, cell, width):
    """cell を含み、幅 width の線が中に収まるパッドを pads から探す。なければ None"""
    for pad in pads:
        if not pad.IsOnLayer(LAYERS[layer]):
            continue
        i0, i1, j0, j1 = grid.cells_in_box(pad.GetBoundingBox())
        if i0 <= cell[0] < i1 and j0 <= cell[1] < j1:
            box = pad.GetBoundingBox()
            if min(to_mm(box.GetWidth()), to_mm(box.GetHeight())) >= width:
                return pad
    return None


def place_path(grid, path, net_name, width, blocked, pads):
    """道をならして線とビアにし、基板に足す。線の端がパッドの中ならパッドの真ん中まで延ばす"""
    runs = [[path[0]]]
    for node in path[1:]:
        if node[0] != runs[-1][-1][0]:
            runs.append([node])
        else:
            runs[-1].append(node)
    for run_index, run in enumerate(runs):
        layer = run[0][0]
        cells = [(node[1], node[2]) for node in run]
        corners = smooth_run(blocked[layer], cells)
        points = [(float(c[0]), float(c[1])) for c in corners]
        # 道の最初と最後がパッドの中なら、パッドの真ん中から出る・入るようにする
        if run_index == 0:
            pad = pad_containing(grid, pads, layer, cells[0], width)
            if pad is not None:
                points.insert(0, pad_center_cell(grid, pad))
        if run_index == len(runs) - 1:
            pad = pad_containing(grid, pads, layer, cells[-1], width)
            if pad is not None:
                points.append(pad_center_cell(grid, pad))
        for k in range(len(points) - 1):
            add_track(grid, layer, points[k], points[k + 1], width, net_name)
        # 次の区間へ移る所にビア
        if run_index < len(runs) - 1:
            i, j = cells[-1]
            add_via(grid, i, j, net_name)


def pad_cells(grid, pad):
    """パッドの升目の一覧: [(面, i, j)]"""
    cells = []
    i0, i1, j0, j1 = grid.cells_in_box(pad.GetBoundingBox())
    for layer_index, layer in enumerate(LAYERS):
        if not pad.IsOnLayer(layer):
            continue
        for i in range(i0, i1):
            for j in range(j0, j1):
                cells.append((layer_index, i, j))
    return cells


def pad_center(grid, pad):
    """パッドの中心の升目(整数)"""
    pos = pad.GetPosition()
    return grid.cell(to_mm(pos.x) - placer.ORIGIN_X, to_mm(pos.y) - placer.ORIGIN_Y)


def is_power(board, net_name):
    """Power のネットクラスか"""
    settings = board.GetDesignSettings().m_NetSettings
    return settings.GetEffectiveNetClass(net_name).GetName() == "Power"


def route_net(grid, net_name, pads):
    """1 つのネットのパッドを全部つなぐ。つなげなかったパッドの数を返す"""
    net = grid.net_items[net_name].GetNetCode()
    # いちばん左のパッドから始め、近い順につなぐ
    pads = sorted(pads, key=lambda p: (p.GetPosition().x, p.GetPosition().y))
    connected = [pads[0]]
    remaining = pads[1:]
    # 道の始まりにしてよい升目: つないだパッドと、引いた線の升目(まだつないでいないパッドは入れない)
    sources = pad_cells(grid, pads[0])
    failures = 0
    while remaining:
        def distance_to_connected(pad):
            return min((pad.GetPosition() - c.GetPosition()).EuclideanNorm() for c in connected)
        remaining.sort(key=distance_to_connected)
        target = remaining.pop(0)
        widths = [WIDTH_SIGNAL]
        if is_power(grid.board, net_name):
            widths = [WIDTH_POWER, WIDTH_SIGNAL]
        path = None
        for width in widths:
            goals = set(pad_cells(grid, target))
            back_cost = COST_BACK
            if net_name in TOP_PREFERRED_NETS:
                back_cost = COST_BACK_TOP_PREFERRED
            path, blocked = find_path(grid, net, width, sources, goals, pad_center(grid, target), (0, 1), back_cost)
            if path:
                before = numpy.argwhere(grid.owner == net)
                place_path(grid, path, net_name, width, blocked, pads)
                # 新しく置いた銅の升目も、次の道の始まりにしてよい
                after = numpy.argwhere(grid.owner == net)
                # 置いたあとの升目のうち、置く前になかったもの(集合の引き算)
                before_cells = set()
                for cell in before.tolist():
                    before_cells.add(tuple(cell))
                after_cells = set()
                for cell in after.tolist():
                    after_cells.add(tuple(cell))
                new_cells = after_cells - before_cells
                sources = sources + [tuple(c) for c in new_cells] + pad_cells(grid, target)
                break
        if not path:
            print(f"  つなげない: {net_name} の {target.GetParentAsString()}-{target.GetNumber()}")
            failures = failures + 1
        connected.append(target)
    return failures


# ---------------------------------------------------------------------------
# GND
# ---------------------------------------------------------------------------

def add_ep_vias(grid):
    """IC の裏のパッド(EP)の中にビアを打つ(熱と GND のつながり)"""
    count = 0
    for fp in grid.board.GetFootprints():
        ref = fp.GetReference()
        if ref not in EP_VIAS:
            continue
        cx = to_mm(fp.GetPosition().x) - placer.ORIGIN_X
        cy = to_mm(fp.GetPosition().y) - placer.ORIGIN_Y
        for dx, dy in EP_VIAS[ref]:
            i, j = grid.cell(cx + dx, cy + dy)
            add_via(grid, i, j, "GND")
            count = count + 1
    return count


def anchor_cells(grid):
    """裏の GND のベタへ確かにつながっている表の GND の升目(GND のビアと、IC の裏のパッド)"""
    gnd = grid.net_items["GND"].GetNetCode()
    anchor = numpy.zeros((grid.nx, grid.ny), dtype=bool)
    for item in grid.board.GetTracks():
        if item.GetClass() == "PCB_VIA" and item.GetNetCode() == gnd:
            i, j = grid.cell(to_mm(item.GetPosition().x) - placer.ORIGIN_X, to_mm(item.GetPosition().y) - placer.ORIGIN_Y)
            r = int(VIA_DIAMETER / 2 / GRID)
            anchor[max(0, i - r):i + r + 1, max(0, j - r):j + r + 1] = True
    for fp in grid.board.GetFootprints():
        ref = fp.GetReference()
        if ref not in EP_VIAS:
            continue
        for pad in fp.Pads():
            if pad.GetNumber() == EP_PAD[ref]:
                i0, i1, j0, j1 = grid.cells_in_box(pad.GetBoundingBox())
                anchor[i0:i1, j0:j1] = True
    anchor &= grid.owner[0] == gnd
    return anchor


def join_nearby_ground(grid, pad, reach_mm=1.2):
    """GND のパッドを、近く(reach_mm 以内)の、裏へつながった表の GND の銅へ線でつなぐ。できたら True"""
    gnd = grid.net_items["GND"].GetNetCode()
    ci, cj = pad_center(grid, pad)
    reach = int(reach_mm / GRID)
    anchor = anchor_cells(grid)
    i0 = max(0, ci - reach)
    j0 = max(0, cj - reach)
    near = numpy.argwhere(anchor[i0:ci + reach + 1, j0:cj + reach + 1])
    if len(near) == 0:
        return False
    goals = set()
    best = None
    best_distance = None
    for di, dj in near:
        i = i0 + int(di)
        j = j0 + int(dj)
        goals.add((0, i, j))
        distance = abs(i - ci) + abs(j - cj)
        if best is None or distance < best_distance:
            best = (i, j)
            best_distance = distance
    path, blocked = find_path(grid, gnd, WIDTH_GND, pad_cells(grid, pad), goals, best, layers_allowed=(0,))
    if not path or len(path) > reach * 2:
        return False
    place_path(grid, path, "GND", WIDTH_GND, blocked, [pad])
    return True


def stitch_ground(grid, only=None):
    """GND の表のパッド(穴のないもの、IC の裏のパッドを除く)を裏の GND のベタへつなぐ。
    近くに裏へつながった GND の銅(ビア・IC の裏のパッド)があればそこへ線で、なければそばにビアを打って線でつなぐ。
    ふつうは信号の線を引いたあとに行う(先にビアを打つと、IC のピンの間の信号の道をふさぐため)。
    only: このパッドだけ行う([(部品, ピン)])。前の回でつなげなかったパッドを、信号より先につなぐときに使う。
    つなげなかったパッドの一覧 [(部品, ピン)] を返す"""
    gnd = grid.net_items["GND"]
    net = gnd.GetNetCode()
    count = 0
    joined = 0
    failed = []
    for fp in grid.board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            if fp.GetReference() in EP_PAD and pad.GetNumber() == EP_PAD[fp.GetReference()]:
                continue
            key = (fp.GetReference(), pad.GetNumber())
            if only is not None and key not in only:
                continue
            # 同じ位置に重なったパッド(USB-C の A1 と B12 など)と、もうつないだパッドは 1 回だけ
            position = (pad.GetPosition().x, pad.GetPosition().y)
            if position in grid.ground_done:
                continue
            grid.ground_done.append(position)
            if join_nearby_ground(grid, pad):
                joined = joined + 1
                continue
            ci, cj = pad_center(grid, pad)
            via_ok = grid.via_ok_map(net)
            best = None
            for radius in numpy.arange(0.6, 3.0, 0.05):
                for angle_deg in range(0, 360, 15):
                    i = ci + int(round(radius * math.cos(math.radians(angle_deg)) / GRID))
                    j = cj + int(round(radius * math.sin(math.radians(angle_deg)) / GRID))
                    if 0 <= i < grid.nx and 0 <= j < grid.ny and via_ok[i, j]:
                        # そのビアまで表で線を引けるか
                        path, blocked = find_path(grid, net, WIDTH_GND, pad_cells(grid, pad), {(0, i, j)}, (i, j), layers_allowed=(0,))
                        if path:
                            best = (i, j, path, blocked)
                            break
                if best:
                    break
            if not best:
                # ビアを置けなければ、少し遠く(3mm 以内)の GND の銅まで線を伸ばす
                if join_nearby_ground(grid, pad, 3.0):
                    joined = joined + 1
                    continue
                print(f"  GND をつなげない: {fp.GetReference()}-{pad.GetNumber()}")
                failed.append(key)
                continue
            i, j, path, blocked = best
            place_path(grid, path, "GND", WIDTH_GND, blocked, [pad])
            add_via(grid, i, j, "GND")
            count = count + 1
    print(f"GND: ビア {count} 個、近くの GND へ線 {joined} 本")
    return failed


def remove_dangling_tracks(board):
    """端が何にもつながっていない線(道をならしたときに残る短いかけら)を消す。消すものがなくなるまでくり返す。
    pcbnew の Python は、たくさんの物を何度も取り出すと形が崩れることがあるので、先に座標を数字で取り出しておく"""
    pads = None
    removed = 0
    while True:
        items = []
        for item in board.GetTracks():
            if item.GetClass() == "PCB_VIA":
                p = item.GetPosition()
                items.append(("via", item.GetNetCode(), -1, p.x, p.y, p.x, p.y, item.GetWidth(), item))
            else:
                a = item.GetStart()
                b = item.GetEnd()
                items.append(("track", item.GetNetCode(), item.GetLayer(), a.x, a.y, b.x, b.y, item.GetWidth(), item))
        # パッドは、線を取り出したあとで一度だけ取り出す(先に部品を取り出すと、線の取り出しに失敗することがあった)
        if pads is None:
            pads = []
            for fp in board.GetFootprints():
                for pad in fp.Pads():
                    box = pad.GetBoundingBox()
                    pads.append((pad.GetNetCode(), pad.IsOnLayer(pcbnew.F_Cu), pad.IsOnLayer(pcbnew.B_Cu),
                                 box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom()))
        dangling = []
        for index, entry in enumerate(items):
            if entry[0] != "track":
                continue
            for end in [(entry[3], entry[4]), (entry[5], entry[6])]:
                if not end_connected(entry, index, end, items, pads):
                    dangling.append(entry[8])
                    break
        if not dangling:
            break
        for track in dangling:
            board.Remove(track)
            removed = removed + 1
    print(f"ぶら下がった線を消した: {removed} 本")


def end_connected(entry, index, end, items, pads):
    """線の端 end(x, y)が、同じネットのパッド・ビア・ほかの線の端につながっているか"""
    kind, net, layer, x0, y0, x1, y1, width, item = entry
    ex, ey = end
    for pad_net, on_front, on_back, left, top, right, bottom in pads:
        on_layer = (layer == pcbnew.F_Cu and on_front) or (layer == pcbnew.B_Cu and on_back)
        if pad_net == net and on_layer and left <= ex <= right and top <= ey <= bottom:
            return True
    for other_index, other in enumerate(items):
        if other_index == index or other[1] != net:
            continue
        if other[0] == "via":
            if math.hypot(other[3] - ex, other[4] - ey) <= other[7] / 2:
                return True
        elif other[2] == layer:
            # 相手の線の端だけでなく、途中に乗っていてもつながっている(KiCad も T 字の分かれ目をつながりと見る)。
            # 6 回目に「端どうしだけ」で調べたら、T 字の分かれ目の線を消してしまい、4 本のネットが切れた
            distance = distance_to_segment(ex, ey, other[3], other[4], other[5], other[6])
            if distance <= max(width, other[7]) / 2:
                return True
    return False


def distance_to_segment(px, py, ax, ay, bx, by):
    """点 (px, py) から、線分 (ax, ay)-(bx, by) までのいちばん短い距離"""
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - ax, py - ay)
    # 線分の上で、点にいちばん近い所の割合 t(0 が a、1 が b)
    t = ((px - ax) * dx + (py - ay) * dy) / length_sq
    if t < 0:
        t = 0
    if t > 1:
        t = 1
    nearest_x = ax + t * dx
    nearest_y = ay + t * dy
    return math.hypot(px - nearest_x, py - nearest_y)


def add_ground_grid(grid):
    """空いている所に 2mm ごとに GND のビアを打つ(表の GND のベタが島になって消えないように、熱も裏へ広げる)。
    ほかのネットの銅から 1mm 以上離れた所だけ"""
    gnd = grid.net_items["GND"].GetNetCode()
    via_ok = grid.via_ok_map(gnd)
    far = numpy.ones((grid.nx, grid.ny), dtype=bool)
    for layer_index in [0, 1]:
        other = (grid.owner[layer_index] != FREE) & (grid.owner[layer_index] != gnd)
        far &= ndimage.distance_transform_edt(~other) >= 1.0 / GRID
    # 今あるビアから 1mm 以上離す(穴どうしが近すぎないように)
    vias = []
    for item in grid.board.GetTracks():
        if item.GetClass() == "PCB_VIA":
            vias.append((to_mm(item.GetPosition().x) - placer.ORIGIN_X, to_mm(item.GetPosition().y) - placer.ORIGIN_Y))
    count = 0
    # 2mm ごとに見る(3mm だと、線に囲まれた小さな空き地にビアが入らず、表の GND のベタが島になって消えることがある)
    y = 2.0
    while y < placer.BOARD_H - 1.5:
        x = 2.0
        while x < placer.BOARD_W - 1.5:
            i, j = grid.cell(x, y)
            near_via = False
            for vx, vy in vias:
                if math.hypot(vx - x, vy - y) < 1.0:
                    near_via = True
            # 熱のためのベタ(S?_C・BAL1・BAL2)の中には打たない(GND のビアがベタに穴をあける)
            for x0, y0, x1, y1 in heat_zone_rects():
                if x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 0.5:
                    near_via = True
            if via_ok[i, j] and far[i, j] and not near_via:
                add_via(grid, i, j, "GND")
                via_ok = grid.via_ok_map(gnd)
                count = count + 1
            x = x + 2.0
        y = y + 2.0
    print(f"GND の空き地のビア {count} 個")


# ---------------------------------------------------------------------------
# ベタ
# ---------------------------------------------------------------------------

def add_zone(board, layer, net_name, rect, priority, connection):
    """ベタを 1 つ置く。rect は基板の左上からの mm で (x0, y0, x1, y1)"""
    zone = pcbnew.ZONE(board)
    zone.SetLayer(layer)
    zone.SetNet(board.FindNet(net_name))
    outline = zone.Outline()
    outline.NewOutline()
    x0, y0, x1, y1 = rect
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        outline.Append(mm(placer.ORIGIN_X + x), mm(placer.ORIGIN_Y + y))
    zone.SetLocalClearance(mm(0.25))
    zone.SetMinThickness(mm(0.25))
    zone.SetPadConnection(connection)
    zone.SetThermalReliefGap(mm(0.3))
    zone.SetThermalReliefSpokeWidth(mm(0.4))
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    zone.SetAssignedPriority(priority)
    board.Add(zone)


def heat_zone_rects():
    """熱を広げるベタ(表)の四角: [(x0, y0, x1, y1)](基板の左上からの mm)。add_zones と同じ形"""
    rects = []
    x0 = placer.SHUNT_X0
    for k in [1, 2, 3]:
        y = placer.SHUNT_Y[k - 1]
        rects.append((x0 + 13.2, y - 3.6, x0 + 19.8, y + 3.6))
        if k >= 2:
            rects.append((x0 + 24.2, y - 3.6, x0 + 28.4, y + 3.6))
    return rects


def add_zones(board):
    """GND のベタ(表と裏の全面)と、シャントの熱を広げるベタ(表)を置く(塗るのは最後)"""
    whole = (0, 0, placer.BOARD_W, placer.BOARD_H)
    # GND: パッドはサーマルリリーフでつなぐ。熱を逃がしたいパッド(IC の裏のパッド・セル 1 の 2512)は
    # gen_charger_pcb.py の FULL_CONNECTION_PADS でじかにつなぐ
    for layer in LAYERS:
        add_zone(board, layer, "GND", whole, 0, pcbnew.ZONE_CONNECTION_THERMAL)
    # シャント: PNP のコレクタ(S1_C など)のベタ = PNP の放熱板と、逃がす抵抗の左のパッドのまわり。
    # そのセルの −(BAL1・BAL2)のベタ = 逃がす抵抗の右のパッドとコンデンサのまわり。どちらも GND より優先
    x0 = placer.SHUNT_X0
    for k in [1, 2, 3]:
        y = placer.SHUNT_Y[k - 1]
        add_zone(board, pcbnew.F_Cu, f"/S{k}_C", (x0 + 13.2, y - 3.6, x0 + 19.8, y + 3.6), 1, pcbnew.ZONE_CONNECTION_FULL)
        if k >= 2:
            add_zone(board, pcbnew.F_Cu, f"/BAL{k - 1}", (x0 + 24.2, y - 3.6, x0 + 28.4, y + 3.6), 1, pcbnew.ZONE_CONNECTION_FULL)


def remove_old_copper(board):
    """前に引いた線・ビア・ベタを消す"""
    for track in list(board.GetTracks()):
        board.Remove(track)
    zones = []
    for index in range(board.GetAreaCount()):
        zones.append(board.GetArea(index))
    for zone in zones:
        board.Remove(zone)


def collect_nets(board):
    """GND 以外の、つなぐパッドが 2 つ以上あるネット: {ネットの名前: [パッド]}"""
    nets = {}
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            name = pad.GetNetname()
            if name == "" or name == "GND" or name.startswith("unconnected-"):
                continue
            nets.setdefault(name, []).append(pad)
    for name in list(nets):
        if len(nets[name]) < 2:
            del nets[name]
    return nets


def route_all(board, nets, order, ground_first):
    """前の線を消し、IC の裏のパッドのビアを打ち、ground_first の GND のパッドをつないでから、
    order の順にネットを引き、残りの GND のパッドをつなぐ。
    返すもの: (つなげなかったネット、つなげなかった GND のパッド、升目)"""
    remove_old_copper(board)
    grid = Board(board)
    grid.mark_pads()
    grid.mark_keepouts()
    add_ep_vias(grid)
    failed_ground = stitch_ground(grid, only=ground_first)
    failed = []
    for name in order:
        if route_net(grid, name, nets[name]) > 0:
            failed.append(name)
    failed_ground = failed_ground + stitch_ground(grid)
    return failed, failed_ground, grid


def main():
    board = pcbnew.LoadBoard(placer.PCB)
    nets = collect_nets(board)

    def spread(name):
        xs = [p.GetPosition().x for p in nets[name]]
        ys = [p.GetPosition().y for p in nets[name]]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))

    # はじめはパッドの広がりの小さい順に引く。つなげないネットがあれば、それを先頭にして最初から引き直す(6 回まで)
    # LTC4079 のまわりの短い線は、ピンの間が狭いので最初に引く。ほかはパッドの広がりの小さい順
    order = []
    for name in FIRST_NETS:
        if name in nets:
            order.append(name)
    for name in sorted(nets, key=spread):
        if name not in order:
            order.append(name)
    ground_first = []
    # 回ごとの結果: (点数, 順番, 先につなぐ GND のパッド)。点数 = つなげなかったネット × 10 + つなげなかった GND のパッド。
    # 同じ順番なら毎回同じ配線になるので、最後にいちばん点数の小さい回の順番で引き直す
    results = []
    for attempt in range(6):
        failed, failed_ground, grid = route_all(board, nets, order, ground_first)
        score = len(failed) * 10 + len(failed_ground)
        print(f"{attempt + 1} 回目: つなげなかったネット {failed}、GND のパッド {failed_ground}(点数 {score})")
        results.append((score, list(order), list(ground_first)))
        if score == 0:
            break
        # つなげなかった GND のパッドは、次の回は信号より先につなぐ。つなげなかったネットは先頭へ
        for key in failed_ground:
            if key not in ground_first:
                ground_first.append(key)
        rest = []
        for name in order:
            if name not in failed:
                rest.append(name)
        order = failed + rest
    best = results[0]
    for result in results:
        if result[0] < best[0]:
            best = result
    if best[0] != results[-1][0]:
        print(f"いちばんよかった回(点数 {best[0]})の順番で引き直す")
        failed, failed_ground, grid = route_all(board, nets, best[1], best[2])
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    print(f"線 {len(tracks)} 本、ビア {len(vias)} 個")

    remove_dangling_tracks(board)
    add_ground_grid(grid)
    add_zones(board)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(placer.PCB, board)
    # pcbnew.SaveBoard は .kicad_pro を既定の中身で書きかえるので、ネットクラスを書き直す
    placer.write_project()
    placer.run_drc()


if __name__ == "__main__":
    main()
