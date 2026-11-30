"""充電器(KOGUMA-Mk4_Charger)の回路図を作るスクリプト(2026-11-29)

作るもの:
  KOGUMA-Mk4_Charger.kicad_sch  回路図(A2 1枚)
  KOGUMA-Mk4_Charger.kicad_sym  このプロジェクト用の記号(LTC4079、HUSB238、TLV431、単方向の TVS、BQ7718)
  sym-lib-table                 上の記号のライブラリを登録する
  KOGUMA-Mk4_Charger.pretty/    このプロジェクト用の足の形(BQ7718 の WSON-8 DPJ。KiCad の標準にない)
  fp-lib-table                  上の足の形のライブラリを登録する

回路: USB-C の PD で 15V を受け(HUSB238)、LTC4079 で 3S をまとめて定電流・定電圧で充電する。
セルごとのシャント(TLV431 + PNP + 抵抗)が、約 4.18V を超えようとしたセルの電流を横へ逃がす。
守り: BQ771817 がセルごとに 4.275V を見張り、超えたらラッチで止まったままにして、LTC4079 の入力を切る(Q205)。
基板の温度は NTC で見る(約 76°C で止まる)。
中身と部品の決め方は docs/charger.md。
KiCad 7 の形式(version 20230121)で書く。KiCad 9 でそのまま開ける(保存すると 9 の形式になる)。

ブロックの中(シャント・ラッチ・入力のスイッチ)は線(wire)でつなぎ、ブロックの間はピンごとに短い線とラベル(ネットの名前)を付けてつなぐ。
つながりは kicad-cli で書き出したネットリストを check_charger_net.py で確かめる。

走らせ方(リポジトリの一番上で):
  python3 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_sch.py
"""
import os
import re
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "KOGUMA-Mk4_Charger"
# KiCad の記号のライブラリの場所。環境変数 KICAD_SYMBOLS があればそちらを使う(Linux 以外で走らせるとき)
KICAD_SYMBOLS = os.environ.get("KICAD_SYMBOLS", "/usr/share/kicad/symbols")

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


FP_DPJ8 = NAME + ":TI_DPJ0008A_WSON-8_4x3mm_P0.65mm_EP2.3x2.3mm"


def make_bq7718():
    """TI BQ7718(セルごとの過電圧の見張り、WSON-8 DPJ 4 × 3mm)。ピンはデータシート SLUSAX1L の表 6-1。
    9 番は裏のパッド(VSS = GND へ)。BQ771817 は 4.275V・1 秒・OUT は超えると High(CMOS)"""
    pins = [
        ("power_in", -12.7, 5.08, 0, "VDD", "1"),
        ("input", -12.7, 2.54, 0, "V5", "2"),
        ("input", -12.7, 0, 0, "V4", "3"),
        ("input", -12.7, -2.54, 0, "V3", "4"),
        ("output", 12.7, 5.08, 180, "OUT", "8"),
        ("input", 12.7, 2.54, 180, "V2", "5"),
        ("input", 12.7, 0, 180, "V1", "6"),
        ("power_in", 12.7, -2.54, 180, "VSS", "7"),
        ("passive", 0, -10.16, 90, "EP", "9"),
    ]
    return box_symbol("BQ7718", "U", FP_DPJ8, "https://www.ti.com/lit/ds/symlink/bq7718.pdf",
                      "2〜5 セルの過電圧の見張り。どれかのセルが決まった電圧を超えると、遅れのあと OUT を出す", pins, 7.62, -7.62)


FP_USBC = NAME + ":USB_C_Receptacle_CUI_UJC-HP-3-SMT-TR"


def make_usbc_power():
    """CUI UJC-HP-3-SMT-TR(電源だけの USB-C、6 ピン、20V 3A。秋月 116438)。
    D+・D−・SBU のピンはない。VBUS(A9・B9)と GND(A12・B12・シェル S1)は同じ位置に重ね、1 本だけ見せる"""
    pins = [
        ("passive", 12.7, 2.54, 180, "VBUS", "A9"),
        ("passive", 12.7, 0, 180, "CC1", "A5"),
        ("passive", 12.7, -2.54, 180, "CC2", "B5"),
        ("passive", 0, -10.16, 90, "GND", "A12"),
    ]
    text = box_symbol("USB_C_PowerOnly_UJC-HP-3", "J", FP_USBC,
                      "https://www.cuidevices.com/product/resource/ujc-hp-3-smt-tr.pdf",
                      "電源だけの USB-C(VBUS・CC1・CC2・GND)", pins, 5.08, -7.62)
    # 重ねるピン(B9 は A9 と、B12・S1 は A12 と同じ位置。見えないピンにする)
    hidden = pin_text("passive", 12.7, 2.54, 180, "VBUS", "B9", hidden=True)
    hidden += pin_text("passive", 0, -10.16, 90, "GND", "B12", hidden=True)
    hidden += pin_text("passive", 0, -10.16, 90, "SHIELD", "S1", hidden=True)
    # box_symbol の最後のピンのあと(「    )\n  )\n」の前)に足す
    end = text.rfind("    )\n  )\n")
    return text[:end] + hidden + text[end:]


def project_library_text():
    """KOGUMA-Mk4_Charger.kicad_sym の中身"""
    text = '(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n'
    text += make_ltc4079()
    text += make_husb238()
    text += make_tlv431()
    text += make_tvs_uni()
    text += make_bq7718()
    text += make_usbc_power()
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


def to_sheet(x, y, angle, px, py, mirror=False):
    """記号の中の点(px, py。y は上が +)を、回路図の座標(y は下が +)にする。angle は記号の回転(反時計回り)。
    mirror が True なら、記号を上下に裏返す(KiCad の「X 軸で鏡に映す」。回転は 0 のときだけ使う)"""
    sx = px
    sy = -py
    if mirror:
        sy = py
    if angle == 0:
        return (x + sx, y + sy)
    if angle == 90:
        return (x + sy, y - sx)
    if angle == 180:
        return (x - sx, y - sy)
    if angle == 270:
        return (x - sy, y + sx)
    raise ValueError("回転は 0・90・180・270 だけ")


def pin_outward(pin_angle, symbol_angle, mirror=False):
    """ピンの外向き(本体から離れる向き)を、回路図の上での角度(0 が右、90 が上)で返す。
    mirror が True(記号を上下に裏返した)なら、上向きと下向きのピンを入れかえる"""
    if mirror:
        if pin_angle == 90:
            pin_angle = 270
        elif pin_angle == 270:
            pin_angle = 90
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
VERTICAL_TWO_PIN = ["Device:R", "Device:C", "Device:Polyfuse", "Device:Fuse", "Device:Thermistor_NTC"]
HORIZONTAL_TWO_PIN = ["Device:LED", "Device:D_Zener", NAME + ":D_TVS_Uni"]


def field_places(lib_id, x, y, angle):
    """Reference と Value を置く位置: [(x, y, justify, 隠すか), (x, y, justify, 隠すか)]"""
    if lib_id in VERTICAL_TWO_PIN:
        return [(x + 2.54, y - 1.27, "left", False), (x + 2.54, y + 1.27, "left", False)]
    # 横の部品(LED など)を縦に回して置いたときは、縦の部品と同じく右に並べる。
    # 回した記号では文字の寄せも逆向きに見えるので "right" と書く(見た目は左寄せになる)
    if lib_id in HORIZONTAL_TWO_PIN and angle in [90, 270]:
        return [(x + 2.54, y - 1.27, "right", False), (x + 2.54, y + 1.27, "right", False)]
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


