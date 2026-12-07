"""メイン基板(KOGUMA-Mk4)を JLCPCB に注文するための、ガーバーとドリルの zip を作る(2026-12-07)。

作るもの(このフォルダの中):
- KOGUMA-Mk4_gerber.zip … 基板の製造のファイル(ガーバーとドリル)。注文の画面の「Add gerber file」に上げる
BOM(bom.csv)と部品の位置(cpl.csv)は ../bom.py で作る。

使い方(リポジトリの一番上で、Windows の Git Bash):
  PYTHONUTF8=1 "/c/Program Files/KiCad/10.0/bin/python.exe" hardware/kicad/KOGUMA-Mk4/make_gerber.py

基板を一時フォルダに写してから、写しに kicad-cli をかける(KiCad 10 はかけたファイルを保存し直すことがあるので、
リポジトリの基板には直接かけない)。基板は書きかえないので、作者が KiCad で手を入れたあとに走らせてもよい。
出どころ: ../KOGUMA-Mk4_Charger/make_jlc_files.py の make_gerber_zip()。
"""

import os
import shutil
import subprocess
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "KOGUMA-Mk4"
PCB = os.path.join(HERE, NAME + ".kicad_pcb")
PRO = os.path.join(HERE, NAME + ".kicad_pro")
ZIP_PATH = os.path.join(HERE, NAME + "_gerber.zip")
KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"

# ガーバーに出す層(2 層の基板。JLC の「KiCad のガーバーの出し方」と同じ)。
# 裏の部品も JLC に載せてもらうときのために、B.Paste(裏のはんだのマスク)も入れておく
GERBER_LAYERS = "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


def run(command):
    """kicad-cli を走らせる。失敗したら止める"""
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit("失敗: " + " ".join(command))


def make_gerber_zip():
    """基板を写し、ガーバーとドリルを出して、1 つの zip にまとめる"""
    with tempfile.TemporaryDirectory() as work_folder:
        # 1) 基板とプロジェクトのファイルを一時フォルダに写す
        copy_pcb = os.path.join(work_folder, NAME + ".kicad_pcb")
        shutil.copy(PCB, copy_pcb)
        shutil.copy(PRO, os.path.join(work_folder, NAME + ".kicad_pro"))
        out_folder = os.path.join(work_folder, "out")
        os.makedirs(out_folder)

        # 2) ガーバー: シルクからレジストの穴の所を引く(パッドの上にシルクが載らない)。
        #    --check-zones: ベタが塗り直されていなければ塗り直してから出す(写しの上だけ)
        run([KICAD_CLI, "pcb", "export", "gerbers", "--layers", GERBER_LAYERS,
             "--subtract-soldermask", "--check-zones",
             "--output", out_folder + "/", copy_pcb])

        # 3) ドリル: 単位は mm、穴の位置は基板の座標のまま(ガーバー・部品の位置と同じ原点)。
        #    メッキの穴(PTH)とメッキなしの穴(NPTH。壁センサのホルダのほぞの穴など)は別のファイルに
        run([KICAD_CLI, "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
             "--excellon-separate-th", "--output", out_folder + "/", copy_pcb])

        # 4) zip にまとめる
        with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
            for file_name in sorted(os.listdir(out_folder)):
                archive.write(os.path.join(out_folder, file_name), file_name)
                print("  zip に入れた:", file_name)
    print("書いた:", ZIP_PATH)


if __name__ == "__main__":
    make_gerber_zip()
