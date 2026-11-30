"""充電器(KOGUMA-Mk4_Charger)の基板を作るスクリプト(2026-11-29)

回路図(gen_charger_sch.py で作ったもの)から kicad-cli でネットリストを書き出し、
1. 部品を置き、外形・取り付けの穴・シルクの文字を書く(配線は route_charger_pcb.py)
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
BOARD_W = 84.0
BOARD_H = 36.0
ORIGIN_X = 100.0
ORIGIN_Y = 100.0

# 充電 IC の位置と、シャントの行の y(セル 1〜3)
CHARGER_X = 25.0
CHARGER_Y = 14.0
SHUNT_X0 = 34.0
SHUNT_Y = [5.5, 15.0, 24.5]


def placements():
    """部品の位置: {部品: (x, y, 回転°)}。x・y は基板の左上からの mm、回転は反時計回り"""
    spots = {}
    # USB-C の入力(左の縁の真ん中)。J1 の口は左を向く(270°)。口の面を基板の縁から 0.4mm 外へ出す
    # (外形の誤差で基板が前に出ても、プラグが奥まで入るように)
    spots["J1"] = (3.25, 16.0, 270)
    spots["U3"] = (12.5, 16.0, 0)
    spots["C1"] = (12.5, 12.0, 0)
    spots["R1"] = (16.3, 15.0, 0)
    spots["D1"] = (11.5, 7.5, 0)
    spots["F1"] = (13.8, 3.6, 0)
    spots["R2"] = (12.5, 24.0, 0)
    spots["D3"] = (12.5, 26.6, 0)
    spots["D2"] = (12.5, 29.3, 180)
    # テスト用のパッド: TP1 = VBUS_F、TP2 = GND、TP3 = PROG(充電の電流 = V(PROG) × 250 / 1.5kΩ)
    spots["TP1"] = (16.8, 21.0, 0)
    spots["TP2"] = (16.8, 23.6, 0)
    # TP3 は R109(10kΩ)を通して PROG を測る。R109 と TP3 は USB-C と HUSB238 の下
    spots["TP3"] = (11.2, 19.6, 0)
    spots["R109"] = (13.8, 19.6, 180)
    # LTC4079 の左(1〜5 番: IN・EN・PROG)のまわりに C101・R101・R102・R103、右(6〜10 番: TIMER・FB・BAT)に R104・R105。
    # C102(BAL3 のコンデンサ)は IC の上(右に置くと BAL3 の線が FB・FBG の線と交差する)。
    # C103(TIMER)は 6 番の真下。270° 回して TIMER の足を上(6 番の側)に向ける(TIMER の線が IC の下を横切って、
    # 裏のパッドと下のビアの間の表の GND を切らないように)。R106・D101(充電中の LED)はその右下
    cx = CHARGER_X
    cy = CHARGER_Y
    spots["U100"] = (cx, cy, 0)
    spots["C101"] = (cx - 4.4, cy - 3.6, 0)
    spots["R101"] = (cx - 4.2, cy - 1.8, 0)
    # R102・R103 は 180° 回して、信号(EN・PROG)の足を IC の側に、GND の足を外側にする
    spots["R102"] = (cx - 4.2, cy, 180)
    spots["R103"] = (cx - 4.2, cy + 1.8, 180)
    spots["R104"] = (cx + 4.2, cy - 3.6, 0)
    spots["R105"] = (cx + 4.2, cy - 1.8, 0)
    spots["C102"] = (cx + 0.8, cy - 3.6, 0)
    spots["C103"] = (cx + 1.9, cy + 3.6, 270)
    spots["R106"] = (cx + 4.6, cy + 4.4, 270)
    spots["D101"] = (cx + 2.2, cy + 6.9, 0)
    # 基板の温度: R107 は LTC4079 の 4・5 番(NTCBIAS・NTC)のそば。R108 は TH1 の左
    spots["R107"] = (cx - 4.2, cy + 3.6, 0)
    # TH1 はシャントの 2 行目と 3 行目の間(PNP のタブと 2512 の近く。熱いセルがどれでも届きやすい真ん中)
    spots["TH1"] = (SHUNT_X0 + 16.3, (SHUNT_Y[1] + SHUNT_Y[2]) / 2, 0)
    spots["R108"] = (SHUNT_X0 + 12.9, (SHUNT_Y[1] + SHUNT_Y[2]) / 2, 0)
    # 過電圧の見張りの先の FET(Q201 は EN を下げる)は、充電 IC の左上の空いている所
    spots["Q201"] = (22.6, 5.6, 0)
    # 入力のスイッチ(Q205: VBUS_F → LTC4079 の IN。見張りが働くと切る)と、そのゲートの Q206・R209・R210 は Q201 の右
    spots["Q205"] = (26.6, 5.6, 0)
    spots["Q206"] = (30.5, 5.6, 0)
    spots["R209"] = (25.3, 8.3, 0)
    spots["R210"] = (28.4, 8.3, 0)
    # C206(Q204 のゲートとソースの間)は Q204 の左
    spots["C206"] = (20.3, 26.0, 90)
    # ラッチ(止まったままにする回路)は充電 IC の下。OVP の赤の LED(D201)は下の縁の近く
    spots["Q204"] = (23.2, 26.0, 0)
    spots["Q203"] = (27.6, 26.0, 0)
    spots["R208"] = (22.0, 29.4, 0)
    spots["R207"] = (25.0, 29.4, 0)
    spots["C205"] = (28.0, 29.4, 0)
    spots["R205"] = (31.0, 29.4, 0)
    # 下の列: 左から R206(VBUS_F から)→ D201(OVP の LED、アノードを左)→ D202(OVP は右の U200 から来る)。
    # VBUS_F は左から、OVP は右から来るので、2 本が交差しない
    spots["R206"] = (24.0, 32.4, 0)
    spots["D201"] = (27.0, 32.4, 180)
    spots["D202"] = (31.6, 32.4, 0)
    # シャント(セル 1〜3 を上から)。左から 分圧 → TLV431 → ベースの抵抗 → PNP → 逃がす抵抗 2 本 → コンデンサ → ダンパ
    for k in [1, 2, 3]:
        n = f"1{k}"
        x0 = SHUNT_X0
        y = SHUNT_Y[k - 1]
        spots[f"R{n}1"] = (x0, y - 0.9, 0)
        spots[f"R{n}2"] = (x0, y + 0.9, 0)
        spots[f"U{n}0"] = (x0 + 4.2, y, 0)
        # R1k4 は 180° 回す(TLV431 の 2 番とまっすぐつながる)
        spots[f"R{n}4"] = (x0 + 8.2, y - 0.9, 180)
        spots[f"R{n}3"] = (x0 + 8.2, y + 0.9, 0)
        spots[f"Q{n}0"] = (x0 + 14.0, y, 0)
        spots[f"R{n}5"] = (x0 + 22.0, y - 2.0, 0)
        spots[f"R{n}6"] = (x0 + 22.0, y + 2.0, 0)
        spots[f"C{n}1"] = (x0 + 27.5, y, 90)
        spots[f"C{n}2"] = (x0 + 29.6, y - 1.6, 90)
        spots[f"R{n}7"] = (x0 + 29.6, y + 1.9, 90)
        # シャントが流れていると点く LED と、その抵抗(右の端)
        spots[f"R{n}8"] = (x0 + 32.0, y - 1.6, 90)
        spots[f"D{n}1"] = (x0 + 32.0, y + 1.6, 90)
    # 電池のバランス端子(右の縁)。1 番(GND、−)が上。ヒューズ F4・F3・F2 は 2・3・4 番の左に並べる
    spots["J2"] = (80.0, 11.25, 270)
    spots["F4"] = (73.4, 13.75, 180)
    spots["F3"] = (73.4, 16.25, 180)
    spots["F2"] = (73.4, 18.75, 180)
    # 0Ω(BAL と SNS を分ける所)はヒューズの出口(左のパッド)のすぐ左。180° 回して BAL の側をヒューズに向ける
    spots["R301"] = (69.6, 13.75, 180)
    spots["R302"] = (69.6, 16.25, 180)
    spots["R303"] = (69.6, 18.75, 180)
    # R304(FB 用の 0Ω)は R303 の下
    spots["R304"] = (69.6, 20.6, 180)
    # 過電圧の見張り(U200)は J2 の下(BAL1〜BAL3 がヒューズのすぐあとで取れる)。
    # 180° 回して OUT(8 番)を左下へ。左に V1・V2 の RC、右に VDD・V3 の RC、上に V3〜V2 のコンデンサ
    ux = 75.5
    uy = 24.5
    spots["U200"] = (ux, uy, 180)
    spots["C202"] = (ux - 0.9, uy - 2.6, 180)
    # R202・R201 は 180° 回して、BAT_P の足を右(J2 の 4 番の真下)に向ける(表だけでまっすぐ下ろせる)。R201 は 1206
    spots["R202"] = (ux + 4.5, uy - 1.9, 180)
    spots["R201"] = (ux + 4.8, uy + 0.1, 180)
    spots["C201"] = (ux + 4.5, uy + 2.4, 0)
    spots["R203"] = (ux - 5.3, uy - 1.9, 180)
    spots["C203"] = (ux - 5.3, uy - 0.3, 0)
    spots["R204"] = (ux - 5.3, uy + 1.3, 180)
    spots["C204"] = (ux - 5.3, uy + 2.9, 0)
    # 取り付けの穴(M3)
    spots["H1"] = (4.0, 4.0, 0)
    spots["H2"] = (80.0, 4.0, 0)
    spots["H3"] = (4.0, 32.0, 0)
    spots["H4"] = (80.0, 32.0, 0)
    return spots


# シルクの文字(基板の上に書く。KiCad の線の字は日本語が出ないので英語で書く)
SILK_TEXTS = [
    ("KOGUMA-Mk4 3S CHARGER", 50.0, 31.0, 1.0),
    ("3S LiPo ONLY / CELLS 3.0-4.2V", 50.0, 33.2, 1.0),
    # D1 の枠の線にかからないように、少し下に
    ("USB-C PD 15V", 6.6, 9.7, 1.0),
    ("15V", 16.6, 29.3, 1.0),
    ("CHG", 24.2, 20.9, 1.0),
    ("VIN", 19.0, 21.0, 1.0),
    ("GND", 19.1, 23.6, 1.0),
    ("PROG", 11.2, 21.2, 1.0),
    ("OVP", 27.0, 34.3, 1.0),
    ("SHUNT", 66.0, 31.0, 1.0),
    # JLC が注文の番号を刷る場所(注文の画面で「Specify a location」を選ぶ)
    # JLC がこの字を注文の番号に置きかえるので、大きさは 0.8mm のまま(1.0mm にすると R118 のパッドと H2 の穴にかかる)
    ("JLCJLCJLCJLC", 71.0, 2.4, 0.8),
    # J2 の 1 番の印(XH の本体の上の外。本体の下に書くと、付けたあと見えない)
    ("1:-", 80.0, 7.2, 1.0),
    # シャントの赤の LED がどのセルか
    ("S1", SHUNT_X0 + 32.0, SHUNT_Y[0] + 4.4, 1.0),
    ("S2", SHUNT_X0 + 32.0, SHUNT_Y[1] + 4.4, 1.0),
    ("S3", SHUNT_X0 + 32.0, SHUNT_Y[2] + 4.4, 1.0),
]


# 部品の番号(シルク)の位置を変えるもの: {部品: (x, y)}
# J2 は、そのままだと番号が基板の右の縁の外に出る(JLC で切れる)ので、「1:-」の右に
# U100 は上だと C102 と U100 の枠の線にかかるので、下に
REFERENCE_SPOTS = {"D3": (16.6, 26.6), "J2": (82.6, 7.2), "U100": (23.8, 16.9)}
for _k in [1, 2, 3]:
    # 逃がす抵抗(2512)の番号は、上下の行と重ならないように部品の真ん中(パッドのない所)に
    REFERENCE_SPOTS[f"R1{_k}5"] = (SHUNT_X0 + 22.0, SHUNT_Y[_k - 1] - 2.0)
    REFERENCE_SPOTS[f"R1{_k}6"] = (SHUNT_X0 + 22.0, SHUNT_Y[_k - 1] + 2.0)


# まわりの銅(GND のベタなど)から広く離すパッド: {(部品, ピン): 離す mm}。
# J2 の 2〜4 番はヒューズの前の電池の線。穴の部品で手ではんだ付けするので、GND のベタとのブリッジで電池をショートしないように
WIDE_CLEARANCE_PADS = {("J2", "2"): 0.6, ("J2", "3"): 0.6, ("J2", "4"): 0.6}

# GND のベタにじかにつなぐパッド(熱を逃がしたいもの。USB-C の GND は細くてスポークが 1 本しか付かないので、じかに)。
# ほかのパッドはサーマル(スポーク 2〜4 本)でつなぐ。
# 0603 などの小さい部品を大きなベタにじかにつなぐと、リフローで片側だけ遅く溶けて部品が立つことがあるため
FULL_CONNECTION_PADS = [("U100", "11"), ("U3", "11"), ("U200", "9"), ("R115", "2"), ("R116", "2"),
                        ("J1", "A1"), ("J1", "A12"), ("J1", "B1"), ("J1", "B12")]


def mm(value):
    """mm → KiCad の内部の単位"""
    return pcbnew.FromMM(value)


def point(x, y):
    """基板の左上からの mm → KiCad の座標"""
    return pcbnew.VECTOR2I(mm(ORIGIN_X + x), mm(ORIGIN_Y + y))


def net_blocks(text):
    """ネットリストの中の (net ...) を 1 つずつ取り出す: [(ネットの名前, 中身の文字列)]。
    かっこの数を数えて終わりを探す(最後のネットは改行なしで閉じかっこが続くので、正規表現だけでは取りこぼす)"""
    blocks = []
    start = text.find("(net (code ")
    while start >= 0:
        depth = 0
        i = start
        while True:
            if text[i] == "(":
                depth = depth + 1
            elif text[i] == ")":
                depth = depth - 1
                if depth == 0:
                    break
            i = i + 1
        block = text[start:i + 1]
        name = re.search(r'\(name "([^"]*)"\)', block).group(1)
        blocks.append((name, block))
        start = text.find("(net (code ", i)
    return blocks


def read_netlist():
    """kicad-cli で回路図からネットリストを書き出して読む。
    返すもの: 部品の一覧 [(参照, 値, 足の形, 記号の uuid, LCSC の番号)]、ネット {ネットの名前: [(参照, ピン)]}"""
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "charger.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, SCH], check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            text = f.read()
    parts = []
    for comp in re.finditer(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)\s*\(footprint "([^"]*)"\)(.*?)\(tstamps "([0-9a-f-]{36})"\)', text, re.S):
        # LCSC の番号(記号の「LCSC」の欄)。なければ空
        lcsc = ""
        field = re.search(r'\(field \(name "LCSC"\) "([^"]*)"\)', comp.group(4))
        if field:
            lcsc = field.group(1)
        parts.append((comp.group(1), comp.group(2), comp.group(3), comp.group(5), lcsc))
    nets = {}
    for name, block in net_blocks(text):
        nodes = re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', block)
        nets[name] = nodes
    return parts, nets


def write_project():
    """プロジェクトのファイル(.kicad_pro)。ネットクラス: Default 0.25mm、
    Power 0.5mm(VBUS・VBUS_F・GND・電池の線(BAL)・シャントの逃がす電流の線(S1_C など))"""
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
                # Battery: ヒューズの前の電池の線(J2 → ヒューズ・見張りの入力)。ほかの銅から 0.45mm 離す。
                # 流れるのは充電の 0.2A とシャントの電流くらい(0.25mm で足りる)
                {"name": "Battery", "clearance": 0.45, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3,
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
                {"netclass": "Power", "pattern": "/BAL*"},
                {"netclass": "Power", "pattern": "/S?_C"},
                {"netclass": "Battery", "pattern": "/BAT_*"},
                {"netclass": "Power", "pattern": "/IN_SW"},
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


def thicken_silk_lines(fp):
    """足の形のシルクの線(LED のカソードの印、SOT-23 の 1 番の印など)を、JLC の最小の 0.15mm より細ければ 0.15mm にする。
    ライブラリの線は 0.12mm で、かすれると向きを確かめられない(7 回目のレビュー)"""
    for item in fp.GraphicalItems():
        if item.GetLayer() != pcbnew.F_SilkS:
            continue
        # 字(FP_TEXT)は太さの決め方が違うので、線と形だけ
        if item.GetClass() == "FP_TEXT":
            continue
        if item.GetWidth() < mm(0.15):
            item.SetWidth(mm(0.15))


def remove_silk_outside_board(fp):
    """足の形のシルクの線のうち、基板の縁(x = 0)より外にかかるものを消す(USB-C は縁から外へ出すため)"""
    for item in list(fp.GraphicalItems()):
        if item.GetLayer() != pcbnew.F_SilkS:
            continue
        box = item.GetBoundingBox()
        if pcbnew.ToMM(box.GetX()) < ORIGIN_X + 0.2:
            fp.Remove(item)


def change_ep_paste(fp):
    """LTC4079 の裏のパッドのはんだのペーストの窓を、真ん中の 1 列のビア(x = 0)から外した、左右の縦長 2 本にする。
    (KiCad の足の形の窓は 4 枚で、ビアの穴の上にかかり、はんだがビアに吸われて裏のパッドのはんだが足りなくなる)
    窓は 0.5 × 2.1mm を x = ±0.5mm に(裏のパッド 1.65 × 2.38mm の約 53%)"""
    # 今のペーストだけのパッド(番号なし)を消す
    for pad in list(fp.Pads()):
        if pad.GetNumber() == "" and pad.IsOnLayer(pcbnew.F_Paste) and not pad.IsOnLayer(pcbnew.F_Cu):
            fp.Remove(pad)
    for dx in [-0.5, 0.5]:
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        pad.SetShape(pcbnew.PAD_SHAPE_RECT)
        pad.SetSize(pcbnew.VECTOR2I(mm(0.5), mm(2.1)))
        layers = pcbnew.LSET()
        layers.AddLayer(pcbnew.F_Paste)
        pad.SetLayerSet(layers)
        pad.SetNumber("")
        # 足の形の中の位置(SetPos0)と、基板の上の位置(SetPosition)の両方を書く(U100 は回していない)
        pad.SetPos0(pcbnew.VECTOR2I(mm(dx), 0))
        pad.SetPosition(pcbnew.VECTOR2I(fp.GetPosition().x + mm(dx), fp.GetPosition().y))
        fp.Add(pad)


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
    for ref, value, footprint_id, symbol_uuid, lcsc in parts:
        lib, fp_name = footprint_id.split(":")
        # このプロジェクト用の足の形(BQ7718)はプロジェクトの中の .pretty から読む
        folder = os.path.join(FOOTPRINTS, lib + ".pretty")
        if lib == NAME:
            folder = os.path.join(HERE, lib + ".pretty")
        fp = pcbnew.FootprintLoad(folder, fp_name)
        if fp is None:
            raise RuntimeError(f"{ref} の足の形 {footprint_id} が見つからない")
        fp.SetFPID(pcbnew.LIB_ID(lib, fp_name))
        fp.SetReference(ref)
        fp.SetValue(value)
        # LCSC の番号を足の形にも入れる(JLC の BOM と、KiCad の「回路図から基板を更新」で差が出ないように)
        if lcsc:
            fp.SetProperty("LCSC", lcsc)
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
            if key in FULL_CONNECTION_PADS:
                pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            if key in WIDE_CLEARANCE_PADS:
                pad.SetLocalClearance(mm(WIDE_CLEARANCE_PADS[key]))
            # J2 の穴は 1.0mm(足の形は 0.95mm)。XH のピンは 0.64mm 角(対角 0.905mm)で、JLC の穴の誤差(±0.08mm)で
            # きつくならないように。JST のデータシート(XH_JST.pdf の 1 ページ)の推奨は 3 ピン以上で φ0.9(+0.1/−0)で、1.0mm はその上の端
            if ref == "J2":
                pad.SetDrillSize(pcbnew.VECTOR2I(mm(1.0), mm(1.0)))
            # 0603・0805 の小さな部品は、熱のためのベタ(S?_C・BAL1・BAL2。じかにつなぐ設定)の中でもサーマルにする
            if "0603" in fp_name or "0805" in fp_name:
                pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        # 部品の番号(シルク)は JLC の最小の高さ 1.0mm・太さ 0.15mm(これより小さいと読めないことがある、と JLC の製造の能力のページ)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(1.0), mm(1.0)))
        fp.Reference().SetTextThickness(mm(0.15))
        thicken_silk_lines(fp)
        # 取り付けの穴・テスト用のパッドの番号は出さない(テスト用のパッドは「VIN」などの字がある)
        if ref.startswith("H") or ref.startswith("TP"):
            fp.Reference().SetVisible(False)
        # 0603 などの小さな部品と、ヒューズ・D202・R201 は詰めて並べているので、番号はシルクではなく組み立て図の層(F.Fab)に書く
        if "0603" in fp_name or "0805" in fp_name or ref.startswith("F") or ref in ["D202", "R201"]:
            put_reference_on_fab(fp)
        # 組み立て図(F.Fab)には番号だけを出す。値(「10k」など)は部品表にあり、出すと隣の部品の上に乗って読みにくい
        fp.Value().SetVisible(False)
        # SOT-23 の番号は、1.0mm にすると 1 番の印(三角)にかかるので、0.3mm 上へ
        if "SOT-23" in fp_name:
            ref_position = fp.Reference().GetPosition()
            fp.Reference().SetPosition(pcbnew.VECTOR2I(ref_position.x, ref_position.y - mm(0.3)))
        if ref in REFERENCE_SPOTS:
            rx, ry = REFERENCE_SPOTS[ref]
            fp.Reference().SetPosition(point(rx, ry))
        if ref == "J1":
            remove_silk_outside_board(fp)
        if ref == "U100":
            change_ep_paste(fp)

    add_outline(board)
    add_silk_texts(board)
    pcbnew.SaveBoard(PCB, board)


def put_reference_on_fab(fp):
    """部品の番号を組み立て図の層(F.Fab)の、部品の真ん中に小さく(0.5mm)書く。
    部品は 2.5mm ごとに詰まっているので、枠の外に書くと隣の部品の上に乗り、どれの番号かわからなくなる(6 回目のレビュー)。
    ライブラリが真ん中に書いている番号(${REFERENCE}。0603 では 0.4mm)は、二重にならないように隠す"""
    reference = fp.Reference()
    reference.SetLayer(pcbnew.F_Fab)
    reference.SetTextSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5)))
    reference.SetTextThickness(mm(0.08))
    reference.SetPosition(fp.GetPosition())
    for item in fp.GraphicalItems():
        # KiCad 7 では、足の形の中の字は FP_TEXT という種類
        if item.GetClass() == "FP_TEXT" and item.GetText() == "${REFERENCE}":
            item.SetVisible(False)


def run_drc():
    """DRC を走らせ、結果を表示する"""
    board = pcbnew.LoadBoard(PCB)
    with tempfile.TemporaryDirectory() as folder:
        report = os.path.join(folder, "drc.rpt")
        pcbnew.WriteDRCReport(board, report, pcbnew.EDA_UNITS_MILLIMETRES, True)
        with open(report, encoding="utf-8") as f:
            text = f.read()
    # 報告を「[種類]」ごとの塊に分け、エラーは中身まで、注意(warning)は数だけ表示する
    blocks = []
    for line in text.splitlines():
        if line.startswith("["):
            blocks.append([line])
        elif line.startswith("**"):
            if line.startswith("** Found"):
                print(line)
        elif blocks:
            blocks[-1].append(line)
    warnings = {}
    errors = 0
    for block in blocks:
        kind = block[0].split("]")[0] + "]"
        if "Severity: error" in "\n".join(block):
            errors = errors + 1
            print("\n".join(block))
        else:
            warnings[kind] = warnings.get(kind, 0) + 1
    print(f"DRC: エラー {errors} 件")
    for kind in sorted(warnings):
        print(f"  注意 {kind}: {warnings[kind]} 件")


def main():
    parts, nets = read_netlist()
    place(parts, nets)
    # pcbnew.SaveBoard は .kicad_pro を既定の中身で書きかえるので、ネットクラスはそのあとに書く
    write_project()
    run_drc()


if __name__ == "__main__":
    sys.exit(main())