def symbol_text(lib_id, reference, value, x, y, angle, footprint, lcsc, datasheet, pin_numbers, mirror=False):
    """記号を1つ置くときの文字列"""
    ref_place, val_place = field_places(lib_id, x, y, angle)
    # 項目の文字の向き: KiCad は記号を回すと項目の文字もいっしょに回して見せるので、
    # 縦に回した記号(90°・270°)の項目には 90 を書いて、横書きに見えるようにする
    field_angle = 0
    if angle in [90, 270]:
        field_angle = 90
    mirror_text = ""
    if mirror:
        mirror_text = " (mirror x)"
    text = f'  (symbol (lib_id "{lib_id}") (at {fmt(x)} {fmt(y)} {angle}){mirror_text} (unit 1)\n'
    # テスト用のパッドと取り付けの穴は部品がないので BOM に入れない(JLC の BOM で「LCSC の番号がない」と出ないように)。
    # J1(CUI の USB-C)は LCSC にない部品で、作者が秋月で買って手ではんだ付けするので、これも JLC の BOM に入れない
    in_bom = "yes"
    if reference.startswith("TP") or reference.startswith("H"):
        in_bom = "no"
    if reference == "J1":
        in_bom = "no"
    text += f'    (in_bom {in_bom}) (on_board yes) (dnp no)\n'
    text += f'    (uuid {new_uuid()})\n'
    text += f'    (property "Reference" "{reference}" (at {fmt(ref_place[0])} {fmt(ref_place[1])} {field_angle})\n      {effects_text(ref_place[2], ref_place[3])}\n    )\n'
    text += f'    (property "Value" "{value}" (at {fmt(val_place[0])} {fmt(val_place[1])} {field_angle})\n      {effects_text(val_place[2], val_place[3])}\n    )\n'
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


def place(reference, lib_id, value, x, y, angle, nets, footprint="", lcsc="", datasheet="", long_pins=None, mirror=False):
    """記号を置き、ピンごとに短い線とラベルを付ける。
    long_pins: 線を長く(12.7mm)するピンの番号の一覧(GND の記号がとなりのラベルと重ならないように)
    nets: {ピンの番号: ネットの名前}。ネットの名前が "GND" なら電源の記号、"NC" ならつながない印、
    "-" なら何も付けない(あとで wire() で線を引く)。ピンの先の位置は pin_at に覚える
    mirror: 記号を上下に裏返す(PNP のエミッタを上にするときなど)"""
    pins = use_symbol(lib_id)
    numbers = []
    done_points = []
    for number, px, py, pin_angle in pins:
        numbers.append(number)
        if number not in nets:
            raise KeyError(f"{reference} のピン {number} のネットが決まっていない")
        end_x, end_y = to_sheet(x, y, angle, px, py, mirror)
        pin_at[(reference, number)] = (round(end_x, 3), round(end_y, 3))
        # 同じ位置に重ねたピン(USB-C の GND・VBUS など)は1回だけつなぐ
        point = (round(end_x, 3), round(end_y, 3))
        if point in done_points:
            continue
        done_points.append(point)
        net = nets[number]
        if net == "-":
            continue
        if net == "NC":
            add_no_connect(end_x, end_y)
            continue
        outward = pin_outward(pin_angle, angle, mirror)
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
    items.append(symbol_text(lib_id, reference, value, x, y, angle, footprint, lcsc, datasheet, numbers, mirror))


pin_at = {}   # (部品, ピン) → ピンの先の位置(place が覚える)


def pin(reference, number):
    """place で置いた記号のピンの先の位置 (x, y)"""
    return pin_at[(reference, number)]


def wire(*points):
    """点を順に線でつなぐ。点は (x, y)。斜めにならないように、縦か横に並んだ点を渡す"""
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        if abs(x1 - x2) > 0.001 and abs(y1 - y2) > 0.001:
            raise ValueError(f"斜めの線になる: {points[i]} → {points[i + 1]}")
        add_wire(x1, y1, x2, y2)


def junction(x, y):
    """線が 3 本以上集まる所の黒い点"""
    items.append(f'  (junction (at {fmt(x)} {fmt(y)}) (diameter 0) (color 0 0 0 0)\n'
                 f'    (uuid {new_uuid()})\n  )\n')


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
    # J1 は電源だけの USB-C(CUI UJC-HP-3-SMT-TR、秋月 116438)。作者が手ではんだ付けする(JLC では付けない)。
    # 2026-11-30 に HRO の TYPE-C-31-M-12(16 ピン)から替えた。この充電器は D+・D−・SBU を使わないので 6 ピンで足りる
    place("J1", NAME + ":USB_C_PowerOnly_UJC-HP-3", "UJC-HP-3-SMT-TR", 40.64, 76.2, 0,
          {"A9": "VBUS", "B9": "VBUS", "A5": "CC1", "B5": "CC2",
           "A12": "GND", "B12": "GND", "S1": "GND"},
          footprint=FP_USBC)
    # uuid の番号を、16 ピンの USB-C だったときの続きにそろえる。
    # (ほかの部品の uuid が変わると、基板の部品と回路図の記号の結びつきが切れるため。前は J1 までで 37 個使っていた)
    global uuid_count
    if uuid_count < 37:
        uuid_count = 37
    # F1 を最初に置く(TVS が電圧を抑え続けるような故障でも、F1 が切れて TVS・HUSB238 を守る)
    place("F1", "Device:Polyfuse", "SMD1210-050-24V", 63.5, 109.22, 0, {"1": "VBUS", "2": "VBUS_F"},
          "Fuse:Fuse_1210_3225Metric", "C70096")
    place("D1", NAME + ":D_TVS_Uni", "SMF18A", 86.36, 109.22, 0, {"1": "VBUS_F", "2": "GND"},
          "Diode_SMD:D_SOD-123F", "C409420")
    place("C1", "Device:C", "2.2u 50V", 101.6, 109.22, 0, {"1": "VBUS_F", "2": "GND"}, FP_C0805, "C125847")
    # HUSB238: CC1・CC2 で充電器と話し、VSET の 14kΩ で 15V を頼む。ISET を GND にして 1.25A を頼む(いちばん小さい値)。
    # D+・D− は PD でない古い充電器を見分けるためだけなので使わない(USB-C の D+・D− は表裏で交互に並び、つなぐと線が交差する)
    place("U3", NAME + ":HUSB238", "HUSB238_002DD", 129.54, 76.2, 0,
          {"1": "VBUS_F", "4": "CC1", "5": "CC2", "2": "NC", "3": "NC",
           "8": "VSET", "9": "GND", "10": "NC", "6": "NC", "7": "NC", "11": "GND"},
          FP_DFN10, "C7471904", long_pins=["9"])
    place("R1", "Device:R", "14k", 165.1, 101.6, 0, {"1": "VSET", "2": "GND"}, FP_R0603, "C22803")
    # 電源の LED: 10V のツェナーを通すので、15V が来たときだけ点く(5V・9V では点かない。12V では暗く点くことがある)
    place("R2", "Device:R", "1.5k", 124.46, 142.24, 0, {"1": "VBUS_F", "2": "PWR_Z"}, FP_R0603, "C22843")
    place("D3", "Device:D_Zener", "BZT52C10", 139.7, 157.48, 0, {"1": "PWR_Z", "2": "PWR_LED"}, "Diode_SMD:D_SOD-123", "C19077408")
    # 白の LED(JLC の基本部品。緑は拡張部品になる)
    place("D2", "Device:LED", "KT-0603W", 175.26, 157.48, 180, {"1": "GND", "2": "PWR_LED"}, FP_LED0603, "C2290")
    # テスト用のパッド(基板の上の丸いパッド。テスターを当てる)
    place("TP1", "Connector:TestPoint", "VBUS_F", 33.02, 152.4, 0, {"1": "VBUS_F"}, "TestPoint:TestPoint_Pad_D1.0mm")
    place("TP2", "Connector:TestPoint", "GND", 45.72, 152.4, 0, {"1": "GND"}, "TestPoint:TestPoint_Pad_D1.0mm")
    add_text("TP1・TP2: 入力の電圧(15V)を測る", 25.4, 165.1)
    flag("VBUS", 66.04, 50.8)
    flag("VBUS_F", 116.84, 124.46)
    flag("GND", 50.8, 124.46)
    add_text("F1: ポリスイッチ(24V、0.5A まで、1.0A で切れる)。いちばん前に置き、TVS・HUSB238・充電 IC を守る。D1: TVS(18V まで流れない。29V で抑える)。C1: VIN のコンデンサ", 25.4, 185.42)
    add_text("U3: HUSB238。CC の Rd は中にある(5.1kΩ はいらない)。R1 = 14kΩ で 15V を頼み、なければ次に低い電圧を頼む(_002DD)", 25.4, 187.96)
    add_text("  D+・D−・GATE・SDA・SCL は使わない(つながない。D+・D− は PD でない古い充電器を見分けるためだけ)", 25.4, 190.5)
    add_text("ふだんの入力の電流は約 0.21A(15V)", 25.4, 193.04)
    add_text("D2・D3・R2: 15V が来たときだけ点く白の LED((15 − 10 − 3)V / 1.5kΩ = 1.3mA)", 25.4, 195.58)
    add_text("R1 が付いていないと HUSB238 は 20V を頼む。組み立てたら TP1 が 15V か確かめる", 25.4, 198.12)


