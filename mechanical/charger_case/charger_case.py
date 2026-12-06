"""充電器の基板(hardware/kicad/KOGUMA-Mk4_Charger、84 × 36mm)のケース。CadQuery で作る。

形: 下の箱(tray)と、ふた(lid)の 2 つ。基板を下の箱の柱とふたの柱ではさみ、
下から M3 × 10 のねじ 4 本で、下の箱 → 基板の穴 → ふたの柱(下穴 φ2.5 にねじ込む)と留める。

- 左の壁: USB-C の口(プラグの太い所も入る大きさ)
- ふた: J2(電池のバランス端子)の上を開け、上からプラグを挿す。LED(15V・CHG・OVP・S1〜S3)の上に穴、
  テスト用のパッド(VIN・GND・PROG)の上にテスターの棒を入れる穴。字は彫る
- 熱: シャント(2512・PNP)と LTC4079 の上のふたと、シャントの下の底にすき間(スリット)を開け、
  下から入った空気が上へ抜けるようにする(シャント 1 つで最大 0.9W、LTC4079 は 1〜1.5W)

座標 [mm]: x は KiCad と同じ(基板の左の縁が 0、右へ +)。y は KiCad の y の符号を変えたもの
(基板の上の縁が 0、下の縁が −36。上から見た絵が KiCad と同じ向きになる)。z は基板の下の面が 0。

使い方(リポジトリの一番上で): python3 mechanical/charger_case/charger_case.py
→ charger_case_tray_v1.step/.stl、charger_case_lid_v1.step/.stl、charger_case_v1.png
(CadQuery と matplotlib が要る: pip install cadquery matplotlib)
"""

import os

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "v1"

# ---- 基板(KiCad の座標。docs/charger.md の 5 章、gen_charger_pcb.py と同じ) ----
BOARD_W = 84.0          # 基板の横 [mm]
BOARD_H = 36.0          # 基板の縦 [mm]
BOARD_T = 1.6           # 基板の厚さ [mm]
HOLES = [(4.0, 4.0), (80.0, 4.0), (4.0, 32.0), (80.0, 32.0)]   # M3 の穴(H1〜H4)の中心

# ---- ケースの寸法 [mm] ----
WALL = 2.0              # 横の壁の厚さ
FLOOR = 2.0             # 底の厚さ
TOP = 2.0               # ふたの上の板の厚さ
GAP = 0.4               # 基板の縁と壁の内側のすき間(右・上・下)
GAP_LEFT = 1.3          # 左のすき間。USB-C が基板の縁から 0.4mm 出て、足の形の外形は 0.9mm 出ているため
UNDER = 5.0             # 基板の下の面から底の上の面まで(J2・USB-C の足が下に出る。はんだの山も入る)
ABOVE = 5.0             # 基板の上の面から、ふたの裏まで(USB-C の高さ 3.2mm がいちばん高い。J2 はふたの穴から出る)
CORNER_R = 3.0          # 外の角の丸め

BOSS_R = 3.0            # ふたの柱の半径(基板の表の、穴のまわりの部品の外形(半径 3.45mm)の中に収まる)
TRAY_BOSS_R = 4.0       # 下の箱の柱の半径。ねじの頭のくぼみ(φ6.5)より太くする(細いと、くぼみで柱が底から切れる)。基板の裏の穴のまわりには部品がない
SCREW_CLEAR_D = 3.4     # 下の箱の、ねじが通る穴
SCREW_PILOT_D = 2.5     # ふたの柱の下穴(M3 のねじを直接ねじ込む)
HEAD_D = 6.5            # ねじの頭が入る、底の下からのくぼみ(なべ小ねじ M3 の頭 φ5.5)
HEAD_DEPTH = 2.5        # くぼみの深さ

# z の高さ(基板の下の面が 0)
Z_FLOOR_BOTTOM = -UNDER - FLOOR       # ケースのいちばん下
Z_FLOOR_TOP = -UNDER                  # 底の上の面
Z_BOARD_TOP = BOARD_T                 # 基板の上の面。下の箱とふたの分かれ目
Z_LID_INSIDE = BOARD_T + ABOVE        # ふたの裏
Z_LID_TOP = BOARD_T + ABOVE + TOP     # ケースのいちばん上

