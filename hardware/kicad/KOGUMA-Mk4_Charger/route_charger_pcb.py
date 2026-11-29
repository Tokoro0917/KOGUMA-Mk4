"""充電器(KOGUMA-Mk4_Charger)の基板に線を引くスクリプト(2026-11-29)

gen_charger_pcb.py で部品を置いた基板を読み、
1. GND: 表と裏の全面を GND のベタ(塗りつぶし)にし、GND のパッドのそばにビアを打って裏のベタへつなぐ
2. GND 以外のネット: 0.05mm の格子の上で道を探して(A*)、線とビアを置く
3. ベタを塗り、保存して DRC を走らせる

道の探し方(A*):
- 基板を 0.05mm の升目に分け、升目ごとに「どのネットの銅があるか」を覚える(表と裏の 2 枚)
- 線を引くネットから見て「ほかのネットの銅」から (線の幅の半分 + 間 0.2mm + 余裕 0.025mm) より近い升目は通れない
- いまのネットの銅(パッド・引いた線)から、まだつながっていないパッドまで、いちばん安い道を探す。
  縦横は 1、斜めは 1.41、裏の面は 1.5 倍(裏はなるべく GND のベタのままにしたい)、ビアは 20
- 見つかった道を、向きが変わる所で区切って線(と、面を変える所はビア)にする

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
import gen_charger_pcb as placer  # noqa: E402  部品を置くスクリプト(基板の大きさ・プロジェクトのファイル・DRC)

GRID = 0.05            # 升目の大きさ(mm)
CLEARANCE = 0.2        # 銅と銅の間(mm)。ネットクラスと同じ
MARGIN = 0.025         # 升目で丸めるぶんの余裕(mm)。銅は「中心がパッドの中の升目」で書くので、本当の縁は升目の半分まで外にある
EDGE_CLEARANCE = 0.3   # 基板の縁から銅まで(mm)
HOLE_CLEARANCE = 0.3   # 穴(取り付けの穴・USB-C の位置決めの穴)から銅まで(mm)
WIDTH_SIGNAL = 0.25    # ふつうの線の幅(mm)
WIDTH_POWER = 0.5      # Power のネットの線の幅(mm)。通れないときは 0.25 で引き直す
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
COST_DIAGONAL = 1.414
COST_BACK = 1.5        # 裏の面は 1.5 倍
COST_VIA = 20.0
LAYERS = [pcbnew.F_Cu, pcbnew.B_Cu]

FREE = 0               # 何もない升目
BLOCKED = -1           # どのネットも通れない升目(穴・縁・つながないパッド)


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
        self.net_items = {}
        for name, item in board.GetNetInfo().NetsByName().items():
            self.net_items[str(name)] = item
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
        i0, i1, j0, j1 = self.cells_in_box(pad.GetBoundingBox())
        for layer_index, layer in enumerate(LAYERS):
            if pad.IsOnLayer(layer):
                self.owner[layer_index, i0:i1, j0:j1] = net

    def mark_segment(self, layer_index, x0, y0, x1, y1, width, net):
        """線(中心線と幅)を升目に書く。x・y は升目の番号"""
        radius = width / 2 / GRID
        i0 = max(0, int(min(x0, x1) - radius) - 1)
        i1 = min(self.nx, int(max(x0, x1) + radius) + 2)
        j0 = max(0, int(min(y0, y1) - radius) - 1)
        j1 = min(self.ny, int(max(y0, y1) + radius) + 2)
        ii, jj = numpy.meshgrid(numpy.arange(i0, i1), numpy.arange(j0, j1), indexing="ij")
        dx = x1 - x0
        dy = y1 - y0
        length2 = dx * dx + dy * dy
        if length2 == 0:
            t = numpy.zeros(ii.shape)
        else:
            t = numpy.clip(((ii - x0) * dx + (jj - y0) * dy) / length2, 0, 1)
        dist = numpy.hypot(ii - (x0 + t * dx), jj - (y0 + t * dy))
        area = self.owner[layer_index, i0:i1, j0:j1]
        mask = (dist <= radius) & (area == FREE)
        area[mask] = net

    # --- 通れる升目 ---
    def blocked_map(self, net, width):
        """net を幅 width で引くときに、線の中心が通れない升目: [表, 裏](True が通れない)"""
        limit = (width / 2 + CLEARANCE + MARGIN) / GRID
        maps = []
        for layer_index in [0, 1]:
            other = (self.owner[layer_index] != FREE) & (self.owner[layer_index] != net)
            distance = ndimage.distance_transform_edt(~other)
            maps.append(distance < limit)
        return maps

    def via_ok_map(self, net):
        """net のビアを置ける升目(True が置ける)"""
        limit = (VIA_DIAMETER / 2 + CLEARANCE + MARGIN) / GRID
        ok = numpy.ones((self.nx, self.ny), dtype=bool)
        for layer_index in [0, 1]:
            other = (self.owner[layer_index] != FREE) & (self.owner[layer_index] != net)
            distance = ndimage.distance_transform_edt(~other)
            ok &= distance >= limit
        return ok


def find_path(grid, net, width, sources, goals, goal_center, layers_allowed=(0, 1)):
    """sources(升目の一覧)から goals(升目の集合)までのいちばん安い道を探す(A*)。
    見つかれば [(面, i, j), ...] を、なければ None を返す"""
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
    steps = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
             (1, 1, COST_DIAGONAL), (1, -1, COST_DIAGONAL), (-1, 1, COST_DIAGONAL), (-1, -1, COST_DIAGONAL)]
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
            return path
        factor = 1.0
        if layer == 1:
            factor = COST_BACK
        for di, dj, step_cost in steps:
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
    return None


def place_path(grid, path, net_name, width):
    """道を線とビアにして基板に足し、升目にも書く"""
    net_item = grid.net_items[net_name]
    net = net_item.GetNetCode()
    # 面ごとの区間に分ける
    runs = [[path[0]]]
    for node in path[1:]:
        if node[0] != runs[-1][-1][0]:
            runs.append([node])
        else:
            runs[-1].append(node)
    for run_index, run in enumerate(runs):
        layer = run[0][0]
        # 向きが変わる所だけを残す
        corners = [run[0]]
        for k in range(1, len(run) - 1):
            before = (run[k][1] - run[k - 1][1], run[k][2] - run[k - 1][2])
            after = (run[k + 1][1] - run[k][1], run[k + 1][2] - run[k][2])
            if before != after:
                corners.append(run[k])
        if len(run) > 1:
            corners.append(run[-1])
        for k in range(len(corners) - 1):
            _, i0, j0 = corners[k]
            _, i1, j1 = corners[k + 1]
            track = pcbnew.PCB_TRACK(grid.board)
            track.SetStart(grid.point(i0, j0))
            track.SetEnd(grid.point(i1, j1))
            track.SetWidth(mm(width))
            track.SetLayer(LAYERS[layer])
            track.SetNet(net_item)
            grid.board.Add(track)
            grid.mark_segment(layer, i0, j0, i1, j1, width, net)
        # 次の区間へ移る所にビア
        if run_index < len(runs) - 1:
            _, i, j = run[-1]
            add_via(grid, i, j, net_name)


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
    """パッドの中心の升目"""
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
    # 道の始まりにしてよい升目: つないだパッドと、引いた線の中心(まだつないでいないパッドは入れない)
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
            path = find_path(grid, net, width, sources, goals, pad_center(grid, target))
            if path:
                place_path(grid, path, net_name, width)
                sources = sources + path + pad_cells(grid, target)
                break
        if not path:
            print(f"  つなげない: {net_name} の {target.GetParentAsString()}-{target.GetNumber()}")
            failures = failures + 1
        connected.append(target)
    return failures


def stitch_ground(grid):
    """GND の表のパッド(穴のないもの)をビアで裏のベタへつなぐ。
    大きいパッド(1mm 角以上)はパッドの中にビアを打ち、小さいパッドはそばにビアを打って線でつなぐ"""
    gnd = grid.net_items["GND"]
    net = gnd.GetNetCode()
    count = 0
    done_positions = []
    for fp in grid.board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            # 同じ位置に重なったパッド(USB-C の A1 と B12 など)は 1 回だけ
            position = (pad.GetPosition().x, pad.GetPosition().y)
            if position in done_positions:
                continue
            done_positions.append(position)
            box = pad.GetBoundingBox()
            ci, cj = pad_center(grid, pad)
            if to_mm(box.GetWidth()) >= 1.0 and to_mm(box.GetHeight()) >= 1.0:
                add_via(grid, ci, cj, "GND")
                count = count + 1
                continue
            # そばのビアを置ける升目を、近い順に探す
            via_ok = grid.via_ok_map(net)
            best = None
            for radius in numpy.arange(0.6, 2.6, 0.05):
                for angle_deg in range(0, 360, 15):
                    i = ci + int(round(radius * math.cos(math.radians(angle_deg)) / GRID))
                    j = cj + int(round(radius * math.sin(math.radians(angle_deg)) / GRID))
                    if 0 <= i < grid.nx and 0 <= j < grid.ny and via_ok[i, j]:
                        best = (i, j)
                        break
                if best:
                    break
            if not best:
                print(f"  GND のビアを置けない: {fp.GetReference()}-{pad.GetNumber()}")
                continue
            path = find_path(grid, net, 0.3, pad_cells(grid, pad), {(0, best[0], best[1])}, best, layers_allowed=(0,))
            if not path:
                print(f"  GND のビアへ線を引けない: {fp.GetReference()}-{pad.GetNumber()}")
                continue
            place_path(grid, path, "GND", 0.3)
            add_via(grid, best[0], best[1], "GND")
            count = count + 1
    print(f"GND のビア {count} 個")


def add_ground_zones(board):
    """表と裏の全面に GND のベタを置く(塗るのは最後)"""
    gnd = board.FindNet("GND")
    for layer in LAYERS:
        zone = pcbnew.ZONE(board)
        zone.SetLayer(layer)
        zone.SetNet(gnd)
        outline = zone.Outline()
        outline.NewOutline()
        for x, y in [(0, 0), (placer.BOARD_W, 0), (placer.BOARD_W, placer.BOARD_H), (0, placer.BOARD_H)]:
            outline.Append(mm(placer.ORIGIN_X + x), mm(placer.ORIGIN_Y + y))
        zone.SetLocalClearance(mm(0.25))
        zone.SetMinThickness(mm(0.25))
        zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        zone.SetThermalReliefGap(mm(0.3))
        zone.SetThermalReliefSpokeWidth(mm(0.4))
        zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(zone)


def remove_old_copper(board):
    """前に引いた線・ビア・ベタを消す"""
    for track in list(board.GetTracks()):
        board.Remove(track)
    for zone in list(board.Zones()):
        board.Remove(zone)


def main():
    board = pcbnew.LoadBoard(placer.PCB)
    remove_old_copper(board)
    grid = Board(board)
    grid.mark_pads()

    stitch_ground(grid)

    # GND 以外のネットを、パッドの広がりの小さい順に引く
    nets = {}
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            name = pad.GetNetname()
            if name == "" or name == "GND" or name.startswith("unconnected-"):
                continue
            nets.setdefault(name, []).append(pad)

    def spread(name):
        xs = [p.GetPosition().x for p in nets[name]]
        ys = [p.GetPosition().y for p in nets[name]]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))

    failures = 0
    for name in sorted(nets, key=spread):
        if len(nets[name]) < 2:
            continue
        failures = failures + route_net(grid, name, nets[name])
    print(f"つなげなかった所: {failures}")

    add_ground_zones(board)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(placer.PCB, board)
    # pcbnew.SaveBoard は .kicad_pro を既定の中身で書きかえるので、ネットクラスを書き直す
    placer.write_project()
    placer.run_drc()


if __name__ == "__main__":
    main()