def draw_charger(x0, y0):
    """電池の充電 IC(LTC4079)とまわりの部品(U100・R101〜R106・C101〜C103・D101)"""
    add_text("電池の充電(LTC4079。3S をまとめて 200mA・12.47V で充電する)", x0, y0, 1.5)
    place("U100", NAME + ":LTC4079", "LTC4079", x0 + 80.0, y0 + 20.32, 0,
          {"1": "IN_SW", "2": "EN", "3": "PROG", "4": "NTCBIAS", "5": "NTC",
           "10": "BAL3", "9": "FB", "8": "FBG", "7": "CHRG", "6": "TIMER", "11": "GND"},
          FP_DFN10, "C687269")
    row_y = y0 + 58.42
    # LTC4079 の IN は IN_SW(VBUS_F から Q205 のスイッチを通ったもの。見張りが働くと切れる)
    place("C101", "Device:C", "2.2u 50V", x0 + 5.08, row_y, 0, {"1": "IN_SW", "2": "GND"}, FP_C0805, "C125847")
    # IN_SW は FET(Q205)を通った電源なので、ERC に「電源がある」と教える
    flag("IN_SW", x0 + 5.08, row_y - 22.86)
    place("R101", "Device:R", "220k", x0 + 17.78, row_y, 0, {"1": "IN_SW", "2": "EN"}, FP_R0603, "C22961")
    place("R102", "Device:R", "22k", x0 + 30.48, row_y, 0, {"1": "EN", "2": "GND"}, FP_R0603, "C31850")
    place("R103", "Device:R", "1.5k", x0 + 43.18, row_y, 0, {"1": "PROG", "2": "GND"}, FP_R0603, "C22843")
    place("C103", "Device:C", "47n", x0 + 55.88, row_y, 0, {"1": "TIMER", "2": "GND"}, FP_C0603, "C1622")
    place("R104", "Device:R", "215k 0.1%", x0 + 68.58, row_y, 0, {"1": "SNS_FB", "2": "FB"}, FP_R0603, "C861226")
    place("R105", "Device:R", "22.1k 0.1%", x0 + 86.36, row_y, 0, {"1": "FB", "2": "FBG"}, FP_R0603, "C723484")
    # C102 は LTC4079 のすぐそば(熱い)なので、85°C までの X5R ではなく、125°C までの X7R(8 回目のレビュー)
    place("C102", "Device:C", "1u 25V X7R", x0 + 104.14, row_y, 0, {"1": "BAL3", "2": "GND"}, FP_C0603, "C29936")
    place("R106", "Device:R", "10k", x0 + 116.84, row_y, 0, {"1": "VBUS_F", "2": "CHRG_LED"}, FP_R0603, "C25804")
    place("D101", "Device:LED", "KT-0603R", x0 + 142.24, row_y, 180, {"1": "CHRG", "2": "CHRG_LED"}, FP_LED0603, "C2286")
    add_text("R101・R102: EN。入力が 1.19V × 242k / 22k = 13.1V を超えたときだけ充電する(5V・9V では止まっている。12V はほとんど充電しない)", x0, y0 + 73.66)
    add_text("R103: 充電の電流 = 250 × 1.19V / 1.5kΩ = 198mA。C103: 1 回の充電の時間 47nF / 18.2nF = 2.6 時間(届かなければ 5 回まで やり直す)", x0, y0 + 76.2)
    add_text("R104・R105: 満充電の電圧 = 1.170V × (1 + 215k / (22.1k + 160Ω)) = 12.47V(1 セル平均 4.16V)。160Ω は FBG の中のスイッチ。R104 の上は SNS_FB(F2 の出口から 0Ω の R304 で別に引いた線)", x0, y0 + 78.74)
    add_text("D101: 充電中に点く(赤)。電流が 1/10(20mA)まで下がると消える。TP3: PROG の電圧から充電の電流がわかる(V × 250 / 1.5kΩ)", x0, y0 + 81.28)
    add_text("NTCBIAS・NTC: 基板の温度を見る(R107・R108・TH1 は左下の「守り」)。約 76°C より熱いと充電を止める", x0, y0 + 83.82)
    # TP3 は 10kΩ を通して PROG を測る(PROG のピンは 50pF より小さく。テスターの線の容量で充電のループが発振しないように)
    place("R109", "Device:R", "10k", x0 + 160.02, row_y, 0, {"1": "PROG", "2": "PROG_TP"}, FP_R0603, "C25804")
    place("TP3", "Connector:TestPoint", "PROG", x0 + 172.72, y0 + 50.8, 0, {"1": "PROG_TP"}, "TestPoint:TestPoint_Pad_D1.0mm")


