"""JLCPCB に注文するためのファイルを作る(基板と部品の付け方、PCBA)。

作るもの(jlcpcb/ のフォルダの中):
- KOGUMA-Mk4_Charger_gerber.zip … 基板の製造のファイル(ガーバーとドリル)。注文の画面の「Add gerber file」に上げる
- KOGUMA-Mk4_Charger_bom.csv   … 部品表(BOM)。JLC の形(Comment・Designator・Footprint・LCSC Part #)
- KOGUMA-Mk4_Charger_cpl.csv   … 部品の位置(CPL)。JLC の形(Designator・Mid X・Mid Y・Layer・Rotation)

使い方(リポジトリの一番上で): /usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/make_jlc_files.py

基板・回路図を読むだけで、書きかえない。作者が KiCad で手を入れたあとに走らせてもよい(手の変更は消えない)。
KiCad の kicad-cli(7 でも 9 でも)を呼んで出し、BOM と CPL は JLC の欄の名前に直す。
"""

import csv
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "KOGUMA-Mk4_Charger"
PCB = os.path.join(HERE, NAME + ".kicad_pcb")
SCH = os.path.join(HERE, NAME + ".kicad_sch")
OUT = os.path.join(HERE, "jlcpcb")

# ガーバーに出す層(2 層の基板。JLC の「KiCad のガーバーの出し方」と同じ)
GERBER_LAYERS = "F.Cu,B.Cu,F.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


def run(command):
    """kicad-cli などを走らせる。失敗したら止める"""
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit("失敗: " + " ".join(command))


def make_gerber_zip():
    """ガーバーとドリルのファイルを出し、1 つの zip にまとめる"""
    with tempfile.TemporaryDirectory() as folder:
        run(["kicad-cli", "pcb", "export", "gerbers", "--layers", GERBER_LAYERS,
             "--output", folder + "/", PCB])
        # ドリル: 単位は mm、穴の位置は基板の座標のまま(ガーバー・部品の位置と同じ原点)
        run(["kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
             "--output", folder + "/", PCB])
        zip_path = os.path.join(OUT, NAME + "_gerber.zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for file_name in sorted(os.listdir(folder)):
                archive.write(os.path.join(folder, file_name), file_name)
                print("  zip に入れた:", file_name)
    print("書いた:", zip_path)


def make_bom():
    """回路図から部品表を出し、LCSC の番号ごとに 1 行にまとめる(テスト用のパッドと取り付けの穴は入らない設定)"""
    with tempfile.TemporaryDirectory() as folder:
        xml_path = os.path.join(folder, "bom.xml")
        run(["kicad-cli", "sch", "export", "python-bom", "--output", xml_path, SCH])
        root = ET.parse(xml_path).getroot()
    # rows[LCSC の番号] = {"value": 値, "footprint": 足の形, "refs": [部品の番号, ...]}
    rows = {}
    order = []
    for comp in root.iter("comp"):
        ref = comp.get("ref")
        value = comp.findtext("value")
        footprint = comp.findtext("footprint")
        lcsc = ""
        for field in comp.iter("field"):
            if field.get("name") == "LCSC":
                lcsc = field.text
        if not lcsc:
            raise SystemExit(f"{ref} に LCSC の番号がない")
        if lcsc not in rows:
            rows[lcsc] = {"value": value, "footprint": footprint.split(":")[-1], "refs": []}
            order.append(lcsc)
        rows[lcsc]["refs"].append(ref)
    bom_path = os.path.join(OUT, NAME + "_bom.csv")
    count = 0
    with open(bom_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for lcsc in order:
            row = rows[lcsc]
            writer.writerow([row["value"], ",".join(row["refs"]), row["footprint"], lcsc])
            count = count + len(row["refs"])
    print(f"書いた: {bom_path}(LCSC {len(order)} 種類、部品 {count} 個)")


def normalize_rotation(rotation_deg):
    """回転を 0〜359° にする(KiCad は −90 のように出すが、JLC はマイナスでエラーになることがある)"""
    angle = round(float(rotation_deg))
    while angle < 0:
        angle = angle + 360
    while angle >= 360:
        angle = angle - 360
    return angle


def make_cpl():
    """基板から部品の位置を出し、JLC の欄の名前に直す(表の部品だけ。J2 も入る)"""
    with tempfile.TemporaryDirectory() as folder:
        pos_path = os.path.join(folder, "pos.csv")
        # 原点はガーバー・ドリルと同じ(基板の座標のまま)。--smd-only は付けない(付けると J2 が抜ける)
        run(["kicad-cli", "pcb", "export", "pos", "--side", "front", "--format", "csv", "--units", "mm",
             "--output", pos_path, PCB])
        with open(pos_path, encoding="utf-8") as f:
            kicad_rows = list(csv.DictReader(f))
    cpl_path = os.path.join(OUT, NAME + "_cpl.csv")
    with open(cpl_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for row in kicad_rows:
            x_mm = f"{float(row['PosX']):.4f}mm"
            y_mm = f"{float(row['PosY']):.4f}mm"
            writer.writerow([row["Ref"], x_mm, y_mm, "Top", normalize_rotation(row["Rot"])])
    print(f"書いた: {cpl_path}(部品 {len(kicad_rows)} 個)")


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    make_gerber_zip()
    make_bom()
    make_cpl()


if __name__ == "__main__":
    main()
