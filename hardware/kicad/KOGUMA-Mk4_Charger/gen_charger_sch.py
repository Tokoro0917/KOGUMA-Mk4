"""充電器(KOGUMA-Mk4_Charger)の回路図を作るスクリプト(2026-11-29)

作るもの:
  KOGUMA-Mk4_Charger.kicad_sch  回路図(A3 1枚)
  KOGUMA-Mk4_Charger.kicad_sym  このプロジェクト用の記号(BQ21040、B0505S-2WR3、単方向の TVS)
  sym-lib-table                 上の記号のライブラリを登録する

回路の中身と部品の決め方は docs/charger.md。
KiCad 7 の形式(version 20230121)で書く。KiCad 9 でそのまま開ける(保存すると 9 の形式になる)。

線(wire)は引かず、ピンごとに短い線とラベル(ネットの名前)を付けてつなぐ。
つながりは kicad-cli で書き出したネットリストを check_charger_net.py で確かめる。

走らせ方(リポジトリの一番上で):
  python3 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_sch.py
"""
import os
import re
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "KOGUMA-Mk4_Charger"
KICAD_SYMBOLS = "/usr/share/kicad/symbols"

# 回路図の uuid は毎回同じにする(走らせ直しても差分が出ないように)
NAMESPACE = uuid.UUID("6b1f3a52-2c1e-4f0a-9d3e-6b3c1a7e0c29")
uuid_count = 0


def new_uuid():
    """走らせるたびに同じ順で同じ uuid を返す"""
    global uuid_count
    uuid_count = uuid_count + 1
    return str(uuid.uuid5(NAMESPACE, NAME + str(uuid_count)))


ROOT_UUID = str(uuid.uuid5(NAMESPACE, NAME + "root"))


# ---------------------------------------------------------------------------
# S式(KiCad のファイルの書き方)の小さな道具
# ---------------------------------------------------------------------------

def block_end(text, start):
    """text[start] の '(' と対になる ')' の次の位置を返す(文字列の中のかっこは数えない)"""
    depth = 0
    i = start
    in_string = False
    while i < len(text):
        ch = text[i]
        if in_string:
            if ch == "\\":
                i = i + 1
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "(":
            depth = depth + 1
        elif ch == ")":
            depth = depth - 1
            if depth == 0:
                return i + 1
        i = i + 1
    raise ValueError("かっこが閉じていない")


def find_symbol_block(lib_text, name):
    """ライブラリの中から (symbol "name" ...) の1つを取り出す"""
    key = '(symbol "' + name + '"'
    start = lib_text.find(key)
    if start < 0:
        raise KeyError(name)
    return lib_text[start:block_end(lib_text, start)]


def child_blocks(block, tag):
    """block の中の (tag ...) を全部取り出す(1段下だけでなく、見つかったものを順に)"""
    found = []
    key = "(" + tag + " "
    i = block.find(key, 1)
    while i >= 0:
        end = block_end(block, i)
        found.append(block[i:end])
        i = block.find(key, end)
    return found


def load_library_symbol(lib_name, symbol_name, lib_text=None):
    """KiCad のライブラリから記号を読み、回路図に埋め込む形("lib:name")にして返す。
    (extends "親") で作られた記号は、親の図とピンに子の項目(property)をかぶせて1つにする"""
    if lib_text is None:
        path = os.path.join(KICAD_SYMBOLS, lib_name + ".kicad_sym")
        with open(path, encoding="utf-8") as f:
            lib_text = f.read()
    block = find_symbol_block(lib_text, symbol_name)
    match = re.search(r'\(extends "([^"]+)"\)', block)
    if match:
        parent_name = match.group(1)
        parent = load_library_symbol(lib_name, parent_name, lib_text)
        # 親の名前を外す(load_library_symbol は "lib:親" を返している)
        parent = parent.replace('(symbol "' + lib_name + ":" + parent_name + '"', '(symbol "' + parent_name + '"', 1)
        # 親の property を子の property に置きかえる
        for prop in child_blocks(parent, "property"):
            parent = parent.replace(prop, "", 1)
        child_props = "\n".join(child_blocks(block, "property"))
        head_end = parent.find("\n")
        parent = parent[:head_end] + "\n" + child_props + parent[head_end:]
        # 中の図の名前(親_0_1 など)を子の名前にする
        parent = parent.replace('(symbol "' + parent_name + "_", '(symbol "' + symbol_name + "_")
        block = parent.replace('(symbol "' + parent_name + '"', '(symbol "' + symbol_name + '"', 1)
    return block.replace('(symbol "' + symbol_name + '"', '(symbol "' + lib_name + ":" + symbol_name + '"', 1)