def draw_shunt(cell, x0, y0):
    """セル cell(1〜3)のシャント(U1k0・Q1k0・R1k1〜R1k8・C1k1・C1k2・D1k1)。
    セルが約 4.18V を超えようとすると、PNP が電流を R1k5・R1k6 へ逃がす。
    ブロックの中は線でつなぎ、ほかのブロックとは名前(ラベル)でつなぐ。
    電圧を測る側(分圧の両端と TLV431 のアノード)は、電流の流れる BAL ではなく、ヒューズの出口から別に引いた SNS で測る"""
    plus = f"BAL{cell}"
    minus = f"BAL{cell - 1}"
    sense_plus = f"SNS{cell}"
    sense_minus = f"SNS{cell - 1}"
    if cell == 1:
        minus = "GND"
        sense_minus = "GND"
    num = f"1{cell}"
    prefix = f"S{cell}_"
    add_text(f"セル {cell} のシャント(+ は {plus}、− は {minus}。電圧は {sense_plus}・{sense_minus} で測る)", x0, y0, 1.5)
    # 縦の位置: top_y = 電池の + の線(上)、bottom_y = 電池の − の線(下)
    top_y = y0 + 5.08
    bottom_y = top_y + 38.1
    yb = top_y + 7.62      # PNP のベース(S_B)
    yk = top_y + 15.24     # TLV431 のカソード(S_K)、逃がす電流の線(S_C)
    yr = top_y + 20.32     # REF
    ysm = top_y + 35.56    # 測る側の −
    # 横の位置
    xa = x0 + 5.08     # 分圧
    xu = x0 + 22.86    # TLV431・R1k4
    xc = x0 + 33.02    # R1k3
    xq = x0 + 43.18    # PNP
    xs = x0 + 45.72    # PNP のコレクタ・エミッタの列、R1k5
    x6 = xs + 10.16    # R1k6
    x8 = xs + 20.32    # R1k8・D1k1
    xc1 = xs + 30.48   # C1k1
    xd = xs + 40.64    # C1k2・R1k7
    xr = xs + 45.72    # 線の右の端(ラベル)

    place(f"R{num}1", "Device:R", "47.5k 0.1%", xa, top_y + 8.89, 0, {"1": sense_plus, "2": "-"}, FP_R0603, "C136962")
    place(f"R{num}2", "Device:R", "20k 0.1%", xa, top_y + 29.21, 0, {"1": "-", "2": "-"}, FP_R0603, "C723637")
    place(f"U{num}0", NAME + ":TLV431", "TLV431BFTA", xu, yr, 0, {"1": "-", "2": "-", "3": "-"},
          "Package_TO_SOT_SMD:SOT-23", "C189220")
    place(f"R{num}4", "Device:R", "330", xu, top_y + 11.43, 0, {"1": "-", "2": "-"}, FP_R0603, "C23138")
    place(f"R{num}3", "Device:R", "4.7k", xc, top_y + 3.81, 0, {"1": "-", "2": "-"}, FP_R0603, "C23162")
    # BCX53 の足の番号はメーカーで違う: Nexperia は 1 エミッタ・2 コレクタ・3 ベース(右から数える)、
    # Infineon・KiCad の記号は 1 ベース・2 コレクタ・3 エミッタ(左から数える)。
    # 足の位置は同じ(放熱板を上にして上から見ると、左がベース・右がエミッタ。Nexperia のデータシートの Table 3 の図)。
    # KiCad の SOT-89-3 の足の形は、放熱板を上にすると 1 番が左 → 1 番 = ベースで正しい。
    # 記号は上下に裏返して、エミッタを上(電池の +)にする
    place(f"Q{num}0", "Transistor_BJT:BCX53", "BCX53-16", xq, yb, 0, {"1": "-", "2": "-", "3": "-"},
          "Package_TO_SOT_SMD:SOT-89-3", "C47787", mirror=True)
    place(f"R{num}5", "Device:R", "30 1W", xs, top_y + 19.05, 0, {"1": "-", "2": "-"}, FP_R2512, "C309607")
    place(f"R{num}6", "Device:R", "30 1W", x6, top_y + 19.05, 0, {"1": "-", "2": "-"}, FP_R2512, "C309607")
    place(f"R{num}8", "Device:R", "1k", x8, top_y + 19.05, 0, {"1": "-", "2": "-"}, FP_R0603, "C21190")
    place(f"D{num}1", "Device:LED", "KT-0603R", x8, top_y + 29.21, 90, {"1": "-", "2": "-"}, FP_LED0603, "C2286")
    place(f"C{num}1", "Device:C", "100n", xc1, top_y + 3.81, 0, {"1": "-", "2": "-"}, FP_C0603, "C14663")
    place(f"C{num}2", "Device:C", "22u 25V", xd, top_y + 3.81, 0, {"1": "-", "2": "-"}, FP_C0805, "C45783")
    place(f"R{num}7", "Device:R", "0.33", xd, top_y + 13.97, 0, {"1": "-", "2": "-"}, FP_R0805, "C52548")

    # 電池の + の線(top_y): R1k3、PNP のエミッタ、C1k1、C1k2
    wire(pin(f"Q{num}0", "3"), (xs, top_y))
    wire((xc, top_y), (xs, top_y), (xc1, top_y), (xd, top_y), (xr, top_y))
    junction(xs, top_y)
    junction(xc1, top_y)
    junction(xd, top_y)
    add_label(plus, xr, top_y, 0)
    # REF: 分圧の真ん中 → TLV431 の REF
    wire(pin(f"R{num}1", "2"), (xa, yr), pin(f"R{num}2", "1"))
    wire((xa, yr), pin(f"U{num}0", "1"))
    junction(xa, yr)
    add_label(prefix + "REF", xa, yr, 180)
    # K: TLV431 のカソード = R1k4 の下(同じ点)
    add_label(prefix + "K", xu, yk, 180)
    # ベース: R1k4 の上、R1k3 の下、PNP のベース
    wire(pin(f"R{num}4", "1"), (xc, yb), pin(f"Q{num}0", "1"))
    junction(xc, yb)
    add_label(prefix + "B", xc, yb, 270)
    # コレクタ(逃がす電流): PNP のコレクタ → R1k5・R1k6・R1k8
    wire(pin(f"Q{num}0", "2"), (xs, yk), (x6, yk), (x8, yk))
    junction(xs, yk)
    junction(x6, yk)
    add_label(prefix + "C", xs, yk, 180)
    # LED: R1k8 の下 → D1k1 のアノード
    wire(pin(f"R{num}8", "2"), (x8, top_y + 24.13), pin(f"D{num}1", "2"))
    add_label(prefix + "L", x8, top_y + 24.13, 0)
    # ダンパ: C1k2 の下 → R1k7 の上
    wire(pin(f"C{num}2", "2"), (xd, top_y + 8.89), pin(f"R{num}7", "1"))
    add_label(prefix + "D", xd, top_y + 8.89, 0)
    # 電池の − の線(bottom_y)
    wire(pin(f"R{num}5", "2"), (xs, bottom_y))
    wire(pin(f"R{num}6", "2"), (x6, bottom_y))
    wire(pin(f"D{num}1", "1"), (x8, bottom_y))
    wire(pin(f"C{num}1", "2"), (xc1, bottom_y))
    wire(pin(f"R{num}7", "2"), (xd, bottom_y))
    wire((xs, bottom_y), (x6, bottom_y), (x8, bottom_y), (xc1, bottom_y), (xd, bottom_y), (xr, bottom_y))
    junction(x6, bottom_y)
    junction(x8, bottom_y)
    junction(xc1, bottom_y)
    junction(xd, bottom_y)
    if minus == "GND":
        add_power("power:GND", xr, bottom_y, 0)
    else:
        add_label(minus, xr, bottom_y, 0)
    # 測る側の −: 分圧の下と TLV431 のアノード
    wire(pin(f"R{num}2", "2"), (xa, ysm), (xu, ysm), pin(f"U{num}0", "3"))
    if sense_minus == "GND":
        add_power("power:GND", xa, ysm, 0)
    else:
        add_label(sense_minus, xa, ysm, 180)

    # 説明(右に書く)
    tx = x0 + 99.06
    if cell == 1:
        add_text(f"R111・R112: (1.24V − 3mV) × (1 + 47.5k / 20k) + 0.15µA × 47.5k = 約 4.18V(25°C で 4.14〜4.24V)を超えると U110 が電流を引く", tx, top_y)
        add_text("  3mV は、カソードの電圧(約 3.5V)で REF が下がる分(ΔVREF/ΔVKA = −1.5mV/V)", tx, top_y + 2.54)
        add_text("U110 → R114 → Q110 のベース: PNP が ON になり、R115・R116(並べて 15Ω)へ最大 約 0.25A 逃がす", tx, top_y + 5.08)
        add_text("R113: ふだんは PNP を OFF にしておく(TLV431 が 80µA を流すまで)", tx, top_y + 7.62)
        add_text("C112・R117: ダンパ(22µF + 0.33Ω)。電池の線のインダクタンスがあってもシャントのループが発振しないように", tx, top_y + 10.16)
        add_text("R118・D111: シャントが流れていると点く(0.2A で約 1mA)。USB を挿していないのに点き続けたら、すぐ電池を外す", tx, top_y + 12.7)
        add_text("SNS1〜SNS3: ヒューズの出口から 0Ω(R301〜R303)で分けた、電流の流れない測る線(BAL の線の電圧の落ちを入れないため)", tx, top_y + 15.24)
    else:
        add_text(f"セル 1 と同じ(部品の番号は 1{cell}x)", tx, top_y)