# 壁の内側の線(x0..x1、y0..y1。y は上の縁が 0 で、下へ −)
INNER_X0 = -GAP_LEFT
INNER_X1 = BOARD_W + GAP
INNER_Y_TOP = GAP
INNER_Y_BOTTOM = -BOARD_H - GAP

# ---- 穴の位置(KiCad の座標。基板から読んだ値) ----
# USB-C(J1): 口の真ん中は y 16.0。口は 8.94 × 3.26mm で、基板の上の面から約 1.6mm の高さ
USB_Y_KICAD = 16.0
USB_OPEN_W = 12.5       # 壁の穴の幅(プラグの太い所 約 12mm が入る)
USB_OPEN_H = 7.5        # 壁の穴の高さ(プラグの太い所 約 6.5mm)
USB_CENTER_Z = BOARD_T + 1.6

# J2(XH 4 ピン、縦): 足の形の外形 x 76.07〜82.88、y 8.28〜21.72。プラグを上から挿すので、ふたを開ける
J2_X0, J2_X1 = 76.07, 82.88
J2_Y0, J2_Y1 = 8.28, 21.72
J2_MARGIN = 0.6

# LED: (x, y, 彫る字)。字は LED の右に置く
LED_HOLE_D = 2.2
LEDS = [
    (12.5, 29.3, "15V"),     # D2(白)
    (27.2, 20.9, "CHG"),     # D101(赤)
    (27.0, 32.4, "OVP"),     # D201(赤)
    (66.0, 7.1, "S1"),       # D111
    (66.0, 16.6, "S2"),      # D121
    (66.0, 26.1, "S3"),      # D131
]

# テスト用のパッド: (x, y, 彫る字)。テスターの棒を入れる。TP1 と TP2 は 2.6mm しか離れていないので、穴は φ1.8
TP_HOLE_D = 1.8
TEST_POINTS = [
    (16.8, 21.0, "VIN"),     # TP1
    (16.8, 23.6, "GND"),     # TP2
    (11.2, 19.6, "PROG"),    # TP3
]

# 熱を逃がすスリット: (x0, x1, y0, y1)。この四角の中に、y の向きに長いスリットを並べる
SLOT_W = 1.6            # スリットの幅
SLOT_PITCH = 3.2        # スリットの間隔
VENT_SHUNT = (43.5, 61.5, 2.0, 29.0)    # シャント(PNP x 45〜50、2512 x 52〜60)の上。下の字の行(y 31〜33)は避ける
VENT_LTC = (21.0, 29.5, 10.5, 17.5)     # LTC4079(U100、x 22〜27、y 12〜16)の上

TEXT_DEPTH = 0.5        # 字を彫る深さ
TEXT_SIZE = 2.6         # 字の高さ


def k(x, y):
    """KiCad の座標 (x, y) を、このケースの座標(y の符号を変える)にする"""
    return (x, -y)


def box_between(x0, x1, y0, y1, z0, z1):
    """x0..x1、y0..y1、z0..z1 の直方体"""
    return (cq.Workplane("XY")
            .box(x1 - x0, y1 - y0, z1 - z0, centered=False)
            .translate((x0, y0, z0)))


def rounded_box(x0, x1, y0, y1, z0, z1, radius):
    """縦の角を丸めた直方体"""
    body = box_between(x0, x1, y0, y1, z0, z1)
    return body.edges("|Z").fillet(radius)


def outer_shell(z0, z1):
    """外の形(壁の外側)を z0..z1 の高さで作る"""
    return rounded_box(INNER_X0 - WALL, INNER_X1 + WALL, INNER_Y_BOTTOM - WALL, INNER_Y_TOP + WALL,
                       z0, z1, CORNER_R)


def inner_space(z0, z1):
    """壁の内側(くり抜く所)を z0..z1 の高さで作る"""
    return rounded_box(INNER_X0, INNER_X1, INNER_Y_BOTTOM, INNER_Y_TOP, z0, z1, CORNER_R - WALL + 0.5)


def cylinder(x, y, z0, z1, radius):
    """(x, y) を中心に、z0 から z1 までの円柱(x, y はケースの座標)"""
    return (cq.Workplane("XY").workplane(offset=z0).center(x, y)
            .circle(radius).extrude(z1 - z0))