def symbol_pins(block):
    """記号のピン: [(番号, x, y, 向き°)]。x・y はライブラリの座標(y は上が +)"""
    pins = []
    for m in re.finditer(r'\(pin \w+ \w+ \(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\).*?\(number "([^"]*)"', block, re.S):
        pins.append((m.group(4), float(m.group(1)), float(m.group(2)), float(m.group(3))))
    return pins


# ---------------------------------------------------------------------------
# このプロジェクト用の記号(KiCad 7 の形式)
# ---------------------------------------------------------------------------

def pin_text(kind, x, y, angle, name, number, hidden=False):
    """記号の中のピン1本"""
    hide = ""
    if hidden:
        hide = " hide"
    return (f'      (pin {kind} line (at {x} {y} {angle}) (length 2.54){hide}\n'
            f'        (name "{name}" (effects (font (size 1.27 1.27))))\n'
            f'        (number "{number}" (effects (font (size 1.27 1.27))))\n'
            f'      )\n')


def property_text(key, value, x, y, hidden=False, justify=""):
    """記号の項目(Reference・Value など)"""
    extra = ""
    if justify:
        extra = f" (justify {justify})"
    if hidden:
        extra = extra + " hide"
    return f'    (property "{key}" "{value}" (at {x} {y} 0)\n      (effects (font (size 1.27 1.27)){extra})\n    )\n'


def make_bq21040():
    """TI BQ21040(1セルのリニア充電 IC、SOT-23-6)。ピンはデータシート SLUSCE2D の 6 章"""
    text = '  (symbol "BQ21040" (pin_names (offset 1.016)) (in_bom yes) (on_board yes)\n'
    text += property_text("Reference", "U", -7.62, 6.35, justify="left")
    text += property_text("Value", "BQ21040", 1.27, 6.35, justify="left")
    text += property_text("Footprint", "Package_TO_SOT_SMD:SOT-23-6", 0, -12.7, hidden=True)
    text += property_text("Datasheet", "https://www.ti.com/lit/ds/symlink/bq21040.pdf", 0, -15.24, hidden=True)
    text += property_text("ki_description", "1セル Li-ion のリニア充電 IC、800mA まで、入力 30V まで(6.6V で止まる)、SOT-23-6", 0, 0, hidden=True)
    text += '    (symbol "BQ21040_0_1"\n'
    text += '      (rectangle (start -7.62 5.08) (end 7.62 -7.62)\n'
    text += '        (stroke (width 0.254) (type default))\n'
    text += '        (fill (type background))\n'
    text += '      )\n'
    text += '    )\n'
    text += '    (symbol "BQ21040_1_1"\n'
    text += pin_text("input", -10.16, -2.54, 0, "TS", "1")
    text += pin_text("power_out", 10.16, 2.54, 180, "OUT", "2")
    text += pin_text("open_collector", 10.16, 0, 180, "~{CHG}", "3")
    text += pin_text("passive", 10.16, -2.54, 180, "ISET", "4")
    text += pin_text("power_in", 0, -10.16, 90, "GND", "5")
    text += pin_text("power_in", -10.16, 2.54, 0, "VIN", "6")
    text += '    )\n'
    text += '  )\n'
    return text