def draw_battery_connector(x, y):
    """電池のバランス端子 J2(JST-XH 4ピン)。1 番(電池の −)は GND"""
    add_text("電池のバランス端子(JST-XH 4ピン)", x - 15.24, y - 12.7, 1.5)
    add_text("充電の電流も 1 番と 4 番を通る", x - 15.24, y - 9.4)
    place("J2", "Connector_Generic:Conn_01x04", "B4B-XH-A", x, y, 0,
          {"1": "GND", "2": "BAT_B1", "3": "BAT_B2", "4": "BAT_P"},
          "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical", "C144395", long_pins=["1"])
    # F2〜F4: 電池の線のすぐ後ろのヒューズ(速断)。基板の上でどの 2 本がショートしても、電池の大きな電流を止める。
    # 1 番(GND)にはいらない(どのショートも 2〜4 番のどれかを通る)。
    # F2(電池の +)は 0.5A: LTC4079 の IN と BAT がショートして壊れたとき、電池に 1A(5C)近く入るのを止める
    place("F2", "Device:Fuse", "0466.500", x + 10.16, y + 38.1, 0, {"1": "BAT_P", "2": "BAL3"},
          "Fuse:Fuse_1206_3216Metric", "C151133")
    place("F3", "Device:Fuse", "0466002", x + 22.86, y + 38.1, 0, {"1": "BAT_B2", "2": "BAL2"},
          "Fuse:Fuse_1206_3216Metric", "C3105")
    place("F4", "Device:Fuse", "0466002", x + 35.56, y + 38.1, 0, {"1": "BAT_B1", "2": "BAL1"},
          "Fuse:Fuse_1206_3216Metric", "C3105")
    add_text("F2: 0.5A(0466.500NRHF、0.25Ω)、F3・F4: 2A(0466002.NRHF、0.03Ω)。速断", x - 15.24, y + 53.34)
    # R301〜R304: 0Ω。ヒューズの出口で、電流の流れる BAL と、電圧を測る SNS を分ける(ケルビン)。
    # シャントの分圧・TLV431 のアノード・FB は SNS につなぐ。BAL の線の電圧の落ち(0.2A で数 mV)を測らないように。
    # (ネットタイの足の形は、KiCad 7 の DRC で線が銅の形に触れると引っかかるので、0Ω の抵抗にした)
    place("R303", "Device:R", "0", x + 5.08, y + 68.58, 0, {"1": "BAL3", "2": "SNS3"}, FP_R0603, "C21189")
    # R304: FB(R104 の上)用の 0Ω を R303 と分ける。1 個がはがれても、満充電の電圧の制御とセル 3 のシャントを
    # 同時には失わないように
    place("R304", "Device:R", "0", x + 35.56, y + 68.58, 0, {"1": "BAL3", "2": "SNS_FB"}, FP_R0603, "C21189")
    place("R302", "Device:R", "0", x + 15.24, y + 68.58, 0, {"1": "BAL2", "2": "SNS2"}, FP_R0603, "C21189")
    place("R301", "Device:R", "0", x + 25.4, y + 68.58, 0, {"1": "BAL1", "2": "SNS1"}, FP_R0603, "C21189")
    add_text("R301〜R304: 0Ω(BAL と SNS を、ヒューズの出口の 1 点だけでつなぐ。R304 は FB 用)", x - 15.24, y + 88.9)
    add_text("1: GND = 電池の −(黒)", x - 15.24, y + 12.7)
    add_text("2: BAT_B1 = セル1 の +。F4 を通って BAL1", x - 15.24, y + 15.24)
    add_text("3: BAT_B2 = セル2 の +。F3 を通って BAL2", x - 15.24, y + 17.78)
    add_text("4: BAT_P = 電池の +(12.6V)。F2 を通って BAL3", x - 15.24, y + 20.32)


