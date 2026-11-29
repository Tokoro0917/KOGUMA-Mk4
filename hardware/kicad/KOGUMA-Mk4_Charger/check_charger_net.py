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
    DC-DC(B0505S-2WR3)のピンは 1 +Vin、2 −Vin、4 −Vout、6 +Vout"""
    nets = {}
    nets["GND"] = {"J1-A1", "J1-A12", "J1-B1", "J1-B12", "J1-S1",
                   "R1-2", "R2-2", "D1-2", "C1-2", "R3-2", "D2-1",
                   "C11-2", "C21-2", "C31-2", "PS1-2", "PS2-2", "PS3-2"}
    nets["VBUS"] = {"J1-A4", "J1-A9", "J1-B4", "J1-B9", "F1-1"}
    nets["CC1"] = {"J1-A5", "R1-1"}
    nets["CC2"] = {"J1-B5", "R2-1"}
    nets["VBUS_F"] = {"F1-2", "D1-1", "C1-1", "Q1-2", "C2-1"}
    nets["SS_G"] = {"Q1-1", "C2-2", "R3-1"}
    nets["+5V"] = {"Q1-3", "R4-1", "C11-1", "C21-1", "C31-1", "PS1-1", "PS2-1", "PS3-1"}
    nets["LED_PWR"] = {"R4-2", "D2-2"}
    for k in [1, 2, 3]:
        nets[f"VCHG{k}"] = {f"PS{k}-6", f"C{k}2-1", f"R{k}1-1", f"R{k}5-1", f"U{k}-6", f"R{k}4-1"}
        nets[f"TS{k}"] = {f"U{k}-1", f"R{k}3-1"}
        nets[f"ISET{k}"] = {f"U{k}-4", f"R{k}2-1"}
        nets[f"CHG{k}"] = {f"U{k}-3", f"D{k}1-1"}
        nets[f"LED{k}"] = {f"R{k}4-2", f"D{k}1-2"}
    # 電池のバランス端子: セル k は BAL(k−1)(−)〜 BALk(+)
    for b in [0, 1, 2, 3]:
        nets[f"BAL{b}"] = {f"J2-{b + 1}"}
    for k in [1, 2, 3]:
        minus = f"BAL{k - 1}"
        plus = f"BAL{k}"
        nets[minus] |= {f"PS{k}-4", f"C{k}2-2", f"R{k}1-2", f"R{k}5-2", f"U{k}-5", f"R{k}3-2", f"R{k}2-2", f"C{k}3-2"}
        nets[plus] |= {f"U{k}-2", f"C{k}3-1"}
    return nets


# USB-C のデータの足(つながない)
NOT_CONNECTED = {"J1-A6", "J1-B6", "J1-A7", "J1-B7", "J1-A8", "J1-B8"}


def read_netlist():
    """kicad-cli でネットリストを書き出して読む: {ネットの名前: {"部品-ピン", ...}}"""
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "charger.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, SCH], check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            text = f.read()
    nets = {}
    for net in re.finditer(r'\(net \(code "\d+"\) \(name "([^"]*)"\)(.*?)\)\n\s*(?=\(net |\)\))', text, re.S):
        name = net.group(1).lstrip("/")
        nodes = set()
        for node in re.finditer(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', net.group(2)):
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
            print(f"ネット {name} が違う: 足りない {sorted(nodes - actual[name])}、余分 {sorted(actual[name] - nodes)}")
            problems = problems + 1
    for name, nodes in actual.items():
        if name in expected:
            continue
        # つながないピンは「unconnected-(J1-D+-PadA6)」のような名前の1ピンのネットになる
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