def make_b0505s():
    """YLPTEC B0505S-2WR3(絶縁の DC-DC、5V → 5V、2W、SIP。2026-11-29 に 1W 品から替えた)。
    ピンは YLPTEC のデータシート(B_S-2WR3)の5ページ: 1 +Vin、2 −Vin、4 −Vout、6 +Vout(3・5 はない)。
    1W 品(1 −Vin、2 +Vin、3 −Vout、4 +Vout)と並びが違うので注意。
    −Vout は電池のセルの − につながり、そのネットは下のセルの充電 IC の OUT(power_out)が受け持つので passive にする"""
    text = '  (symbol "B0505S-2WR3" (in_bom yes) (on_board yes)\n'
    text += property_text("Reference", "PS", -7.62, 6.35, justify="left")
    text += property_text("Value", "B0505S-2WR3", 1.27, 6.35, justify="left")
    text += property_text("Footprint", "Converter_DCDC:Converter_DCDC_TRACO_TBA2-xxxx_Single_THT", 0, -7.62, hidden=True)
    text += property_text("Datasheet", "https://www.lcsc.com/datasheet/C5369473.pdf", 0, -10.16, hidden=True)
    text += property_text("ki_description", "2W の絶縁の DC-DC(非安定化)、5V 入力、5V 400mA 出力、負荷は 10% 以上、SIP", 0, 0, hidden=True)
    text += '    (symbol "B0505S-2WR3_0_1"\n'
    text += '      (rectangle (start -7.62 5.08) (end 7.62 -5.08)\n'
    text += '        (stroke (width 0.254) (type default))\n'
    text += '        (fill (type background))\n'
    text += '      )\n'
    # 真ん中の点線(絶縁の境目)
    y = 5.08
    while y > -5.0:
        text += f'      (polyline (pts (xy 0 {y:.2f}) (xy 0 {y - 1.27:.2f})) (stroke (width 0) (type default)) (fill (type none)))\n'
        y = y - 2.54
    text += '    )\n'
    text += '    (symbol "B0505S-2WR3_1_1"\n'
    text += pin_text("power_in", -10.16, 2.54, 0, "+Vin", "1")
    text += pin_text("power_in", -10.16, -2.54, 0, "-Vin", "2")
    text += pin_text("passive", 10.16, -2.54, 180, "-Vout", "4")
    text += pin_text("power_out", 10.16, 2.54, 180, "+Vout", "6")
    text += '    )\n'
    text += '  )\n'
    return text


def make_tvs_uni():
    """単方向の TVS(1 がカソード、2 がアノード)。メイン基板の D_TVS_Uni と同じ考え方で、ツェナーの形に描く"""
    text = '  (symbol "D_TVS_Uni" (pin_numbers hide) (pin_names (offset 1.016) hide) (in_bom yes) (on_board yes)\n'
    text += property_text("Reference", "D", 0, 2.54, justify="")
    text += property_text("Value", "D_TVS_Uni", 0, -2.54, justify="")
    text += property_text("Footprint", "", 0, 0, hidden=True)
    text += property_text("Datasheet", "~", 0, 0, hidden=True)
    text += property_text("ki_description", "単方向の TVS ダイオード(1 がカソード)", 0, 0, hidden=True)
    text += '    (symbol "D_TVS_Uni_0_1"\n'
    text += '      (polyline (pts (xy -1.27 -1.27) (xy -1.27 1.27) (xy -0.762 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy -1.27 1.27) (xy -1.778 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy -1.27 -1.27) (xy -1.778 -1.27)) (stroke (width 0.254) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy 1.27 1.27) (xy 1.27 -1.27) (xy -1.27 0) (xy 1.27 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy 1.27 0) (xy -1.27 0)) (stroke (width 0) (type default)) (fill (type none)))\n'
    text += '    )\n'
    text += '    (symbol "D_TVS_Uni_1_1"\n'
    text += pin_text("passive", -3.81, 0, 0, "K", "1")
    text += pin_text("passive", 3.81, 0, 180, "A", "2")
    text += '    )\n'
    text += '  )\n'
    return text


def project_library_text():
    """KOGUMA-Mk4_Charger.kicad_sym の中身"""
    text = '(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n'
    text += make_bq21040()
    text += make_b0505s()
    text += make_tvs_uni()
    text += ')\n'
    return text


# ---------------------------------------------------------------------------
# 回路図を組み立てる
# ---------------------------------------------------------------------------

library_blocks = {}   # "lib:name" → 回路図に埋め込む記号の定義
items = []            # 回路図の中身(記号・線・ラベル・文字)


def use_symbol(lib_id):
    """lib_id("Device:R" など)の定義を読み、ピンの一覧を返す"""
    if lib_id not in library_blocks:
        lib_name, symbol_name = lib_id.split(":")
        if lib_name == NAME:
            block = load_library_symbol(lib_name, symbol_name, project_library_text())
        else:
            block = load_library_symbol(lib_name, symbol_name)
        library_blocks[lib_id] = block
    return symbol_pins(library_blocks[lib_id])