def draw_protection(x0, y0):
    """守り: セルごとの過電圧の見張り(U200・R201〜R204・C201〜C204)と、止まったままにする回路(ラッチ: Q203・Q204・
    R205〜R208・C205・D202・D201)、EN を下げる FET(Q201)、基板の温度(R107・R108・TH1。LTC4079 の NTC へ)"""
    add_text("守り(過電圧の見張りと、基板の温度)", x0, y0, 1.5)
    # 1 段目: BQ771817 と、EN を下げる FET(Q201)
    # BQ771817: 3 セルのつなぎ方はデータシートの図 9-10(V5・V4・V3 をまとめてセル 3 の + へ)
    place("U200", NAME + ":BQ7718", "BQ771817DPJR", x0 + 30.48, y0 + 17.78, 0,
          {"1": "OVP_VDD", "2": "OVP_V3", "3": "OVP_V3", "4": "OVP_V3",
           "8": "OVP", "7": "GND", "6": "OVP_V1", "5": "OVP_V2", "9": "GND"},
          FP_DPJ8, "C555147")
    # ラッチが入ると(OVP_L が High): Q201 が EN を GND へ(LTC4079 を止める)。
    # (HUSB238 の VSET を下げて 5V に落とす FET も考えたが、やめた: VSET を下げると HUSB238 の過電圧の保護
    #  (頼んだ電圧の 1.2 倍)で VBUS が切れ、ラッチがほどけて、充電をくり返すおそれがあるため)
    place("Q201", "Transistor_FET:2N7002", "2N7002", x0 + 66.04, y0 + 20.32, 0,
          {"1": "OVP_L", "2": "GND", "3": "EN"}, "Package_TO_SOT_SMD:SOT-23", "C8545")
    # OVP_VDD は抵抗を通った電源なので、ERC に「電源がある」と教える
    flag("OVP_VDD", x0 + 121.92, y0 + 12.7)

    # 2 段目: 見張りの入力の RC(データシートの表 9-1: RIN = 1kΩ(この値で合わせてある)、CIN = 0.01〜0.1µF、
    # RVD = 100Ω〜1kΩ、CVD = 0.1µF)。電池の線はヒューズの前(J2 の側、BAT_*)から取る:
    # ヒューズが切れても本当のセルの電圧を見るため。入力には 1kΩ が入るので、この先がショートしても数 mA で止まる
    row_y = y0 + 48.26
    # R201 は 1206(0.25W): C201 がショートしても 12.6V / 1kΩ = 0.16W で焼けないように(ヒューズの前の電池の線)
    place("R201", "Device:R", "1k", x0 + 5.08, row_y, 0, {"1": "BAT_P", "2": "OVP_VDD"}, "Resistor_SMD:R_1206_3216Metric", "C4410")
    place("C201", "Device:C", "100n", x0 + 17.78, row_y, 0, {"1": "OVP_VDD", "2": "GND"}, FP_C0603, "C14663")
    place("R202", "Device:R", "1k", x0 + 30.48, row_y, 0, {"1": "BAT_P", "2": "OVP_V3"}, FP_R0603, "C21190")
    place("R203", "Device:R", "1k", x0 + 43.18, row_y, 0, {"1": "BAT_B2", "2": "OVP_V2"}, FP_R0603, "C21190")
    place("R204", "Device:R", "1k", x0 + 55.88, row_y, 0, {"1": "BAT_B1", "2": "OVP_V1"}, FP_R0603, "C21190")
    place("C202", "Device:C", "100n", x0 + 68.58, row_y, 0, {"1": "OVP_V3", "2": "OVP_V2"}, FP_C0603, "C14663")
    place("C203", "Device:C", "100n", x0 + 81.28, row_y, 0, {"1": "OVP_V2", "2": "OVP_V1"}, FP_C0603, "C14663")
    place("C204", "Device:C", "100n", x0 + 93.98, row_y, 0, {"1": "OVP_V1", "2": "GND"}, FP_C0603, "C14663")

    # 3 段目: ラッチ(止まったままにする)。BQ771817 は 0〜100mV 下がると自分で戻るので、
    # 一度働いたら USB を抜くまで止まったままにする(シャントが壊れたことを見落とさないように)。
    #   OVP(High)→ D202 → OVP_L が上がる → Q203 が ON → Q204(P チャネル)のゲートが下がる → Q204 が ON →
    #   OVP_L を VBUS_F につなぎ続ける。USB を抜くと VBUS_F がなくなり、元に戻る。
    # Q204 の VGS は ±12V までなので、R207・R208 で半分にする(15V のとき −7.5V)。
    # OVP の LED(D201)は Q203 が ON のときだけ点く(VBUS_F → R206 → D201 → Q203)。BQ771817 の OUT に LED の電流を負わせない
    yq = y0 + 71.12
    xp = x0 + 50.8
    yl = yq + 25.4          # OVP_L の線
    xl0 = xp - 17.78        # OVP_L の線の左の端(Q203 のゲートから下りてくる所)
    xled = xp - 33.02       # R206・D201 の列
    place("Q204", "Transistor_FET:AO3401A", "AO3401A", xp, yq, 0, {"1": "-", "2": "-", "3": "-"},
          "Package_TO_SOT_SMD:SOT-23", "C15127", mirror=True)
    place("R208", "Device:R", "10k", xp - 7.62, yq - 3.81, 0, {"1": "-", "2": "-"}, FP_R0603, "C25804")
    place("R207", "Device:R", "10k", xp - 7.62, yq + 3.81, 0, {"1": "-", "2": "-"}, FP_R0603, "C25804")
    place("Q203", "Transistor_FET:2N7002", "2N7002", xp - 10.16, yq + 12.7, 0, {"1": "-", "2": "GND", "3": "-"},
          "Package_TO_SOT_SMD:SOT-23", "C8545")
    place("R206", "Device:R", "4.7k", xled, yq - 3.81, 0, {"1": "-", "2": "-"}, FP_R0603, "C23162")
    place("D201", "Device:LED", "KT-0603R", xled, yq + 3.81, 90, {"1": "-", "2": "-"}, FP_LED0603, "C2286")
    place("D202", "Diode:1N4148W", "1N4148W", xl0 - 3.81, yl, 180, {"2": "OVP", "1": "-"},
          "Diode_SMD:D_SOD-123", "C81598")
    place("C205", "Device:C", "100n", xp + 10.16, yl + 3.81, 0, {"1": "-", "2": "GND"}, FP_C0603, "C14663")
    place("R205", "Device:R", "100k", xp + 20.32, yl + 3.81, 0, {"1": "-", "2": "GND"}, FP_R0603, "C25803")
    # VBUS_F の線: R206 の上、R208 の上、Q204 のソース
    wire(pin("R206", "1"), (xp - 17.78, yq - 7.62), pin("R208", "1"), (xp + 2.54, yq - 7.62), (xp + 7.62, yq - 7.62))
    wire(pin("Q204", "2"), (xp + 2.54, yq - 7.62))
    junction(xp - 7.62, yq - 7.62)
    junction(xp + 2.54, yq - 7.62)
    add_label("VBUS_F", xp + 7.62, yq - 7.62, 0)
    # Q204 のゲート: R208 の下・R207 の上
    wire(pin("R208", "2"), pin("Q204", "1"))
    junction(xp - 7.62, yq)
    add_label("OVP_PG", xp - 10.16, yq, 270)
    # Q203 のドレイン = R207 の下(同じ点)。OVP の LED のカソードもここへ
    wire(pin("D201", "1"), (xp - 20.32, yq + 7.62), pin("R207", "2"))
    junction(xp - 7.62, yq + 7.62)
    add_label("OVP_N", xp - 20.32, yq + 7.62, 0)
    # R206 の下 = D201 のアノード(同じ点)
    add_label("OVP_LED", xled, yq, 0)
    # OVP_L の線: D202 のカソード、Q203 のゲート、Q204 のドレイン、C205、R205。右の端のラベルで Q201 のゲートへ
    wire(pin("Q203", "1"), (xl0, yq + 12.7), (xl0, yl))
    wire(pin("Q204", "3"), (xp + 2.54, yl))
    wire(pin("D202", "1"), (xp + 2.54, yl), (xp + 10.16, yl), (xp + 20.32, yl), (xp + 25.4, yl))
    junction(xl0, yl)
    junction(xp + 2.54, yl)
    junction(xp + 10.16, yl)
    junction(xp + 20.32, yl)
    add_label("OVP_L", xp + 25.4, yl, 0)
    # C206: Q204 のゲートとソースの間。VBUS が速く立ち上がったとき(USB を挿した瞬間)に、
    # Q204 のゲートが遅れて一瞬 ON になり、ラッチが勝手に入るのを防ぐ
    # (C206 の上は VBUS_F の線、下は Q204 のゲート(R208 と R207 の間))
    place("C206", "Device:C", "10n", xp - 17.78, yq - 3.81, 0, {"1": "-", "2": "-"}, FP_C0603, "C57112")
    wire(pin("C206", "2"), (xp - 10.16, yq), (xp - 7.62, yq))
    junction(xp - 17.78, yq - 7.62)

    # 入力のスイッチ(Q205・Q206・R209・R210): VBUS_F と LTC4079 の IN(IN_SW)の間。見張りが働くと切る。
    # LTC4079 の中の素子が ON のまま壊れると、EN を下げても電池への電流は止まらないので、その前で切る。
    #   ふだん: OVP_N は R207・R208 で VBUS_F まで上がっている → Q206 が ON → Q205 のゲートが下がる → Q205 が ON
    #   見張りが働く: Q203 が ON → OVP_N が 0V → Q206 が OFF → Q205 のゲートが R209 で上がる → Q205 が OFF
    # Q205 の VGS は R209・R210 で半分にする(15V のとき −7.5V)
    xw = x0 + 116.84
    place("Q205", "Transistor_FET:AO3401A", "AO3401A", xw, yq, 0, {"1": "-", "2": "-", "3": "IN_SW"},
          "Package_TO_SOT_SMD:SOT-23", "C15127", mirror=True)
    place("R209", "Device:R", "100k", xw - 7.62, yq - 3.81, 0, {"1": "-", "2": "-"}, FP_R0603, "C25803")
    place("R210", "Device:R", "100k", xw - 7.62, yq + 3.81, 0, {"1": "-", "2": "-"}, FP_R0603, "C25803")
    place("Q206", "Transistor_FET:2N7002", "2N7002", xw - 10.16, yq + 12.7, 0, {"1": "OVP_N", "2": "GND", "3": "-"},
          "Package_TO_SOT_SMD:SOT-23", "C8545")
    wire(pin("R209", "1"), (xw + 2.54, yq - 7.62), (xw + 7.62, yq - 7.62))
    wire(pin("Q205", "2"), (xw + 2.54, yq - 7.62))
    junction(xw + 2.54, yq - 7.62)
    add_label("VBUS_F", xw + 7.62, yq - 7.62, 0)
    wire(pin("R209", "2"), pin("Q205", "1"))
    junction(xw - 7.62, yq)
    add_label("SW_G", xw - 7.62, yq, 180)
    add_label("SW_N", xw - 7.62, yq + 7.62, 180)

    # 4 段目: 基板の温度: NTCBIAS → R107(10k)→ NTC → R108(3.9k)→ TH1(10k の NTC)→ GND
    row4 = y0 + 121.92
    place("R107", "Device:R", "10k", x0 + 5.08, row4, 0, {"1": "NTCBIAS", "2": "NTC"}, FP_R0603, "C25804")
    place("R108", "Device:R", "3.9k", x0 + 17.78, row4, 0, {"1": "NTC", "2": "NTC_T"}, FP_R0603, "C23018")
    place("TH1", "Device:Thermistor_NTC", "NCP18XH103F03RB", x0 + 30.48, row4, 0, {"1": "NTC_T", "2": "GND"},
          FP_R0603, "C13564")

    tx = x0
    ty = y0 + 137.16
    add_text("U200: BQ771817。どれかのセルが 4.275V(25°C で ±10mV、60°C で ±24mV)を 1 秒超えると OUT が High(戻りは 0〜100mV 下)", tx, ty)
    add_text("  → ラッチ(Q203・Q204)が入り、USB を抜くまで止まったまま。Q201 が EN を下げて LTC4079 を止める。", tx, ty + 2.54)
    add_text("  Q205 が LTC4079 の IN を切る(LTC4079 の中の素子が壊れていても止まる)。CHG(D101)が消え、OVP の赤(D201)が点く(白の D2 は点いたまま)", tx, ty + 5.08)
    add_text("  入力はヒューズの前(BAT_*)から取る: F3・F4 が切れても、本当のセルの電圧を見る", tx, ty + 7.62)
    add_text("R107・R108・TH1: TH1 の抵抗が 10k × 0.577 − 3.9k = 1.87kΩ(約 76°C。しきい値の幅で 71〜81°C)まで下がると", tx, ty + 10.16)
    add_text("  LTC4079 が充電を止める(1〜5°C より冷たいときも止まる)。TH1 はシャントの 2 行目と 3 行目の間に置く", tx, ty + 12.7)