def usb_opening():
    """左の壁の USB-C の穴(下の箱とふたの両方から切る)"""
    x0 = INNER_X0 - WALL - 1.0
    x1 = INNER_X0 + 0.5
    cx, cy = k(0, USB_Y_KICAD)
    opening = box_between(x0, x1, cy - USB_OPEN_W / 2, cy + USB_OPEN_W / 2,
                          USB_CENTER_Z - USB_OPEN_H / 2, USB_CENTER_Z + USB_OPEN_H / 2)
    # 穴の 4 つの角を丸める(x の向きの辺)
    return opening.edges("|X").fillet(1.5)


def slots(area, z0, z1):
    """area(x0, x1, y0, y1。KiCad の座標)の中に、y の向きに長いスリットを並べる"""
    x0, x1, y0, y1 = area
    cut = None
    x = x0 + SLOT_W / 2
    while x <= x1 - SLOT_W / 2:
        top_x, top_y = k(x, y0)
        bottom_x, bottom_y = k(x, y1)
        slot = (cq.Workplane("XY").workplane(offset=z0)
                .center(x, (top_y + bottom_y) / 2)
                .slot2D(y1 - y0, SLOT_W, angle=90)
                .extrude(z1 - z0))
        if cut is None:
            cut = slot
        else:
            cut = cut.union(slot)
        x = x + SLOT_PITCH
    return cut


def engrave(body, text, x, y, z_top, size, halign="left"):
    """上の面(高さ z_top)に字を彫る。(x, y) は字の左の真ん中(halign="center" なら字の真ん中)"""
    letters = (cq.Workplane("XY").workplane(offset=z_top - TEXT_DEPTH)
               .center(x, y)
               .text(text, size, TEXT_DEPTH + 0.1, halign=halign, valign="center", combine=False))
    return body.cut(letters)


def make_tray():
    """下の箱: 底と、基板の上の面までの壁と、基板を下から支える柱 4 本"""
    tray = outer_shell(Z_FLOOR_BOTTOM, Z_BOARD_TOP)
    tray = tray.cut(inner_space(Z_FLOOR_TOP, Z_BOARD_TOP + 1.0))
    for hole_x, hole_y in HOLES:
        x, y = k(hole_x, hole_y)
        # 柱(底の上から基板の下の面まで)
        tray = tray.union(cylinder(x, y, Z_FLOOR_TOP - 0.1, 0.0, TRAY_BOSS_R))
        # ねじが通る穴と、底の下のねじの頭のくぼみ
        tray = tray.cut(cylinder(x, y, Z_FLOOR_BOTTOM - 1.0, 1.0, SCREW_CLEAR_D / 2))
        tray = tray.cut(cylinder(x, y, Z_FLOOR_BOTTOM - 1.0, Z_FLOOR_BOTTOM + HEAD_DEPTH, HEAD_D / 2))
    tray = tray.cut(usb_opening())
    # シャントの下の底のスリット(空気の入り口)
    tray = tray.cut(slots(VENT_SHUNT, Z_FLOOR_BOTTOM - 1.0, Z_FLOOR_TOP + 1.0))
    return tray