def to_sheet(x, y, angle, px, py):
    """記号の中の点(px, py。y は上が +)を、回路図の座標(y は下が +)にする。angle は記号の回転(反時計回り)"""
    sx = px
    sy = -py
    if angle == 0:
        return (x + sx, y + sy)
    if angle == 90:
        return (x + sy, y - sx)
    if angle == 180:
        return (x - sx, y - sy)
    if angle == 270:
        return (x - sy, y + sx)
    raise ValueError("回転は 0・90・180・270 だけ")


def pin_outward(pin_angle, symbol_angle):
    """ピンの外向き(本体から離れる向き)を、回路図の上での角度(0 が右、90 が上)で返す"""
    outward = pin_angle + 180 + symbol_angle
    while outward >= 360:
        outward = outward - 360
    return outward


def step(angle, length):
    """回路図の上で angle(0 が右、90 が上)の向きに length 進んだときの (dx, dy)"""
    if angle == 0:
        return (length, 0)
    if angle == 90:
        return (0, -length)
    if angle == 180:
        return (-length, 0)
    return (0, length)


def fmt(value):
    """座標を書く(小数の誤差を消す)"""
    text = f"{round(value, 3):.3f}".rstrip("0").rstrip(".")
    if text == "-0":
        text = "0"
    return text


def add_wire(x1, y1, x2, y2):
    """線を1本足す"""
    items.append(f'  (wire (pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)}))\n'
                 f'    (stroke (width 0) (type default))\n'
                 f'    (uuid {new_uuid()})\n  )\n')


def add_label(net, x, y, angle):
    """ネットの名前のラベル(同じ名前のラベルどうしがつながる)"""
    justify = "left bottom"
    if angle == 180 or angle == 270:
        justify = "right bottom"
    items.append(f'  (label "{net}" (at {fmt(x)} {fmt(y)} {angle}) (fields_autoplaced)\n'
                 f'    (effects (font (size 1.27 1.27)) (justify {justify}))\n'
                 f'    (uuid {new_uuid()})\n  )\n')


def add_no_connect(x, y):
    """つながないピンの印"""
    items.append(f'  (no_connect (at {fmt(x)} {fmt(y)}) (uuid {new_uuid()}))\n')


def add_text(text, x, y, size=1.27):
    """回路図の上の説明の文字"""
    items.append(f'  (text "{text}" (at {fmt(x)} {fmt(y)} 0)\n'
                 f'    (effects (font (size {size} {size})) (justify left bottom))\n'
                 f'    (uuid {new_uuid()})\n  )\n')


power_count = 0


def add_power(lib_id, x, y, angle):
    """電源の記号(GND・+5V・PWR_FLAG)を (x, y) に置く。angle は記号の回転"""
    global power_count
    power_count = power_count + 1
    use_symbol(lib_id)
    value = lib_id.split(":")[1]
    reference = f"#PWR{power_count:03d}"
    if value == "PWR_FLAG":
        reference = f"#FLG{power_count:03d}"
    items.append(symbol_text(lib_id, reference, value, x, y, angle, "", "", "", ["1"]))


def library_field(lib_id, key):
    """ライブラリの記号の項目(Reference・Value)の位置: (x, y, justify, 隠すか)"""
    block = library_blocks[lib_id]
    pattern = r'\(property "' + key + r'" "[^"]*" \(at ([-\d.]+) ([-\d.]+) [-\d.]+\)\s*\(effects \(font \(size [\d.]+ [\d.]+\)\)( \(justify [^)]*\))?( hide)?\)'
    m = re.search(pattern, block)
    justify = ""
    if m.group(3):
        justify = m.group(3).strip()[len("(justify "):-1]
    return (float(m.group(1)), float(m.group(2)), justify, m.group(4) is not None)


# 縦に置く2ピンの部品(項目は右に並べる)と、横に置く2ピンの部品(項目は上と下)
VERTICAL_TWO_PIN = ["Device:R", "Device:C", "Device:Polyfuse"]
HORIZONTAL_TWO_PIN = ["Device:LED", NAME + ":D_TVS_Uni"]