def draw_mounting_holes():
    """取り付けの穴(M3 × 4)"""
    for i in range(4):
        place(f"H{i + 1}", "Mechanical:MountingHole", "M3", 190.5 + i * 12.7, 271.78, 0, {},
              "MountingHole:MountingHole_3.2mm_M3")


def sheet_text():
    """回路図のファイル全体(A2。左上に入力、左下に守り、真ん中に充電 IC とセル 1〜3 のシャント、右上に電池のバランス端子)"""
    draw_input()
    draw_charger(187.96, 30.48)
    draw_shunt(1, 187.96, 119.38)
    draw_shunt(2, 187.96, 170.18)
    draw_shunt(3, 187.96, 220.98)
    draw_battery_connector(434.34, 55.88)
    draw_protection(25.4, 205.74)
    draw_mounting_holes()

    text = '(kicad_sch (version 20230121) (generator eeschema)\n\n'
    text += f'  (uuid {ROOT_UUID})\n\n'
    text += '  (paper "A2")\n\n'
    text += '  (title_block\n'
    text += '    (title "KOGUMA-Mk4 充電器(3S、PD 15V、LTC4079 + セルごとのシャント)")\n'
    text += '    (date "2026-11-29")\n'
    text += '    (rev "2.2")\n'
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


def dpj8_footprint_text():
    """BQ7718 の足の形(TI の DPJ0008A、WSON-8、本体 4 × 3mm、ピンの間 0.65mm)。
    寸法はデータシート SLUSAX1L の「EXAMPLE BOARD LAYOUT」: パッド 0.7 × 0.25mm、左右の列の中心の間 3.7mm、
    裏のパッド 2.3 × 2.3mm。はんだのペーストは裏のパッドを 4 つに分ける(「EXAMPLE STENCIL DESIGN」: 1.02mm 角、中心 ±0.61mm)"""
    name = FP_DPJ8.split(":")[1]
    text = f'(footprint "{name}" (version 20221018) (generator pcbnew)\n'
    text += '  (layer "F.Cu")\n'
    text += '  (descr "TI DPJ0008A WSON-8 4x3mm P0.65mm EP2.3x2.3mm (SLUSAX1L)")\n'
    text += '  (attr smd)\n'
    text += '  (fp_text reference "REF**" (at 0 -2.5) (layer "F.SilkS") (effects (font (size 1.0 1.0) (thickness 0.15))))\n'
    text += f'  (fp_text value "{name}" (at 0 2.5) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
    # 本体の外形(組み立て図)と、部品の場所(courtyard)
    text += '  (fp_rect (start -2 -1.5) (end 2 1.5) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))\n'
    text += '  (fp_rect (start -2.45 -1.75) (end 2.45 1.75) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd"))\n'
    # シルク: 上と下の縁の線と、1 番の印(左上の外の点)
    text += '  (fp_line (start -1.2 -1.62) (end 1.2 -1.62) (stroke (width 0.15) (type default)) (layer "F.SilkS"))\n'
    text += '  (fp_line (start -1.2 1.62) (end 1.2 1.62) (stroke (width 0.15) (type default)) (layer "F.SilkS"))\n'
    text += '  (fp_circle (center -2.2 -1.55) (end -2.1 -1.55) (stroke (width 0.2) (type default)) (fill solid) (layer "F.SilkS"))\n'
    # 1〜4 番は左の列(上から)、5〜8 番は右の列(下から)
    rows_y = [-0.975, -0.325, 0.325, 0.975]
    for i in range(4):
        text += (f'  (pad "{i + 1}" smd roundrect (at -1.85 {rows_y[i]}) (size 0.7 0.25) '
                 '(layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.2))\n')
    for i in range(4):
        text += (f'  (pad "{i + 5}" smd roundrect (at 1.85 {rows_y[3 - i]}) (size 0.7 0.25) '
                 '(layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.2))\n')
    # 裏のパッド(ペーストは下の 4 つの四角で塗る)
    text += '  (pad "9" smd rect (at 0 0) (size 2.3 2.3) (layers "F.Cu" "F.Mask"))\n'
    for px in [-0.61, 0.61]:
        for py in [-0.61, 0.61]:
            text += f'  (pad "" smd rect (at {px} {py}) (size 1.02 1.02) (layers "F.Paste"))\n'
    text += ')\n'
    return name, text


