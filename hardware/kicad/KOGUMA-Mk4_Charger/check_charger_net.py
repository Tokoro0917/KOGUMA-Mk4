"""充電器の回路図のつながりを確かめるスクリプト(2026-11-29)

kicad-cli で回路図からネットリストを書き出し、下の EXPECTED(こうつながっているはず、の表)と比べる。
違いがあれば表示して 1 を返す。同じなら「一致」と表示する。

走らせ方(リポジトリの一番上で):
  python3 hardware/kicad/KOGUMA-Mk4_Charger/check_charger_net.py
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCH = os.path.join(HERE, "KOGUMA-Mk4_Charger.kicad_sch")


def expected_nets():
    """こうつながっているはず、の表: {ネットの名前: {"部品-ピン", ...}}。
    部品の番号: 入力は 1 けた(J1・U3 など)。充電は百の位が 1 で、
    十の位が 0 なら充電 IC(U100・R101 など)、1〜3 ならそのセルのシャント(U110・R111 など)"""
    nets = {}
    # J1 は電源だけの USB-C(CUI UJC-HP-3-SMT-TR、6 ピン + シェル)。2026-11-30 に 16 ピンの HRO から替えた
    nets["GND"] = {"J1-A12", "J1-B12", "J1-S1", "D1-2", "C1-2", "U3-9", "U3-11", "R1-2", "D2-1"}
    nets["VBUS"] = {"J1-A9", "J1-B9", "F1-1"}
    nets["CC1"] = {"J1-A5", "U3-4"}
    nets["CC2"] = {"J1-B5", "U3-5"}
    nets["VSET"] = {"U3-8", "R1-1"}
    nets["VBUS_F"] = {"F1-2", "R2-1", "D1-1", "C1-1", "U3-1"}
    nets["PWR_Z"] = {"R2-2", "D3-1"}
    nets["PWR_LED"] = {"D3-2", "D2-2"}
    # 充電 IC(LTC4079)
    nets["VBUS_F"].update({"R106-1"})
    # LTC4079 の IN は入力のスイッチ(Q205)のあと
    nets["IN_SW"] = {"U100-1", "C101-1", "R101-1"}
    nets["GND"].update({"U100-11", "C101-2", "R102-2", "R103-2", "C103-2", "C102-2", "J2-1"})
    nets["EN"] = {"U100-2", "R101-2", "R102-1"}
    nets["PROG"] = {"U100-3", "R103-1", "R109-1"}
    nets["PROG_TP"] = {"R109-2", "TP3-1"}
    nets["VBUS_F"].update({"TP1-1"})
    nets["GND"].update({"TP2-1"})
    nets["TIMER"] = {"U100-6", "C103-1"}
    nets["CHRG"] = {"U100-7", "D101-1"}
    nets["FBG"] = {"U100-8", "R105-2"}
    nets["FB"] = {"U100-9", "R104-2", "R105-1"}
    nets["CHRG_LED"] = {"R106-2", "D101-2"}
    # 電池の線(J2 → ヒューズ F2〜F4 → BAL)
    nets["BAT_B1"] = {"J2-2", "F4-1"}
    nets["BAT_B2"] = {"J2-3", "F3-1"}
    nets["BAT_P"] = {"J2-4", "F2-1"}
    nets["BAL1"] = {"F4-2"}
    nets["BAL2"] = {"F3-2"}
    nets["BAL3"] = {"F2-2", "U100-10", "C102-1"}
    # 電圧を測る線(ヒューズの出口から 0Ω の R301〜R303 で分ける)
    nets["BAL1"].update({"R301-1"})
    nets["BAL2"].update({"R302-1"})
    nets["BAL3"].update({"R303-1"})
    nets["SNS1"] = {"R301-2"}
    nets["SNS2"] = {"R302-2"}
    nets["SNS3"] = {"R303-2"}
    nets["BAL3"].update({"R304-1"})
    nets["SNS_FB"] = {"R304-2", "R104-1"}
    # 基板の温度(LTC4079 の NTC)
    nets["NTCBIAS"] = {"U100-4", "R107-1"}
    nets["NTC"] = {"U100-5", "R107-2", "R108-1"}
    nets["NTC_T"] = {"R108-2", "TH1-1"}
    nets["GND"].update({"TH1-2"})
    # 過電圧の見張り(BQ771817)。V5・V4・V3 はまとめてセル 3 の +(データシートの図 9-10)
    nets["OVP_VDD"] = {"U200-1", "R201-2", "C201-1"}
    nets["OVP_V3"] = {"U200-2", "U200-3", "U200-4", "R202-2", "C202-1"}
    nets["OVP_V2"] = {"U200-5", "R203-2", "C202-2", "C203-1"}
    nets["OVP_V1"] = {"U200-6", "R204-2", "C203-2", "C204-1"}
    nets["GND"].update({"U200-7", "U200-9", "C201-2", "C204-2", "Q201-2", "R205-2"})
    # 見張りの入力はヒューズの前(BAT_*)から
    nets["BAT_P"].update({"R201-1", "R202-1"})
    nets["BAT_B2"].update({"R203-1"})
    nets["BAT_B1"].update({"R204-1"})
    # ラッチ: OVP → D202 → OVP_L。Q203(N)と Q204(P)で保持
    nets["OVP"] = {"U200-8", "D202-2"}
    nets["OVP_L"] = {"D202-1", "Q201-1", "Q203-1", "Q204-3", "C205-1", "R205-1"}
    nets["OVP_PG"] = {"Q204-1", "R208-2", "R207-1", "C206-2"}
    nets["OVP_N"] = {"R207-2", "Q203-3", "D201-1", "Q206-1"}
    nets["VBUS_F"].update({"Q204-2", "R208-1", "R206-1", "C206-1"})
    # 入力のスイッチ: Q205(P チャネル)が VBUS_F → IN_SW。Q206 が OVP_N でゲートを下げる
    nets["VBUS_F"].update({"Q205-2", "R209-1"})
    nets["IN_SW"].update({"Q205-3"})
    nets["SW_G"] = {"Q205-1", "R209-2", "R210-1"}
    nets["SW_N"] = {"R210-2", "Q206-3"}
    nets["GND"].update({"Q206-2"})
    nets["GND"].update({"Q203-2", "C205-2"})
    nets["OVP_LED"] = {"R206-2", "D201-2"}

    nets["EN"].update({"Q201-3"})

    # セルごとのシャント
    for k in [1, 2, 3]:
        n = f"1{k}"
        plus = f"BAL{k}"
        minus = f"BAL{k - 1}"
        if k == 1:
            minus = "GND"
        # Q の足の番号は KiCad の記号・足の形の番号(1 ベース・2 コレクタ・3 エミッタ)。gen_charger_sch.py の説明を見る
        sense_plus = f"SNS{k}"
        sense_minus = f"SNS{k - 1}"
        if k == 1:
            sense_minus = "GND"
        nets[plus].update({f"R{n}3-1", f"Q{n}0-3", f"C{n}1-1", f"C{n}2-1"})
        nets[minus].update({f"R{n}5-2", f"R{n}6-2", f"C{n}1-2", f"R{n}7-2"})
        # 分圧の両端と TLV431 のアノードは、測る線(SNS)へ
        nets[sense_plus].update({f"R{n}1-1"})
        nets[sense_minus].update({f"R{n}2-2", f"U{n}0-3"})
        nets[f"S{k}_D"] = {f"C{n}2-2", f"R{n}7-1"}
        nets[f"S{k}_REF"] = {f"R{n}1-2", f"R{n}2-1", f"U{n}0-1"}
        nets[f"S{k}_K"] = {f"U{n}0-2", f"R{n}4-2"}
        nets[f"S{k}_B"] = {f"R{n}4-1", f"R{n}3-2", f"Q{n}0-1"}
        nets[f"S{k}_C"] = {f"Q{n}0-2", f"R{n}5-1", f"R{n}6-1", f"R{n}8-1"}
        # シャントが流れていると点く LED(LED の 1 番がカソード)
        nets[f"S{k}_L"] = {f"R{n}8-2", f"D{n}1-2"}
        nets[minus].update({f"D{n}1-1"})
    return nets


# つながないピン: HUSB238 の D+・D−・GATE・SDA・SCL(USB-C の J1 は電源だけの品で、D+・D−・SBU のピンがない)
NOT_CONNECTED = {"U3-2", "U3-3", "U3-10", "U3-6", "U3-7"}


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
    """kicad-cli でネットリストを書き出して読む: {ネットの名前: {"部品-ピン", ...}}"""
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "charger.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, SCH], check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            text = f.read()
    # KiCad 10 のネットリストは「(net」「(code "1")」などを別々の行に書く。
    # KiCad 7 と同じ 1 行の形(「(net (code ...」)にそろえるため、かっこの前の改行・タブを空白 1 つにする
    text = re.sub(r"\s+\(", " (", text)
    nets = {}
    for full_name, block in net_blocks(text):
        name = full_name.lstrip("/")
        nodes = set()
        for node in re.finditer(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', block):
            nodes.add(node.group(1) + "-" + node.group(2))
        nets[name] = nodes
    return nets


def main():
    actual = read_netlist()
    expected = expected_nets()
    problems = 0
    for name, nodes in expected.items():
        if name not in actual:
            print(f"ネット {name} がない")
            problems = problems + 1
            continue
        if actual[name] != nodes:
            # 集合の引き算: 「表にあって回路図にない」ものと「回路図にあって表にない」もの
            print(f"ネット {name} が違う: 足りない {sorted(nodes - actual[name])}、余分 {sorted(actual[name] - nodes)}")
            problems = problems + 1
    for name, nodes in actual.items():
        if name in expected:
            continue
        # つながないピンは「unconnected-(J1-D+-PadA6)」のような名前の1ピンのネットになる
        # nodes <= NOT_CONNECTED: nodes がすべて NOT_CONNECTED の中にある(集合の「含まれる」)
        if len(nodes) == 1 and nodes <= NOT_CONNECTED:
            continue
        print(f"思っていないネット {name}: {sorted(nodes)}")
        problems = problems + 1
    if problems == 0:
        print(f"一致(ネット {len(expected)} 本)")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