def make_lid():
    """ふた: 上の板と、基板の上の面からの壁と、基板を上から押さえる柱 4 本(ねじの下穴)"""
    lid = outer_shell(Z_BOARD_TOP, Z_LID_TOP)
    lid = lid.cut(inner_space(Z_BOARD_TOP - 1.0, Z_LID_INSIDE))
    for hole_x, hole_y in HOLES:
        x, y = k(hole_x, hole_y)
        lid = lid.union(cylinder(x, y, Z_BOARD_TOP, Z_LID_INSIDE + 0.1, BOSS_R))
        # ねじの下穴(上の板までは開けない)
        lid = lid.cut(cylinder(x, y, Z_BOARD_TOP - 1.0, Z_LID_INSIDE, SCREW_PILOT_D / 2))
    lid = lid.cut(usb_opening())
    # J2 の上の穴(プラグを上から挿す)
    x0, y0 = k(J2_X0 - J2_MARGIN, J2_Y0 - J2_MARGIN)
    x1, y1 = k(J2_X1 + J2_MARGIN, J2_Y1 + J2_MARGIN)
    j2_hole = box_between(x0, x1, y1, y0, Z_LID_INSIDE - 1.0, Z_LID_TOP + 1.0).edges("|Z").fillet(0.8)
    lid = lid.cut(j2_hole)
    # LED とテスト用のパッドの上の穴と字
    for led_x, led_y, label in LEDS:
        x, y = k(led_x, led_y)
        lid = lid.cut(cylinder(x, y, Z_LID_INSIDE - 1.0, Z_LID_TOP + 1.0, LED_HOLE_D / 2))
        lid = engrave(lid, label, x + 2.0, y, Z_LID_TOP, TEXT_SIZE)
    for tp_x, tp_y, label in TEST_POINTS:
        x, y = k(tp_x, tp_y)
        lid = lid.cut(cylinder(x, y, Z_LID_INSIDE - 1.0, Z_LID_TOP + 1.0, TP_HOLE_D / 2))
    # テスト用のパッドの字: VIN・GND は穴の右、PROG は穴の左
    x, y = k(16.8, 21.0)
    lid = engrave(lid, "VIN", x + 1.6, y + 0.3, Z_LID_TOP, 2.0)
    x, y = k(16.8, 23.6)
    lid = engrave(lid, "GND", x + 1.6, y - 0.3, Z_LID_TOP, 2.0)
    x, y = k(11.2, 19.6)
    lid = engrave(lid, "PROG", x - 1.4, y, Z_LID_TOP, 2.0, halign="right")
    # 熱を逃がすスリット(シャントと LTC4079 の上)
    lid = lid.cut(slots(VENT_SHUNT, Z_LID_INSIDE - 1.0, Z_LID_TOP + 1.0))
    lid = lid.cut(slots(VENT_LTC, Z_LID_INSIDE - 1.0, Z_LID_TOP + 1.0))
    # J2 の 1 番(電池の −)の印と、名前・注意
    x, y = k(79.5, 6.2)
    lid = engrave(lid, "1:-", x, y, Z_LID_TOP, 2.2, halign="center")
    x, y = k(6.0, 7.5)
    lid = engrave(lid, "USB-C PD 15V", x, y, Z_LID_TOP, 2.2)
    # 下の行の字(OVP の字の右から。上はシャントのスリット)
    x, y = k(52.0, 32.2)
    lid = engrave(lid, "KOGUMA-Mk4 3S CHARGER", x, y, Z_LID_TOP, 2.0, halign="center")
    x, y = k(52.0, 35.2)
    lid = engrave(lid, "3S LiPo ONLY", x, y, Z_LID_TOP, 1.8, halign="center")
    return lid


def make_board():
    """絵のための基板(緑の板と、USB-C・J2 の箱)。STEP・STL には出さない"""
    board = box_between(0, BOARD_W, -BOARD_H, 0, 0, BOARD_T)
    for hole_x, hole_y in HOLES:
        x, y = k(hole_x, hole_y)
        board = board.cut(cylinder(x, y, -1, BOARD_T + 1, 1.6))
    usb_x0, usb_y0 = k(-0.4, USB_Y_KICAD - 4.47)
    usb_x1, usb_y1 = k(7.0, USB_Y_KICAD + 4.47)
    usb = box_between(usb_x0, usb_x1, usb_y1, usb_y0, BOARD_T, BOARD_T + 3.26)
    j2_x0, j2_y0 = k(J2_X0, J2_Y0)
    j2_x1, j2_y1 = k(J2_X1, J2_Y1)
    j2 = box_between(j2_x0, j2_x1, j2_y1, j2_y0, BOARD_T, BOARD_T + 9.8)
    return board, usb, j2


def export(shape, name):
    """STEP と STL に書く"""
    step_path = os.path.join(HERE, f"{name}_{VERSION}.step")
    stl_path = os.path.join(HERE, f"{name}_{VERSION}.stl")
    cq.exporters.export(shape, step_path)
    cq.exporters.export(shape, stl_path, tolerance=0.02, angularTolerance=0.1)
    print("書いた:", step_path, stl_path)


def main():
    tray = make_tray()
    lid = make_lid()
    export(tray, "charger_case_tray")
    export(lid, "charger_case_lid")
    print(f"外の寸法: {INNER_X1 - INNER_X0 + 2 * WALL:.1f} × {INNER_Y_TOP - INNER_Y_BOTTOM + 2 * WALL:.1f}"
          f" × {Z_LID_TOP - Z_FLOOR_BOTTOM:.1f} mm")
    print(f"体積: 下の箱 {tray.val().Volume():.0f} mm³、ふた {lid.val().Volume():.0f} mm³")


if __name__ == "__main__":
    main()