def usbc_footprint_text():
    """J1 の足の形(CUI UJC-HP-3-SMT-TR、電源だけの USB-C 6 ピン)。
    寸法はデータシート(rev 1.0、2020-04-30)の「Recommended PCB Layout」:
      パッドの高さ 1.15mm。幅は GND 0.90・VBUS 0.80・CC 0.70mm。中心の間は GND 5.50・VBUS 3.04・CC 1.00mm
      シェルの足の穴: パッド 1.00 × 1.70mm、穴 0.50 × 1.20mm(長穴)、左右 8.64mm、前後 3.80mm。後ろの穴はパッドと同じ列
      本体の前の面から前の足まで 2.60mm(横から見た図)、本体の奥行き 6.90mm、幅 8.94mm
    座標の決め方は前の HRO の足の形と同じ(前の面が y = 3.65。基板の縁から口が 0.4mm 出る位置のまま)。
    手ではんだ付けするので、信号のパッドは後ろ(−y、足の先の側)へ 0.6mm 延ばして 1.75mm にした(前の端は推奨のまま)。
    推奨のままだと、足の先からパッドが 0.1mm しか出ず、こてを当てられない(2026-11-30 のレビュー)"""
    name = FP_USBC.split(":")[1]
    pad_y = 3.65 - 2.60 - 3.80     # パッドと後ろの足の列(−2.75)
    front_y = 3.65 - 2.60          # 前の足の列(1.05)
    text = f'(footprint "{name}" (version 20221018) (generator pcbnew)\n'
    text += '  (layer "F.Cu")\n'
    text += '  (descr "CUI UJC-HP-3-SMT-TR USB Type-C receptacle, power only, 6 pins (https://www.cuidevices.com/product/resource/ujc-hp-3-smt-tr.pdf)")\n'
    text += '  (tags "usb usb-c power only")\n'
    text += '  (attr smd)\n'
    text += '  (fp_text reference "REF**" (at 0 -5.645) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))\n'
    text += f'  (fp_text value "{name}" (at 0 5.1) (layer "F.Fab") hide (effects (font (size 1 1) (thickness 0.15))))\n'
    # 本体の外形(組み立て図)、部品の場所(courtyard)、シルク(左右の縁。足の穴の間だけ)
    text += '  (fp_rect (start -4.47 -3.25) (end 4.47 3.65) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))\n'
    text += '  (fp_rect (start -5.1 -4.2) (end 5.1 3.9) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd"))\n'
    text += '  (fp_line (start -4.7 -1.55) (end -4.7 -0.15) (stroke (width 0.15) (type default)) (layer "F.SilkS"))\n'
    text += '  (fp_line (start 4.7 -1.55) (end 4.7 -0.15) (stroke (width 0.15) (type default)) (layer "F.SilkS"))\n'
    # 信号のパッド(左から B12・B9・A5・B5・A9・A12。上から見て、口を手前にしたとき)
    pads = [("B12", -2.75, 0.90), ("B9", -1.52, 0.80), ("A5", -0.50, 0.70),
            ("B5", 0.50, 0.70), ("A9", 1.52, 0.80), ("A12", 2.75, 0.90)]
    # パッドの中心: 推奨の中心(pad_y)から後ろへ 0.3mm(長さを 1.15 → 1.75mm にした分の半分)
    signal_pad_y = pad_y - 0.30
    for number, x, width in pads:
        text += (f'  (pad "{number}" smd rect (at {x} {signal_pad_y:.2f}) (size {width} 1.75) '
                 '(layers "F.Cu" "F.Paste" "F.Mask"))\n')
    # シェルの足(GND)。長穴は縦長(y の向き)
    for x in [-4.32, 4.32]:
        for y in [pad_y, front_y]:
            text += (f'  (pad "S1" thru_hole oval (at {x} {y:.2f}) (size 1 1.7) (drill oval 0.5 1.2) '
                     '(layers "*.Cu" "*.Mask"))\n')
    text += ')\n'
    return name, text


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
    # このプロジェクト用の足の形
    folder = os.path.join(HERE, NAME + ".pretty")
    os.makedirs(folder, exist_ok=True)
    fp_name, fp_text = dpj8_footprint_text()
    with open(os.path.join(folder, fp_name + ".kicad_mod"), "w", encoding="utf-8") as f:
        f.write(fp_text)
    fp_name, fp_text = usbc_footprint_text()
    with open(os.path.join(folder, fp_name + ".kicad_mod"), "w", encoding="utf-8") as f:
        f.write(fp_text)
    with open(os.path.join(HERE, "fp-lib-table"), "w", encoding="utf-8") as f:
        f.write('(fp_lib_table\n  (version 7)\n'
                f'  (lib (name "{NAME}")(type "KiCad")(uri "${{KIPRJMOD}}/{NAME}.pretty")(options "")(descr "充電器の足の形"))\n'
                ')\n')
    print("書いた:", NAME + ".kicad_sch", NAME + ".kicad_sym", "sym-lib-table", NAME + ".pretty", "fp-lib-table")


if __name__ == "__main__":
    main()