def field_places(lib_id, x, y):
    """Reference と Value を置く位置: [(x, y, justify, 隠すか), (x, y, justify, 隠すか)]"""
    if lib_id in VERTICAL_TWO_PIN:
        return [(x + 2.54, y - 1.27, "left", False), (x + 2.54, y + 1.27, "left", False)]
    if lib_id in HORIZONTAL_TWO_PIN:
        return [(x, y - 3.81, "", False), (x, y + 6.35, "", False)]
    # IC・コネクタ・電源の記号は、ライブラリで決めてある位置(回さずに置くので、y の向きだけ変える)
    places = []
    for key in ["Reference", "Value"]:
        px, py, justify, hidden = library_field(lib_id, key)
        places.append((x + px, y - py, justify, hidden))
    return places


def effects_text(justify, hidden):
    """項目の文字の書き方"""
    text = "(effects (font (size 1.27 1.27))"
    if justify:
        text += f" (justify {justify})"
    if hidden:
        text += " hide"
    return text + ")"


def symbol_text(lib_id, reference, value, x, y, angle, footprint, lcsc, datasheet, pin_numbers):
    """記号を1つ置くときの文字列"""
    ref_place, val_place = field_places(lib_id, x, y)
    text = f'  (symbol (lib_id "{lib_id}") (at {fmt(x)} {fmt(y)} {angle}) (unit 1)\n'
    text += '    (in_bom yes) (on_board yes) (dnp no)\n'
    text += f'    (uuid {new_uuid()})\n'
    text += f'    (property "Reference" "{reference}" (at {fmt(ref_place[0])} {fmt(ref_place[1])} 0)\n      {effects_text(ref_place[2], ref_place[3])}\n    )\n'
    text += f'    (property "Value" "{value}" (at {fmt(val_place[0])} {fmt(val_place[1])} 0)\n      {effects_text(val_place[2], val_place[3])}\n    )\n'
    text += f'    (property "Footprint" "{footprint}" (at {fmt(x)} {fmt(y)} 0)\n      (effects (font (size 1.27 1.27)) hide)\n    )\n'
    if datasheet == "":
        datasheet = "~"
    text += f'    (property "Datasheet" "{datasheet}" (at {fmt(x)} {fmt(y)} 0)\n      (effects (font (size 1.27 1.27)) hide)\n    )\n'
    if lcsc:
        text += f'    (property "LCSC" "{lcsc}" (at {fmt(x)} {fmt(y)} 0)\n      (effects (font (size 1.27 1.27)) hide)\n    )\n'
    for number in pin_numbers:
        text += f'    (pin "{number}" (uuid {new_uuid()}))\n'
    text += f'    (instances\n      (project "{NAME}"\n        (path "/{ROOT_UUID}" (reference "{reference}") (unit 1))\n      )\n    )\n'
    text += '  )\n'
    return text


def place(reference, lib_id, value, x, y, angle, nets, footprint="", lcsc="", datasheet=""):
    """記号を置き、ピンごとに短い線とラベルを付ける。
    nets: {ピンの番号: ネットの名前}。ネットの名前が "GND"・"+5V" なら電源の記号、"NC" ならつながない印"""
    pins = use_symbol(lib_id)
    numbers = []
    done_points = []
    for number, px, py, pin_angle in pins:
        numbers.append(number)
        if number not in nets:
            raise KeyError(f"{reference} のピン {number} のネットが決まっていない")
        end_x, end_y = to_sheet(x, y, angle, px, py)
        # 同じ位置に重ねたピン(USB-C の GND・VBUS など)は1回だけつなぐ
        point = (round(end_x, 3), round(end_y, 3))
        if point in done_points:
            continue
        done_points.append(point)
        net = nets[number]
        if net == "NC":
            add_no_connect(end_x, end_y)
            continue
        outward = pin_outward(pin_angle, angle)
        dx, dy = step(outward, 2.54)
        add_wire(end_x, end_y, end_x + dx, end_y + dy)
        tip_x = end_x + dx
        tip_y = end_y + dy
        if net == "GND":
            add_power("power:GND", tip_x, tip_y, 0)
        elif net == "+5V":
            add_power("power:+5V", tip_x, tip_y, 0)
        else:
            add_label(net, tip_x, tip_y, outward)
    items.append(symbol_text(lib_id, reference, value, x, y, angle, footprint, lcsc, datasheet, numbers))


