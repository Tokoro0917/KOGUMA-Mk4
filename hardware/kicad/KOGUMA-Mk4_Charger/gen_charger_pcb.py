"""充電器(KOGUMA-Mk4_Charger)の基板を作るスクリプト(2026-11-29)

回路図(gen_charger_sch.py で作ったもの)から kicad-cli でネットリストを書き出し、
1. 部品を置き、外形・取り付けの穴・シルクの文字を書く(配線はしない。作者が KiCad で引く)
2. プロジェクトのファイル(.kicad_pro。ネットクラス)を書く
3. DRC を走らせて結果を表示する(配線の前なので「つながっていない」は出る)

走らせ方(リポジトリの一番上で。KiCad 7 以上の pcbnew が要る):
  /usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_pcb.py

注意: 走らせると KOGUMA-Mk4_Charger.kicad_pcb を作り直す(手で直した配置・配線は消える)。
作者が KiCad で手を入れ始めたら、このスクリプトは走らせない。
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "KOGUMA-Mk4_Charger"
SCH = os.path.join(HERE, NAME + ".kicad_sch")
PCB = os.path.join(HERE, NAME + ".kicad_pcb")
PRO = os.path.join(HERE, NAME + ".kicad_pro")
FOOTPRINTS = "/usr/share/kicad/footprints"

# 基板の大きさ(mm)。左上の角を (ORIGIN_X, ORIGIN_Y) に置く
BOARD_W = 74.0
BOARD_H = 84.0
ORIGIN_X = 100.0
ORIGIN_Y = 100.0

# セルの列: DC-DC の 1 番ピンの x と、ピンの並び(横一列)の y。1〜3 が電池 A、4〜6 が電池 B
CELL_X0 = 22.0
CELL_Y = {1: 7.0, 2: 20.0, 3: 33.0, 4: 47.0, 5: 60.0, 6: 73.0}


def placements():
    """部品の位置: {部品: (x, y, 回転°)}。x・y は基板の左上からの mm、回転は反時計回り"""
    spots = {}
    # USB-C の入力(左の縁の真ん中)。J1 の口は左を向く(270°)。口の面が基板の縁(x = 0)にそろう
    spots["J1"] = (3.65, 42.0, 270)
    spots["R1"] = (10.0, 37.0, 90)
    spots["R2"] = (10.0, 47.0, 90)
    spots["F1"] = (12.5, 42.0, 90)
    spots["D1"] = (16.0, 35.5, 90)
    spots["C1"] = (16.0, 48.5, 90)
    spots["Q1"] = (16.3, 42.0, 0)
    spots["C2"] = (14.0, 53.5, 0)
    spots["R3"] = (17.5, 53.5, 0)
    spots["R4"] = (9.0, 53.5, 0)
    spots["D2"] = (9.0, 56.5, 180)
    # セルごとの列。DC-DC(B0505S-2WR3)はピンが横一列で、左から 1 +Vin、2 −Vin、4 −Vout、6 +Vout
    # (1 番から 0、2.54、7.62、12.7mm)。本体(19.5 × 7mm)はピンの下側
    for k in [1, 2, 3, 4, 5, 6]:
        x0 = CELL_X0
        y = CELL_Y[k]
        spots[f"PS{k}"] = (x0, y, 90)
        spots[f"C{k}1"] = (x0 + 1.27, y - 3.2, 0)
        spots[f"C{k}2"] = (x0 + 10.16, y - 3.2, 180)
        spots[f"R{k}1"] = (x0 + 22.0, y - 0.6, 0)
        spots[f"R{k}5"] = (x0 + 22.0, y + 3.4, 0)
        spots[f"U{k}"] = (x0 + 30.0, y + 0.3, 180)
        spots[f"R{k}2"] = (x0 + 28.0, y + 4.2, 0)
        spots[f"R{k}3"] = (x0 + 31.5, y + 4.2, 0)
        spots[f"C{k}3"] = (x0 + 33.5, y - 2.3, 0)
        spots[f"R{k}4"] = (x0 + 37.0, y - 2.3, 0)
        spots[f"D{k}1"] = (x0 + 37.0, y + 1.8, 180)
    # 電池のバランス端子(右の縁)。J2 が電池 A、J3 が電池 B。1 番(BAL0、−)が上
    spots["J2"] = (70.0, 16.25, 270)
    spots["J3"] = (70.0, 56.25, 270)
    # 取り付けの穴(M3)
    spots["H1"] = (4.0, 4.0, 0)
    spots["H2"] = (70.0, 4.0, 0)
    spots["H3"] = (4.0, 80.0, 0)
    spots["H4"] = (70.0, 80.0, 0)
    return spots


# シルクの文字(基板の上に書く。KiCad の線の字は日本語が出ないので英語で書く)
SILK_TEXTS = [
    ("KOGUMA-Mk4 3S CHARGER x2", 37.0, 82.3, 1.0),
    ("USB-C 5V 3A", 5.0, 33.0, 0.8),
    ("PWR", 12.0, 56.5, 0.8),
    ("A1", 62.5, 8.8, 0.8),
    ("A2", 62.5, 21.8, 0.8),
    ("A3", 62.5, 34.8, 0.8),
    ("B1", 62.5, 48.8, 0.8),
    ("B2", 62.5, 61.8, 0.8),
    ("B3", 62.5, 74.8, 0.8),
    ("A 1:-", 69.5, 12.0, 0.8),
    ("A 4:+", 69.5, 28.1, 0.8),
    ("B 1:-", 69.5, 52.0, 0.8),
    ("B 4:+", 69.5, 68.1, 0.8),
]


# 部品の番号(シルク)の位置を変えるもの: {部品: (x, y)}
REFERENCE_SPOTS = {}
REFERENCE_SPOTS["R3"] = (17.5, 55.0)
for _k in [1, 2, 3, 4, 5, 6]:
    REFERENCE_SPOTS[f"U{_k}"] = (CELL_X0 + 27.6, CELL_Y[_k] - 2.0)
    REFERENCE_SPOTS[f"R{_k}5"] = (CELL_X0 + 22.0, CELL_Y[_k] + 6.1)
    REFERENCE_SPOTS[f"C{_k}1"] = (CELL_X0 + 1.27, CELL_Y[_k] - 4.7)
    REFERENCE_SPOTS[f"C{_k}2"] = (CELL_X0 + 10.16, CELL_Y[_k] - 4.7)


def mm(value):
    """mm → KiCad の内部の単位"""
    return pcbnew.FromMM(value)


def point(x, y):
    """基板の左上からの mm → KiCad の座標"""
    return pcbnew.VECTOR2I(mm(ORIGIN_X + x), mm(ORIGIN_Y + y))


def read_netlist():
    """kicad-cli で回路図からネットリストを書き出して読む。
    返すもの: 部品の一覧 [(参照, 値, 足の形, 記号の uuid)]、ネット {ネットの名前: [(参照, ピン)]}"""
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "charger.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, SCH], check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            text = f.read()
    parts = []
    for comp in re.finditer(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)\s*\(footprint "([^"]*)"\)(.*?)\(tstamps "([0-9a-f-]{36})"\)', text, re.S):
        parts.append((comp.group(1), comp.group(2), comp.group(3), comp.group(5)))
    nets = {}
    for net in re.finditer(r'\(net \(code "\d+"\) \(name "([^"]*)"\)(.*?)\)\n\s*(?=\(net |\)\))', text, re.S):
        nodes = re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', net.group(2))
        nets[net.group(1)] = nodes
    return parts, nets


def write_project():
    """プロジェクトのファイル(.kicad_pro)。ネットクラス: Default 0.25mm、Power 0.5mm(DC-DC の出力・電池の線)、
    Input 1.0mm(USB から +5V まで・GND。電池 2 個で約 2A)"""
    project = {
        "board": {
            "design_settings": {
                "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.2},
                "rules": {
                    "min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.5,
                    "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.3,
                    "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25,
                },
                "track_widths": [0.0, 0.25, 0.5, 0.8],
                "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3}],
            },
        },
        "meta": {"filename": NAME + ".kicad_pro", "version": 1},
        "net_settings": {
            "classes": [
                {"name": "Default", "clearance": 0.2, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3,
                 "diff_pair_gap": 0.25, "diff_pair_width": 0.2, "diff_pair_via_gap": 0.25,
                 "microvia_diameter": 0.3, "microvia_drill": 0.1, "line_style": 0, "wire_width": 6,
                 "bus_width": 12, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"},
                {"name": "Power", "clearance": 0.2, "track_width": 0.5, "via_diameter": 0.8, "via_drill": 0.4,
                 "diff_pair_gap": 0.25, "diff_pair_width": 0.2, "diff_pair_via_gap": 0.25,
                 "microvia_diameter": 0.3, "microvia_drill": 0.1, "line_style": 0, "wire_width": 6,
                 "bus_width": 12, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"},
                {"name": "Input", "clearance": 0.2, "track_width": 1.0, "via_diameter": 1.0, "via_drill": 0.5,
                 "diff_pair_gap": 0.25, "diff_pair_width": 0.2, "diff_pair_via_gap": 0.25,
                 "microvia_diameter": 0.3, "microvia_drill": 0.1, "line_style": 0, "wire_width": 6,
                 "bus_width": 12, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"},
            ],
            "meta": {"version": 3},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [
                {"netclass": "Input", "pattern": "GND"},
                {"netclass": "Input", "pattern": "+5V"},
                {"netclass": "Input", "pattern": "/VBUS"},
                {"netclass": "Input", "pattern": "/VBUS_F"},
                {"netclass": "Power", "pattern": "/VCHG*"},
                {"netclass": "Power", "pattern": "/A_BAL*"},
                {"netclass": "Power", "pattern": "/B_BAL*"},
            ],
        },
        "schematic": {"meta": {"version": 1}},
    }
    with open(PRO, "w", encoding="utf-8") as f:
        json.dump(project, f, indent=2, ensure_ascii=False)
        f.write("\n")


def add_outline(board):
    """外形(角を 1mm 丸めた長方形)を Edge.Cuts に描く"""
    r = 1.0
    w = BOARD_W
    h = BOARD_H
    lines = [((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))]
    for start, end in lines:
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(point(start[0], start[1]))
        seg.SetEnd(point(end[0], end[1]))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.1))
        board.Add(seg)
    # 角の円弧(中心、始まりの点、角度)
    corners = [((r, r), (0, r)), ((w - r, r), (w - r, 0)), ((w - r, h - r), (w, h - r)), ((r, h - r), (r, h))]
    for center, start in corners:
        arc = pcbnew.PCB_SHAPE(board)
        arc.SetShape(pcbnew.SHAPE_T_ARC)
        arc.SetCenter(point(center[0], center[1]))
        arc.SetStart(point(start[0], start[1]))
        arc.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T), True)
        arc.SetLayer(pcbnew.Edge_Cuts)
        arc.SetWidth(mm(0.1))
        board.Add(arc)


def add_silk_texts(board):
    """シルクの文字を書く"""
    for text, x, y, size in SILK_TEXTS:
        item = pcbnew.PCB_TEXT(board)
        item.SetText(text)
        item.SetPosition(point(x, y))
        item.SetLayer(pcbnew.F_SilkS)
        item.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        item.SetTextThickness(mm(size * 0.15))
        board.Add(item)


def place(parts, nets):
    """部品を置いた基板を作って保存する"""
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    board.GetDesignSettings().SetBoardThickness(mm(1.6))

    # ネットを作る
    net_items = {}
    for net_name in nets:
        item = pcbnew.NETINFO_ITEM(board, net_name)
        board.Add(item)
        net_items[net_name] = item
    pad_net = {}
    for net_name, nodes in nets.items():
        for ref, pin in nodes:
            pad_net[(ref, pin)] = net_name

    spots = placements()
    for ref, value, footprint_id, symbol_uuid in parts:
        lib, fp_name = footprint_id.split(":")
        fp = pcbnew.FootprintLoad(os.path.join(FOOTPRINTS, lib + ".pretty"), fp_name)
        if fp is None:
            raise RuntimeError(f"{ref} の足の形 {footprint_id} が見つからない")
        fp.SetFPID(pcbnew.LIB_ID(lib, fp_name))
        fp.SetReference(ref)
        fp.SetValue(value)
        # 回路図の記号とつなぐ(KiCad の「回路図から基板を更新」で同じ部品とわかるように)
        fp.SetPath(pcbnew.KIID_PATH("/" + symbol_uuid))
        board.Add(fp)
        x, y, angle = spots[ref]
        fp.SetPosition(point(x, y))
        fp.SetOrientationDegrees(angle)
        for pad in fp.Pads():
            key = (ref, pad.GetNumber())
            if key in pad_net:
                pad.SetNet(net_items[pad_net[key]])
        # 部品の番号(シルク)は小さく(JLC の最小 0.8mm)。取り付けの穴の番号は出さない
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        fp.Reference().SetTextThickness(mm(0.12))
        if ref.startswith("H"):
            fp.Reference().SetVisible(False)
        if ref in REFERENCE_SPOTS:
            rx, ry = REFERENCE_SPOTS[ref]
            fp.Reference().SetPosition(point(rx, ry))

    add_outline(board)
    add_silk_texts(board)
    pcbnew.SaveBoard(PCB, board)


def run_drc():
    """DRC を走らせ、結果を表示する"""
    board = pcbnew.LoadBoard(PCB)
    with tempfile.TemporaryDirectory() as folder:
        report = os.path.join(folder, "drc.rpt")
        pcbnew.WriteDRCReport(board, report, pcbnew.EDA_UNITS_MILLIMETRES, True)
        with open(report, encoding="utf-8") as f:
            text = f.read()
    print(text)


def main():
    parts, nets = read_netlist()
    place(parts, nets)
    # pcbnew.SaveBoard は .kicad_pro を既定の中身で書きかえるので、ネットクラスはそのあとに書く
    write_project()
    run_drc()


if __name__ == "__main__":
    sys.exit(main())
