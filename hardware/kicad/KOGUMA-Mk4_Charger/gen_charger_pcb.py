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
BOARD_H = 66.0
ORIGIN_X = 100.0
ORIGIN_Y = 100.0

# 電池 A・B の充電 IC の位置と、シャントの行の y(セル 1〜3)
CHARGER_X = 24.0
CHARGER_Y = {1: 15.0, 2: 49.0}
SHUNT_X0 = 33.0
SHUNT_Y = {1: [5.5, 15.0, 24.5], 2: [39.5, 49.0, 58.5]}


def placements():
    """部品の位置: {部品: (x, y, 回転°)}。x・y は基板の左上からの mm、回転は反時計回り"""
    spots = {}
    # USB-C の入力(左の縁の真ん中)。J1 の口は左を向く(270°)。口の面が基板の縁(x = 0)にそろう
    spots["J1"] = (3.65, 32.0, 270)
    spots["U3"] = (12.5, 32.0, 0)
    spots["C1"] = (12.5, 28.0, 0)
    spots["R1"] = (16.3, 31.0, 0)
    spots["D1"] = (9.5, 23.0, 0)
    spots["F1"] = (14.8, 23.0, 0)
    spots["R2"] = (12.5, 40.5, 0)
    spots["D3"] = (12.5, 43.5, 0)
    spots["D2"] = (12.5, 46.5, 180)
    for h in [1, 2]:
        cx = CHARGER_X
        cy = CHARGER_Y[h]
        # LTC4079 の左(1〜5 番: IN・EN・PROG)のまわりに C01・R01・R02・R03、右(6〜10 番: TIMER・FB・BAT)に R04・R05・C02・C03・R06
        spots[f"U{h}00"] = (cx, cy, 0)
        spots[f"C{h}01"] = (cx - 4.2, cy - 3.6, 0)
        spots[f"R{h}01"] = (cx - 4.2, cy - 1.8, 0)
        spots[f"R{h}02"] = (cx - 4.2, cy, 0)
        spots[f"R{h}03"] = (cx - 4.2, cy + 1.8, 0)
        spots[f"R{h}04"] = (cx + 4.2, cy - 3.6, 0)
        spots[f"R{h}05"] = (cx + 4.2, cy - 1.8, 0)
        spots[f"C{h}02"] = (cx + 4.2, cy, 0)
        spots[f"C{h}03"] = (cx + 4.2, cy + 1.8, 0)
        spots[f"R{h}06"] = (cx + 4.2, cy + 3.6, 0)
        spots[f"D{h}01"] = (cx, cy + 6.0, 180)
        # シャント(セル 1〜3 を上から)。左から 分圧 → TLV431 → ベースの抵抗 → PNP → 逃がす抵抗 2 本 → コンデンサ
        for k in [1, 2, 3]:
            n = f"{h}{k}"
            x0 = SHUNT_X0
            y = SHUNT_Y[h][k - 1]
            spots[f"R{n}1"] = (x0, y - 0.9, 0)
            spots[f"R{n}2"] = (x0, y + 0.9, 0)
            spots[f"U{n}0"] = (x0 + 4.2, y, 0)
            spots[f"R{n}4"] = (x0 + 8.2, y - 0.9, 0)
            spots[f"R{n}3"] = (x0 + 8.2, y + 0.9, 0)
            spots[f"Q{n}0"] = (x0 + 14.0, y, 0)
            spots[f"R{n}5"] = (x0 + 22.0, y - 2.0, 0)
            spots[f"R{n}6"] = (x0 + 22.0, y + 2.0, 0)
            spots[f"C{n}1"] = (x0 + 27.5, y, 90)
    # 電池のバランス端子(右の縁)。J2 が電池 A、J3 が電池 B。1 番(GND、−)が上
    spots["J2"] = (70.0, 11.25, 270)
    spots["J3"] = (70.0, 45.25, 270)
    # 取り付けの穴(M3)
    spots["H1"] = (4.0, 4.0, 0)
    spots["H2"] = (70.0, 4.0, 0)
    spots["H3"] = (4.0, 62.0, 0)
    spots["H4"] = (70.0, 62.0, 0)
    return spots


# シルクの文字(基板の上に書く。KiCad の線の字は日本語が出ないので英語で書く)
SILK_TEXTS = [
    ("KOGUMA-Mk4 3S CHARGER x2", 37.0, 64.6, 0.9),
    ("USB-C PD 15V", 6.0, 19.5, 0.8),
    ("15V", 16.0, 46.5, 0.8),
    ("A", 24.0, 7.0, 1.2),
    ("B", 24.0, 41.0, 1.2),
    ("A 1:-", 69.5, 7.8, 0.8),
    ("A 4:+", 69.5, 23.6, 0.8),
    ("B 1:-", 69.5, 41.8, 0.8),
    ("B 4:+", 69.5, 57.6, 0.8),
]


# 部品の番号(シルク)の位置を変えるもの: {部品: (x, y)}
REFERENCE_SPOTS = {"D3": (16.6, 43.5)}
for _h in [1, 2]:
    for _k in [1, 2, 3]:
        # 逃がす抵抗(2512)の番号は、上下の行と重ならないように部品の真ん中(パッドのない所)に
        REFERENCE_SPOTS[f"R{_h}{_k}5"] = (SHUNT_X0 + 22.0, SHUNT_Y[_h][_k - 1] - 2.0)
        REFERENCE_SPOTS[f"R{_h}{_k}6"] = (SHUNT_X0 + 22.0, SHUNT_Y[_h][_k - 1] + 2.0)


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
    """プロジェクトのファイル(.kicad_pro)。ネットクラス: Default 0.25mm、
    Power 0.5mm(VBUS・VBUS_F・GND・電池の線(BAL)・シャントの逃がす電流の線(A_C1 など))"""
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
            ],
            "meta": {"version": 3},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [
                {"netclass": "Power", "pattern": "GND"},
                {"netclass": "Power", "pattern": "/VBUS"},
                {"netclass": "Power", "pattern": "/VBUS_F"},
                {"netclass": "Power", "pattern": "/A_BAL*"},
                {"netclass": "Power", "pattern": "/B_BAL*"},
                {"netclass": "Power", "pattern": "/A_C?"},
                {"netclass": "Power", "pattern": "/B_C?"},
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
        # 0603 の小さな部品は詰めて並べているので、番号はシルクではなく組み立て図の層(F.Fab)に書く
        if "0603" in fp_name:
            fp.Reference().SetLayer(pcbnew.F_Fab)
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
