"""充電器(KOGUMA-Mk4_Charger)の回路図を作るスクリプト(2026-11-29)

作るもの:
  KOGUMA-Mk4_Charger.kicad_sch  回路図(A3 1枚)
  KOGUMA-Mk4_Charger.kicad_sym  このプロジェクト用の記号(LTC4079、HUSB238、TLV431、単方向の TVS)
  sym-lib-table                 上の記号のライブラリを登録する

回路: USB-C の PD で 15V を受け(HUSB238)、LTC4079 で 3S をまとめて定電流・定電圧で充電する。
セルごとのシャント(TLV431 + PNP + 抵抗)が、4.19V を超えようとしたセルの電流を横へ逃がす。
中身と部品の決め方は docs/charger.md。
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


def box_symbol(name, reference, footprint, datasheet, description, pins, top, bottom):
    """四角の IC の記号を作る。pins は [(種類, x, y, 向き, ピンの名前, ピンの番号)]、
    四角は x が −10.16〜10.16、y が top〜bottom(左右のピンは x = ±12.7)"""
    text = f'  (symbol "{name}" (pin_names (offset 1.016)) (in_bom yes) (on_board yes)\n'
    text += property_text("Reference", reference, -10.16, top + 1.27, justify="left")
    text += property_text("Value", name, 1.27, top + 1.27, justify="left")
    text += property_text("Footprint", footprint, 0, bottom - 5.08, hidden=True)
    text += property_text("Datasheet", datasheet, 0, bottom - 7.62, hidden=True)
    text += property_text("ki_description", description, 0, 0, hidden=True)
    text += f'    (symbol "{name}_0_1"\n'
    text += f'      (rectangle (start -10.16 {top}) (end 10.16 {bottom})\n'
    text += '        (stroke (width 0.254) (type default))\n'
    text += '        (fill (type background))\n'
    text += '      )\n'
    text += '    )\n'
    text += f'    (symbol "{name}_1_1"\n'
    for kind, x, y, angle, pin_name, number in pins:
        text += pin_text(kind, x, y, angle, pin_name, number)
    text += '    )\n'
    text += '  )\n'
    return text


FP_DFN10 = "Package_DFN_QFN:DFN-10-1EP_3x3mm_P0.5mm_EP1.65x2.38mm"


def make_ltc4079():
    """ADI LTC4079(60V・250mA のリニアの充電 IC、DFN-10 3 × 3mm)。ピンはデータシート Rev.A の PIN FUNCTIONS。
    11 番は裏の放熱パッド(GND)"""
    pins = [
        ("power_in", -12.7, 5.08, 0, "IN", "1"),
        ("input", -12.7, 2.54, 0, "EN", "2"),
        ("passive", -12.7, 0, 0, "PROG", "3"),
        ("output", -12.7, -2.54, 0, "NTCBIAS", "4"),
        ("input", -12.7, -5.08, 0, "NTC", "5"),
        ("power_out", 12.7, 5.08, 180, "BAT", "10"),
        ("input", 12.7, 2.54, 180, "FB", "9"),
        ("passive", 12.7, 0, 180, "FBG", "8"),
        ("open_collector", 12.7, -2.54, 180, "~{CHRG}", "7"),
        ("passive", 12.7, -5.08, 180, "TIMER", "6"),
        ("power_in", 0, -10.16, 90, "GND", "11"),
    ]
    return box_symbol("LTC4079", "U", FP_DFN10, "https://www.analog.com/media/en/technical-documentation/data-sheets/4079f.pdf",
                      "60V・250mA のリニアの充電 IC。満充電の電圧は FB の抵抗で決める(FB = 1.170V)", pins, 7.62, -7.62)


def make_husb238():
    """Hynetek HUSB238(USB PD の受け側の IC、DFN-10 3 × 3mm)。ピンはデータシート Rev.2.5 の表 1。
    VSET の抵抗で頼む電圧を決める(14kΩ で 15V)。11 番は裏のパッド(GND)"""
    pins = [
        ("power_in", -12.7, 5.08, 0, "VIN", "1"),
        ("bidirectional", -12.7, 2.54, 0, "CC1", "4"),
        ("bidirectional", -12.7, 0, 0, "CC2", "5"),
        ("bidirectional", -12.7, -2.54, 0, "D+", "2"),
        ("bidirectional", -12.7, -5.08, 0, "D-", "3"),
        ("passive", 12.7, 5.08, 180, "VSET", "8"),
        ("passive", 12.7, 2.54, 180, "ISET", "9"),
        ("open_collector", 12.7, 0, 180, "GATE", "10"),
        ("bidirectional", 12.7, -2.54, 180, "SDA", "6"),
        ("bidirectional", 12.7, -5.08, 180, "SCL", "7"),
        ("power_in", 0, -10.16, 90, "GND", "11"),
    ]
    return box_symbol("HUSB238", "U", FP_DFN10, "https://www.hynetek.com",
                      "USB PD の受け側の IC。VSET の抵抗で頼む電圧を決める", pins, 7.62, -7.62)


def make_tlv431():
    """Diodes TLV431(1.24V のシャントの基準、SOT-23 の FTA)。ピンはデータシート DS32088 の
    Pin Assignments(SOT23): 1 REF、2 CATHODE、3 ANODE。TI など他社の SOT-23 は並びが違うので注意"""
    text = '  (symbol "TLV431" (pin_names (offset 0.254) hide) (in_bom yes) (on_board yes)\n'
    text += property_text("Reference", "U", 3.81, 3.81, justify="left")
    text += property_text("Value", "TLV431", 3.81, -3.81, justify="left")
    text += property_text("Footprint", "Package_TO_SOT_SMD:SOT-23", 0, -10.16, hidden=True)
    text += property_text("Datasheet", "https://www.diodes.com/assets/Datasheets/TLV431.pdf", 0, -12.7, hidden=True)
    text += property_text("ki_description", "1.24V のシャントの基準(±0.5% は B)。REF が 1.24V を超えるとカソードに電流を流す", 0, 0, hidden=True)
    # 形は TL431 の決まった描き方: 上(カソード)に向いた三角と、端の曲がった横棒。左から REF の線が三角へ
    text += '    (symbol "TLV431_0_1"\n'
    text += '      (polyline (pts (xy -1.27 -1.016) (xy 1.27 -1.016) (xy 0 1.016) (xy -1.27 -1.016)) (stroke (width 0.254) (type default)) (fill (type outline)))\n'
    text += '      (polyline (pts (xy -1.778 0.508) (xy -1.27 1.016) (xy 1.27 1.016) (xy 1.778 1.524)) (stroke (width 0.254) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy -2.54 0) (xy -0.635 0)) (stroke (width 0) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy 0 2.54) (xy 0 1.016)) (stroke (width 0) (type default)) (fill (type none)))\n'
    text += '      (polyline (pts (xy 0 -2.54) (xy 0 -1.016)) (stroke (width 0) (type default)) (fill (type none)))\n'
    text += '    )\n'
    text += '    (symbol "TLV431_1_1"\n'
    text += pin_text("input", -5.08, 0, 0, "REF", "1")
    text += pin_text("passive", 0, 5.08, 270, "K", "2")
    text += pin_text("passive", 0, -5.08, 90, "A", "3")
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
    text += make_ltc4079()
    text += make_husb238()
    text += make_tlv431()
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
    """電源の記号(GND・PWR_FLAG)を (x, y) に置く。angle は記号の回転"""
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
VERTICAL_TWO_PIN = ["Device:R", "Device:C", "Device:Polyfuse", "Device:Fuse"]
HORIZONTAL_TWO_PIN = ["Device:LED", "Device:D_Zener", NAME + ":D_TVS_Uni"]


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


def place(reference, lib_id, value, x, y, angle, nets, footprint="", lcsc="", datasheet="", long_pins=None):
    """記号を置き、ピンごとに短い線とラベルを付ける。
    long_pins: 線を長く(12.7mm)するピンの番号の一覧(GND の記号がとなりのラベルと重ならないように)
    nets: {ピンの番号: ネットの名前}。ネットの名前が "GND" なら電源の記号、"NC" ならつながない印"""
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
        stub_length = 2.54
        if long_pins and number in long_pins:
            stub_length = 12.7
        dx, dy = step(outward, stub_length)
        add_wire(end_x, end_y, end_x + dx, end_y + dy)
        tip_x = end_x + dx
        tip_y = end_y + dy
        if net == "GND":
            add_power("power:GND", tip_x, tip_y, 0)
        else:
            add_label(net, tip_x, tip_y, outward)
    items.append(symbol_text(lib_id, reference, value, x, y, angle, footprint, lcsc, datasheet, numbers))


def flag(net, x, y):
    """PWR_FLAG(このネットには電源がある、と ERC に教える印)をネットに付ける"""
    add_power("power:PWR_FLAG", x, y, 0)
    if net == "GND":
        add_wire(x, y, x, y + 2.54)
        add_power("power:GND", x, y + 2.54, 0)
    else:
        add_wire(x, y, x, y + 2.54)
        add_label(net, x, y + 2.54, 270)


# 足の形(KiCad の標準のライブラリ)
FP_R0603 = "Resistor_SMD:R_0603_1608Metric"
FP_R2512 = "Resistor_SMD:R_2512_6332Metric"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_LED0603 = "LED_SMD:LED_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_R0805 = "Resistor_SMD:R_0805_2012Metric"


def draw_input():
    """USB-C の入力: J1 → HUSB238(PD で 15V を頼む)、TVS D1、ポリスイッチ F1 → VBUS_F(充電 IC の入力)"""
    add_text("USB-C の入力(PD で 15V を受ける。15V を出せない充電器では充電しない)", 25.4, 30.48, 1.5)
    place("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "TYPE-C-31-M-12", 40.64, 76.2, 0,
          {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "S1": "GND",
           "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
           "A5": "CC1", "B5": "CC2",
           "A6": "NC", "B6": "NC", "A7": "NC", "B7": "NC", "A8": "NC", "B8": "NC"},
          footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", lcsc="C165948")
    # F1 を最初に置く(TVS が電圧を抑え続けるような故障でも、F1 が切れて TVS・HUSB238 を守る)
    place("F1", "Device:Polyfuse", "SMD1210-050-24V", 63.5, 109.22, 0, {"1": "VBUS", "2": "VBUS_F"},
          "Fuse:Fuse_1210_3225Metric", "C70096")
    place("D1", NAME + ":D_TVS_Uni", "SMF18A", 78.74, 109.22, 0, {"1": "VBUS_F", "2": "GND"},
          "Diode_SMD:D_SOD-123F", "C409420")
    place("C1", "Device:C", "2.2u 50V", 93.98, 109.22, 0, {"1": "VBUS_F", "2": "GND"}, FP_C0805, "C125847")
    # HUSB238: CC1・CC2 で充電器と話し、VSET の 14kΩ で 15V を頼む。ISET を GND にして 1.25A を頼む(いちばん小さい値)。
    # D+・D− は PD でない古い充電器を見分けるためだけなので使わない(USB-C の D+・D− は表裏で交互に並び、つなぐと線が交差する)
    place("U3", NAME + ":HUSB238", "HUSB238_002DD", 129.54, 76.2, 0,
          {"1": "VBUS_F", "4": "CC1", "5": "CC2", "2": "NC", "3": "NC",
           "8": "VSET", "9": "GND", "10": "NC", "6": "NC", "7": "NC", "11": "GND"},
          FP_DFN10, "C7471904", long_pins=["9"])
    place("R1", "Device:R", "14k", 165.1, 101.6, 0, {"1": "VSET", "2": "GND"}, FP_R0603, "C22803")
    # 電源の LED: 10V のツェナーを通すので、15V が来たときだけ点く(5V・9V・12V では点かない)
    place("R2", "Device:R", "1.5k", 124.46, 142.24, 0, {"1": "VBUS_F", "2": "PWR_Z"}, FP_R0603, "C22843")
    place("D3", "Device:D_Zener", "BZT52C10", 139.7, 157.48, 0, {"1": "PWR_Z", "2": "PWR_LED"}, "Diode_SMD:D_SOD-123", "C2103")
    place("D2", "Device:LED", "KT-0603G", 175.26, 157.48, 180, {"1": "GND", "2": "PWR_LED"}, FP_LED0603, "C12624")
    flag("VBUS", 66.04, 50.8)
    flag("VBUS_F", 116.84, 124.46)
    flag("GND", 50.8, 124.46)
    add_text("F1: ポリスイッチ(24V、0.5A まで、1.0A で切れる)。いちばん前に置き、TVS・HUSB238・充電 IC を守る。D1: TVS(18V まで流れない。29V で抑える)。C1: VIN のコンデンサ", 25.4, 185.42)
    add_text("U3: HUSB238。CC の Rd は中にある(5.1kΩ はいらない)。R1 = 14kΩ で 15V を頼み、なければ次に低い電圧を頼む(_002DD)", 25.4, 187.96)
    add_text("  D+・D−・GATE・SDA・SCL は使わない(つながない。D+・D− は PD でない古い充電器を見分けるためだけ)", 25.4, 190.5)
    add_text("ふだんの入力の電流は約 0.21A(15V)", 25.4, 193.04)
    add_text("D2・D3・R2: 15V が来たときだけ点く緑の LED((15 − 10 − 2)V / 1.5kΩ = 2mA)", 25.4, 195.58)


def draw_charger(x0, y0):
    """電池の充電 IC(LTC4079)とまわりの部品(U100・R101〜R106・C101〜C103・D101)"""
    add_text("電池の充電(LTC4079。3S をまとめて 200mA・12.47V で充電する)", x0, y0, 1.5)
    place("U100", NAME + ":LTC4079", "LTC4079", x0 + 80.0, y0 + 20.32, 0,
          {"1": "VBUS_F", "2": "EN", "3": "PROG", "4": "NC", "5": "GND",
           "10": "BAL3", "9": "FB", "8": "FBG", "7": "CHRG", "6": "TIMER", "11": "GND"},
          FP_DFN10, "C687269")
    row_y = y0 + 58.42
    place("C101", "Device:C", "2.2u 50V", x0 + 5.08, row_y, 0, {"1": "VBUS_F", "2": "GND"}, FP_C0805, "C125847")
    place("R101", "Device:R", "220k", x0 + 17.78, row_y, 0, {"1": "VBUS_F", "2": "EN"}, FP_R0603, "C22961")
    place("R102", "Device:R", "22k", x0 + 30.48, row_y, 0, {"1": "EN", "2": "GND"}, FP_R0603, "C31850")
    place("R103", "Device:R", "1.5k", x0 + 43.18, row_y, 0, {"1": "PROG", "2": "GND"}, FP_R0603, "C22843")
    place("C103", "Device:C", "56n", x0 + 55.88, row_y, 0, {"1": "TIMER", "2": "GND"}, FP_C0603, "C282072")
    place("R104", "Device:R", "215k 0.1%", x0 + 68.58, row_y, 0, {"1": "BAL3", "2": "FB"}, FP_R0603, "C861226")
    place("R105", "Device:R", "22.1k 0.1%", x0 + 86.36, row_y, 0, {"1": "FB", "2": "FBG"}, FP_R0603, "C723484")
    place("C102", "Device:C", "1u 50V", x0 + 104.14, row_y, 0, {"1": "BAL3", "2": "GND"}, FP_C0603, "C15849")
    place("R106", "Device:R", "10k", x0 + 116.84, row_y, 0, {"1": "VBUS_F", "2": "CHRG_LED"}, FP_R0603, "C25804")
    place("D101", "Device:LED", "KT-0603R", x0 + 137.16, row_y, 180, {"1": "CHRG", "2": "CHRG_LED"}, FP_LED0603, "C2286")
    add_text("R101・R102: EN。入力が 1.19V × 242k / 22k = 13.1V を超えたときだけ充電する(5V・9V・12V では止まっている)", x0, y0 + 73.66)
    add_text("R103: 充電の電流 = 250 × 1.19V / 1.5kΩ = 198mA。C103: 充電の時間の上限 56nF / 18.2nF = 3.1 時間。NTC は使わない(GND へ)", x0, y0 + 76.2)
    add_text("R104・R105: 満充電の電圧 = 1.170V × (1 + 215k / (22.1k + 160Ω)) = 12.47V(1 セル平均 4.16V)。160Ω は FBG の中のスイッチ", x0, y0 + 78.74)
    add_text("D101: 充電中に点く(赤)。電流が 1/10(20mA)まで下がると消える", x0, y0 + 81.28)


def draw_shunt(k, x0, y0):
    """セル k(1〜3)のシャント(U1k0・Q1k0・R1k1〜R1k6・C1k1)。
    セルが約 4.19V を超えようとすると、PNP が電流を R1k5・R1k6 へ逃がす"""
    plus = f"BAL{k}"
    minus = f"BAL{k - 1}"
    if k == 1:
        minus = "GND"
    n = f"1{k}"
    s = f"S{k}_"
    add_text(f"セル {k} のシャント({minus} が −、{plus} が +)", x0, y0, 1.5)
    place(f"R{n}1", "Device:R", "47.5k 0.1%", x0 + 5.08, y0 + 20.32, 0, {"1": plus, "2": s + "REF"}, FP_R0603, "C136962")
    place(f"R{n}2", "Device:R", "20k 0.1%", x0 + 22.86, y0 + 20.32, 0, {"1": s + "REF", "2": minus}, FP_R0603, "C723637")
    place(f"U{n}0", NAME + ":TLV431", "TLV431BFTA", x0 + 55.88, y0 + 20.32, 0,
          {"1": s + "REF", "2": s + "K", "3": minus}, "Package_TO_SOT_SMD:SOT-23", "C189220")
    place(f"R{n}4", "Device:R", "330", x0 + 73.66, y0 + 20.32, 0, {"1": s + "B", "2": s + "K"}, FP_R0603, "C23138")
    place(f"R{n}3", "Device:R", "4.7k", x0 + 86.36, y0 + 20.32, 0, {"1": plus, "2": s + "B"}, FP_R0603, "C23162")
    # BCX53(Nexperia、SOT89)のピンは 1 エミッタ・2 コレクタ・3 ベース(データシートの Table 3)。
    # KiCad の Transistor_BJT:BCX53 は 1 ベース・3 エミッタ(別のメーカーの並び)なので使わない
    place(f"Q{n}0", "Device:Q_PNP_ECB", "BCX53-16", x0 + 111.76, y0 + 20.32, 0,
          {"1": plus, "2": s + "C", "3": s + "B"}, "Package_TO_SOT_SMD:SOT-89-3", "C47787")
    place(f"R{n}5", "Device:R", "30 1W", x0 + 129.54, y0 + 20.32, 0, {"1": s + "C", "2": minus}, FP_R2512, "C309607")
    place(f"R{n}6", "Device:R", "30 1W", x0 + 142.24, y0 + 20.32, 0, {"1": s + "C", "2": minus}, FP_R2512, "C309607")
    place(f"C{n}1", "Device:C", "100n", x0 + 154.94, y0 + 20.32, 0, {"1": plus, "2": minus}, FP_C0603, "C14663")
    # ダンパ: セルの両端に 10µF と 1Ω を直列に。線のインダクタンスでシャントのループが発振しないように
    place(f"C{n}2", "Device:C", "10u 25V", x0 + 167.64, y0 + 20.32, 0, {"1": plus, "2": s + "D"}, FP_C0805, "C15850")
    place(f"R{n}7", "Device:R", "1", x0 + 180.34, y0 + 20.32, 0, {"1": s + "D", "2": minus}, FP_R0805, "C25271")
    add_text(f"R{n}1・R{n}2: 1.24V × (1 + 47.5k / 20k) + 0.15µA × 47.5k = 4.19V を超えると U{n}0 が電流を引く", x0, y0 + 38.1)
    add_text(f"U{n}0 → R{n}4 → Q{n}0 のベース: PNP が ON になり、R{n}5・R{n}6(並べて 15Ω)へ最大 約 0.25A 逃がす。R{n}3: ふだんは PNP を OFF に", x0, y0 + 40.64)
    add_text(f"C{n}2・R{n}7: ダンパ(10µF + 1Ω)。電池の線のインダクタンスがあってもシャントのループが発振しないように", x0, y0 + 43.18)


def draw_battery_connector(x, y):
    """電池のバランス端子 J2(JST-XH 4ピン)。1 番(電池の −)は GND"""
    add_text("電池のバランス端子(JST-XH 4ピン)", x - 15.24, y - 12.7, 1.5)
    add_text("充電の電流も 1 番と 4 番を通る", x - 15.24, y - 9.4)
    place("J2", "Connector_Generic:Conn_01x04", "B4B-XH-A", x, y, 0,
          {"1": "GND", "2": "BAL1", "3": "BAL2", "4": "BAT_P"},
          "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical", "C144395", long_pins=["1"])
    # F2: 電池の + のすぐ後ろのヒューズ。基板の上で BAL3 と GND がショートしても、電池の大きな電流を止める
    place("F2", "Device:Fuse", "0466.500NRHF", x + 22.86, y + 30.48, 0, {"1": "BAT_P", "2": "BAL3"},
          "Fuse:Fuse_1206_3216Metric", "C151133")
    add_text("F2: 0.5A のヒューズ(電池の + のすぐ後ろ)", x - 15.24, y + 38.1)
    add_text("1: GND = 電池の −(黒)", x - 15.24, y + 12.7)
    add_text("2: BAL1 = セル1 の +", x - 15.24, y + 15.24)
    add_text("3: BAL2 = セル2 の +", x - 15.24, y + 17.78)
    add_text("4: BAT_P = 電池の +(12.6V)。F2 を通って BAL3", x - 15.24, y + 20.32)


def draw_mounting_holes():
    """取り付けの穴(M3 × 4)"""
    for i in range(4):
        place(f"H{i + 1}", "Mechanical:MountingHole", "M3", 40.64 + i * 12.7, 215.9, 0, {},
              "MountingHole:MountingHole_3.2mm_M3")


def sheet_text():
    """回路図のファイル全体(A3。左に入力、真ん中に充電 IC とセル 1〜3 のシャント、右上に電池のバランス端子)"""
    draw_input()
    draw_charger(187.96, 30.48)
    draw_shunt(1, 187.96, 116.84)
    draw_shunt(2, 187.96, 165.1)
    draw_shunt(3, 187.96, 213.36)
    draw_battery_connector(375.92, 55.88)
    draw_mounting_holes()

    text = '(kicad_sch (version 20230121) (generator eeschema)\n\n'
    text += f'  (uuid {ROOT_UUID})\n\n'
    text += '  (paper "A3")\n\n'
    text += '  (title_block\n'
    text += '    (title "KOGUMA-Mk4 充電器(3S、PD 15V、LTC4079 + セルごとのシャント)")\n'
    text += '    (date "2026-11-29")\n'
    text += '    (rev "2.1")\n'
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