def flag(net, x, y):
    """PWR_FLAG(このネットには電源がある、と ERC に教える印)をネットに付ける"""
    add_power("power:PWR_FLAG", x, y, 0)
    if net == "GND":
        add_wire(x, y, x, y + 2.54)
        add_power("power:GND", x, y + 2.54, 0)
    elif net == "+5V":
        add_wire(x, y, x + 10.16, y)
        add_power("power:+5V", x + 10.16, y, 0)
    else:
        add_wire(x, y, x, y + 2.54)
        add_label(net, x, y + 2.54, 270)


# 足の形(KiCad の標準のライブラリ)
FP_R0603 = "Resistor_SMD:R_0603_1608Metric"
FP_R2512 = "Resistor_SMD:R_2512_6332Metric"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_LED0603 = "LED_SMD:LED_0603_1608Metric"


def draw_input():
    """USB-C の入力: J1 → ポリスイッチ F1 → TVS D1 → ゆっくり ON にする Q1 → +5V"""
    add_text("USB-C の入力(5V 3A。PD は使わない。CC の 5.1kΩ で「5V をください」と伝えるだけ)", 25.4, 30.48, 1.5)
    place("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "TYPE-C-31-M-12", 40.64, 76.2, 0,
          {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "S1": "GND",
           "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
           "A5": "CC1", "B5": "CC2",
           "A6": "NC", "B6": "NC", "A7": "NC", "B7": "NC", "A8": "NC", "B8": "NC"},
          footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", lcsc="C165948")
    place("R1", "Device:R", "5.1k", 71.12, 50.8, 0, {"1": "CC1", "2": "GND"}, FP_R0603, "C23186")
    place("R2", "Device:R", "5.1k", 81.28, 50.8, 0, {"1": "CC2", "2": "GND"}, FP_R0603, "C23186")
    flag("VBUS", 101.6, 58.42)

    place("F1", "Device:Polyfuse", "1206L300/6NR", 91.44, 76.2, 0, {"1": "VBUS", "2": "VBUS_F"},
          "Fuse:Fuse_1206_3216Metric", "C19078718")
    place("D1", NAME + ":D_TVS_Uni", "SMF5.0A", 104.14, 91.44, 0, {"1": "VBUS_F", "2": "GND"},
          "Diode_SMD:D_SOD-123F", "C151296")
    place("C1", "Device:C", "4.7u 25V", 119.38, 91.44, 0, {"1": "VBUS_F", "2": "GND"}, FP_C0805, "C1779")

    # ゆっくり ON にする: Q1 のゲートとソースの間に C2、ゲートから GND へ R3。
    # 挿した瞬間は C2 が空なのでゲート = ソースで OFF。R3 で C2 が充電され、約 10ms かけて ON になる
    place("Q1", "Transistor_FET:AO3401A", "AO3401A", 142.24, 76.2, 0, {"1": "SS_G", "2": "VBUS_F", "3": "+5V"},
          "Package_TO_SOT_SMD:SOT-23", "C15127")
    place("C2", "Device:C", "100n", 132.08, 104.14, 0, {"1": "VBUS_F", "2": "SS_G"}, FP_C0603, "C14663")
    place("R3", "Device:R", "100k", 142.24, 104.14, 0, {"1": "SS_G", "2": "GND"}, FP_R0603, "C25803")
    flag("+5V", 152.4, 63.5)

    place("R4", "Device:R", "1k", 162.56, 88.9, 0, {"1": "+5V", "2": "LED_PWR"}, FP_R0603, "C21190")
    place("D2", "Device:LED", "KT-0603G", 167.64, 104.14, 180, {"1": "GND", "2": "LED_PWR"}, FP_LED0603, "C12624")
    flag("GND", 48.26, 119.38)

    add_text("R1・R2: CC1・CC2 を 5.1kΩ で GND へ(USB-C の受け側の印。これで 5V が出る)", 25.4, 134.62)
    add_text("F1: ポリスイッチ。3.0A まで流れ(50°C で 2.28A)、6A で切れる(冷えると戻る)。2 個を充電すると約 2.0A", 25.4, 137.16)
    add_text("D1: TVS(5V の線に乗る静電気・跳ね上がりを 9.2V で抑える)", 25.4, 139.7)
    add_text("Q1・C2・R3: ゆっくり ON にする(τ = C2 × R3 = 10ms)。挿した瞬間は C2 が空でゲート = ソースなので OFF", 25.4, 142.24)
    add_text("  絶縁の DC-DC(PS1〜PS6)は電源の抜き差しに弱く、USB は 10µF より大きいコンデンサをいきなりつながない決まり", 25.4, 144.78)
    add_text("D2: 電源の LED(緑)", 25.4, 147.32)


def draw_cell(c, battery, k, x0, y0):
    """セルの充電を 1 つ描く。c は通し番号(1〜6。部品の番号に使う)、battery は電池("A" か "B")、
    k はその電池の中のセルの番号(1〜3)。
    絶縁の DC-DC PSc → BQ21040 Uc → 電池のセル k(battery_BAL(k−1) 〜 battery_BALk)"""
    minus = f"{battery}_BAL{k - 1}"
    plus = f"{battery}_BAL{k}"
    vchg = f"VCHG{c}"
    add_text(f"電池 {battery} のセル {k} の充電({minus} が −、{plus} が +)。PS{c} より右の GND は {minus}(USB の GND とは絶縁)", x0, y0, 1.5)
    place(f"C{c}1", "Device:C", "4.7u 25V", x0 + 2.54, y0 + 20.32, 0, {"1": "+5V", "2": "GND"}, FP_C0805, "C1779")
    place(f"PS{c}", NAME + ":B0505S-2WR3", "B0505S-2WR3", x0 + 30.48, y0 + 20.32, 0,
          {"1": "+5V", "2": "GND", "4": minus, "6": vchg},
          "Converter_DCDC:Converter_DCDC_TRACO_TBA2-xxxx_Single_THT", "C5369473")
    place(f"C{c}2", "Device:C", "10u 25V", x0 + 53.34, y0 + 20.32, 0, {"1": vchg, "2": minus}, FP_C0805, "C15850")
    place(f"R{c}1", "Device:R", "240 1W", x0 + 66.04, y0 + 20.32, 0, {"1": vchg, "2": minus}, FP_R2512, "C26428")
    place(f"R{c}5", "Device:R", "240 1W", x0 + 81.28, y0 + 20.32, 0, {"1": vchg, "2": minus}, FP_R2512, "C26428")
    place(f"U{c}", NAME + ":BQ21040", "BQ21040DBVR", x0 + 109.22, y0 + 20.32, 0,
          {"1": f"TS{c}", "2": plus, "3": f"CHG{c}", "4": f"ISET{c}", "5": minus, "6": vchg},
          "Package_TO_SOT_SMD:SOT-23-6", "C202311", "https://www.ti.com/lit/ds/symlink/bq21040.pdf")
    place(f"R{c}3", "Device:R", "10k", x0 + 88.9, y0 + 35.56, 0, {"1": f"TS{c}", "2": minus}, FP_R0603, "C25804")
    place(f"R{c}2", "Device:R", "2.7k", x0 + 134.62, y0 + 35.56, 0, {"1": f"ISET{c}", "2": minus}, FP_R0603, "C13167")
    place(f"C{c}3", "Device:C", "1u", x0 + 144.78, y0 + 20.32, 0, {"1": plus, "2": minus}, FP_C0603, "C15849")
    place(f"R{c}4", "Device:R", "1k", x0 + 154.94, y0 + 12.7, 0, {"1": vchg, "2": f"LED{c}"}, FP_R0603, "C21190")
    place(f"D{c}1", "Device:LED", "KT-0603R", x0 + 162.56, y0 + 30.48, 180, {"1": f"CHG{c}", "2": f"LED{c}"}, FP_LED0603, "C2286")
    add_text(f"PS{c}: 絶縁の DC-DC。出力(VCHG{c}〜{minus})は USB とつながっていないので、セルの電圧の上に乗せられる", x0, y0 + 53.34)
    add_text(f"R{c}1・R{c}5: 最小の負荷(2 本で 120Ω)。PS{c} は定格の 10%(40mA・0.2W)以上の負荷が要る。5.2V で 43mA・0.23W(1 本 0.11W、2512 の 1W で 5 倍以上)", x0, y0 + 55.88)
    add_text(f"R{c}2: 充電の電流 = 540 / 2.7kΩ = 200mA(200mAh の 1C)。R{c}3: TS(電池の温度)は使わない(10kΩ で GND へ)", x0, y0 + 58.42)
    add_text(f"D{c}1: 充電中に点く(赤)。消えたら満充電(4.2V、電流が 20mA まで下がった)", x0, y0 + 60.96)


def draw_battery_connector(reference, battery, x, y):
    """電池のバランス端子(JST-XH 4ピン)を 1 つ描く。battery は "A" か "B" """
    add_text(f"電池 {battery} のバランス端子(JST-XH 4ピン)", x - 15.24, y - 12.7, 1.5)
    place(reference, "Connector_Generic:Conn_01x04", "B4B-XH-A", x, y, 0,
          {"1": f"{battery}_BAL0", "2": f"{battery}_BAL1", "3": f"{battery}_BAL2", "4": f"{battery}_BAL3"},
          "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical", "C144395")
    add_text(f"1: {battery}_BAL0 = 電池の −(黒)", x + 15.24, y - 2.54)
    add_text(f"2: {battery}_BAL1 = セル1 の +", x + 15.24, y)
    add_text(f"3: {battery}_BAL2 = セル2 の +", x + 15.24, y + 2.54)
    add_text(f"4: {battery}_BAL3 = 電池の +(12.6V)", x + 15.24, y + 5.08)
    flag(f"{battery}_BAL0", x - 10.16, y + 17.78)
    add_text(f"{battery}_BAL0 の PWR_FLAG: 電池の − は電池がつくる(ERC 用)", x - 5.08, y + 22.86)


def draw_mounting_holes():
    """取り付けの穴(M3 × 4)"""
    for i in range(4):
        place(f"H{i + 1}", "Mechanical:MountingHole", "M3", 50.8 + i * 12.7, 180.34, 0, {},
              "MountingHole:MountingHole_3.2mm_M3")


def sheet_text():
    """回路図のファイル全体(A2。左に入力、真ん中の列が電池 A、右の列が電池 B)"""
    draw_input()
    draw_cell(1, "A", 1, 187.96, 30.48)
    draw_cell(2, "A", 2, 187.96, 101.6)
    draw_cell(3, "A", 3, 187.96, 172.72)
    draw_cell(4, "B", 1, 383.54, 30.48)
    draw_cell(5, "B", 2, 383.54, 101.6)
    draw_cell(6, "B", 3, 383.54, 172.72)
    draw_battery_connector("J2", "A", 228.6, 269.24)
    draw_battery_connector("J3", "B", 424.18, 269.24)
    draw_mounting_holes()

    text = '(kicad_sch (version 20230121) (generator eeschema)\n\n'
    text += f'  (uuid {ROOT_UUID})\n\n'
    text += '  (paper "A2")\n\n'
    text += '  (title_block\n'
    text += '    (title "KOGUMA-Mk4 充電器(3S の電池 2 個、セルごとに絶縁して 200mA で充電)")\n'
    text += '    (date "2026-11-29")\n'
    text += '    (rev "1.0")\n'
    text += '    (comment 1 "docs/charger.md")\n'
    text += '    (comment 2 "gen_charger_sch.py で作った")\n'
    text += '  )\n\n'
    text += '  (lib_symbols\n'
    for lib_id in sorted(library_blocks):
        text += "    " + library_blocks[lib_id].replace("\n", "\n  ") + "\n"
    text += '  )\n\n'
    text += "".join(items)
    text += '\n  (sheet_instances\n    (path "/" (page "1"))\n  )\n)\n'
    return text


def main():
    sch = sheet_text()
    with open(os.path.join(HERE, NAME + ".kicad_sch"), "w", encoding="utf-8") as f:
        f.write(sch)
    with open(os.path.join(HERE, NAME + ".kicad_sym"), "w", encoding="utf-8") as f:
        f.write(project_library_text())
    with open(os.path.join(HERE, "sym-lib-table"), "w", encoding="utf-8") as f:
        f.write('(sym_lib_table\n  (version 7)\n'
                f'  (lib (name "{NAME}")(type "KiCad")(uri "${{KIPRJMOD}}/{NAME}.kicad_sym")(options "")(descr "充電器の記号"))\n'
                ')\n')
    print("書いた:", NAME + ".kicad_sch", NAME + ".kicad_sym", "sym-lib-table")


if __name__ == "__main__":
    main()
