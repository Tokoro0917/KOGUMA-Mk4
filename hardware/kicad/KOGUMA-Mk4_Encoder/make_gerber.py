"""エンコーダ基板(KOGUMA-Mk4_Encoder)を JLCPCB に注文するための、ガーバーとドリルの zip を作る(2026-12-07)。

作るもの(このフォルダの中):
- KOGUMA-Mk4_gerber.zip … 基板の製造のファイル(ガーバーとドリル)。注文の画面の「Add gerber file」に上げる
部品は 2 個(AS5147U と裏の C1)だけ(2026-12-12 に MT6835 から替えた)。

使い方(リポジトリの一番上で、Windows の Git Bash):
  PYTHONUTF8=1 "/c/Program Files/KiCad/10.0/bin/python.exe" hardware/kicad/KOGUMA-Mk4_Encoder/make_gerber.py
Linux(KiCad 9)では: python3 hardware/kicad/KOGUMA-Mk4_Encoder/make_gerber.py

基板を一時フォルダに写してから、写しに kicad-cli をかける(KiCad 10 はかけたファイルを保存し直すことがあるので、
リポジトリの基板には直接かけない)。基板は書きかえないので、作者が KiCad で手を入れたあとに走らせてもよい。
出どころ: ../KOGUMA-Mk4/make_gerber.py(名前だけ替えた)。
"""

import os
import shutil
import subprocess
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "KOGUMA-Mk4_Encoder"
PCB = os.path.join(HERE, NAME + ".kicad_pcb")
PRO = os.path.join(HERE, NAME + ".kicad_pro")
ZIP_PATH = os.path.join(HERE, NAME + "_gerber.zip")
KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
if not os.path.exists(KICAD_CLI):
    # Windows の KiCad 10 がないとき(Linux の KiCad 9 など)は、PATH の kicad-cli を使う(2026-12-12。
    # この基板は KiCad 9 の形式なので KiCad 9 でも開ける。12-07 の zip と KiCad 9 で出したものは、改行と見出しの行のほかは同じだった)
    KICAD_CLI = "kicad-cli"
# --check-zones は KiCad 10 だけにある。この基板にはベタがないので、KiCad 9 では付けない
ZONE_OPTION = ["--check-zones"]
if KICAD_CLI == "kicad-cli":
    ZONE_OPTION = []

# ガーバーに出す層(2 層の基板。JLC の「KiCad のガーバーの出し方」と同じ)。
# 裏の C1 のために、B.Paste(裏のはんだのマスク)も入れておく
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
             "--subtract-soldermask"] + ZONE_OPTION +
            ["--output", out_folder + "/", copy_pcb])

        # 3) ドリル: 単位は mm、穴の位置は基板の座標のまま(ガーバー・部品の位置と同じ原点)。
        #    メッキの穴(PTH)とメッキなしの穴(NPTH)は別のファイルに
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
