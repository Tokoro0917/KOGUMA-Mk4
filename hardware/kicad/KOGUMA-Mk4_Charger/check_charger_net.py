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
    DC-DC(B0505S-2WR3)のピンは 1 +Vin、2 −Vin、4 −Vout、6 +Vout。
    セルの充電は 6 組: 1〜3 が電池 A(J2)、4〜6 が電池 B(J3)"""
    nets = {}
    nets["GND"] = {"J1-A1", "J1-A12", "J1-B1", "J1-B12", "J1-S1",
                   "R1-2", "R2-2", "D1-2", "C1-2", "R3-2", "D2-1"}
    nets["VBUS"] = {"J1-A4", "J1-A9", "J1-B4", "J1-B9", "F1-1"}
    nets["CC1"] = {"J1-A5", "R1-1"}
    nets["CC2"] = {"J1-B5", "R2-1"}
    nets["VBUS_F"] = {"F1-2", "D1-1", "C1-1", "Q1-2", "C2-1"}
    nets["SS_G"] = {"Q1-1", "C2-2", "R3-1"}
    nets["+5V"] = {"Q1-3", "R4-1"}
    nets["LED_PWR"] = {"R4-2", "D2-2"}
    # 電池のバランス端子: 電池 A は J2、電池 B は J3
    for b in [0, 1, 2, 3]:
        nets[f"A_BAL{b}"] = {f"J2-{b + 1}"}
        nets[f"B_BAL{b}"] = {f"J3-{b + 1}"}
    for c in [1, 2, 3, 4, 5, 6]:
        battery = "A"
        k = c
        if c >= 4:
            battery = "B"
            k = c - 3
        minus = f"{battery}_BAL{k - 1}"
        plus = f"{battery}_BAL{k}"
        nets["GND"] |= {f"C{c}1-2", f"PS{c}-2"}
        nets["+5V"] |= {f"C{c}1-1", f"PS{c}-1"}
        nets[f"VCHG{c}"] = {f"PS{c}-6", f"C{c}2-1", f"R{c}1-1", f"R{c}5-1", f"U{c}-6", f"R{c}4-1"}
        nets[f"TS{c}"] = {f"U{c}-1", f"R{c}3-1"}
        nets[f"ISET{c}"] = {f"U{c}-4", f"R{c}2-1"}
        nets[f"CHG{c}"] = {f"U{c}-3", f"D{c}1-1"}
        nets[f"LED{c}"] = {f"R{c}4-2", f"D{c}1-2"}
        nets[minus] |= {f"PS{c}-4", f"C{c}2-2", f"R{c}1-2", f"R{c}5-2", f"U{c}-5", f"R{c}3-2", f"R{c}2-2", f"C{c}3-2"}
        nets[plus] |= {f"U{c}-2", f"C{c}3-1"}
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
