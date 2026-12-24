# KOGUMA MK4 — Claude 向けの作業ルール

マイクロマウス(クラシック)KOGUMA MK4 のリポジトリ。概要は [README.md](README.md)、仕様は [docs/spec.md](docs/spec.md)、ソフトの設計は [docs/software.md](docs/software.md)。

ソフトは **ToraNeko.Mk3 のファームウェア(`Tokoro0917/toraneko.mk3` の `software/main-controller/`)と同じ作り**にする(2026-11-23 決定)。この文書の「コードの書き方」も ToraNeko の `CLAUDE.md` と同じ。

## コードの書き方(最優先のルール)

コードを読むのは作者本人で、プログラミングは得意ではない。**作者が自分で読んで理解し、直せること**を何より優先する。短さ・賢さ・汎用性よりも、素直で読みやすい書き方を選ぶ。

- **素直に書く**。同じ処理が数行並ぶくらいなら、ループや表にまとめるより並べて書いたほうがよい(KOGUMA・ToraNeko のコードくらいの書き方が基準)
- **避ける書き方**。使わずに書けるなら使わない。どうしても必要なら、何をしているかをコメントで説明する
  - ビット演算(`<<`、`>>`、`&`、`|` によるフラグ操作)
  - 三項演算子(`a ? b : c`)→ `if` で書く
  - `%` による巻き戻し(リングバッファの添字など)→ `if (i >= N) { i = 0; }` で書く
  - ポインタ演算、関数ポインタ、関数のようなマクロ、共用体
  - 1行に複数の処理を詰め込む書き方
  - `printf` のための型キャスト(`(unsigned long)x` など)。arm-none-eabi-gcc では `uint32_t` はそのまま `%lu` で出せる
- MK4 で避けられない所(レジスタを直接書く 20kHz の処理、DMA の置き場所の確かめ、Flash のレコード)は、処理の流れをコメントで順に説明する
- **名前で意味がわかるようにする**。物理量には単位を付ける(`speed_mm_s`、`current_mA`、`wait_ms`、`angle_deg`)。1文字の変数は、ループの `i` と、区画の座標の `x`・`y` だけ
- **関数は短く、1つの仕事だけ**にする。関数の前に「何をする関数か」を1〜2行で書く
- **コメントは日本語**で、「何をしているか」と「なぜそうするか」を書く。ファイルの先頭には、そのファイルの役割を書く
- **難しい仕組み**(割り込み、DMA、`volatile`、割り込み禁止、キャッシュ、MPU など)を使う箇所は、処理の流れをコメントで順に説明する
- 新しい書き方や HAL の機能を初めて使ったときは、返答の中でもその説明を添える
- 名前の付け方・層の決まり(`drv` → `ctrl`・`maze` → `sys`、HAL を呼ぶのは `drv/` と `sys/scheduler.c` だけ)は [docs/software.md](docs/software.md) の 2 章と 14 章
- 走りの基本の仕組みは ToraNeko に合わせ続ける。毎朝変更を確かめ、[docs/toraneko_sync.md](docs/toraneko_sync.md) の表と決まりに沿って移す(2026-12-24 から)
- MCU は STM32H562RGV6(2026-11-26 に STM32H725 から替えた)。RAM・DMA は [docs/firmware_memory.md](docs/firmware_memory.md) の決まりを守る(DMA の配列は `DMA_BUF`、DMA を動かす前に `dma_check()`)

## 作業の進め方

- 返答・ドキュメント・コメントは日本語
- 作者に作業をお願いするときは、上から順にやればよい手順(どの画面で何を押すか、何が表示されれば成功か)を示す
- ファームウェアのビルドは `software/main-controller/KOGUMA-Mk4/` で `cmake --preset Debug && cmake --build --preset Debug`。push 前に必ずビルドを通す(`App/` は `-Wall -Wextra` で警告なし)
- ToraNeko・KOGUMA(`KOGUMA.MkIIl`)のコードは参照用。MK4 に持ってくるときは、機能ごとに中身を確かめてから移し、出どころ(ファイル名)をコメントに書く
- 実機の出力は `software/main-controller/logs/` に残す(ビューアで保存したもの)。値を決めるときは、まずここのデータを見る
- モードを足したり、中身・番号を変えたりしたら、`software/main-controller/README.md` の「モード一覧」と `MODES.md` を同じコミットで直す
- CubeMX の生成コード(`Core/`、`Drivers/`、`cmake/stm32cubemx/`)は `USER CODE` 欄以外を編集しない

## 回路・基板(KiCad)

- 回路図・基板は `hardware/kicad/`。変えたら ERC(エラー 0)と、DRC の回路図との食い違い 0 を確かめる
- **メイン基板は `hardware/kicad/KOGUMA-Mk4/` の1つのプロジェクト**(回路図と基板、タイヤ24mm。2026-11-30 に、回路図の元と、写して作っていた基板のフォルダを1つにした)。エンコーダ基板は `hardware/kicad/KOGUMA-Mk4_Encoder/`。タイヤ15mm の基板は 2026-11-30 に片付けた(git の履歴にある)
- 回路図を変えたら、配線を始める前なら次の順で基板を作り直す(リポジトリの一番上で): `/usr/bin/python3.12 hardware/kicad/make_main.py` → `(cd hardware/kicad/KOGUMA-Mk4 && /usr/bin/python3.12 place_caps.py)` → `/usr/bin/python3.12 hardware/kicad/place_main.py` → `/usr/bin/python3.12 hardware/kicad/bom.py`。Windows の KiCad 10 で走らせる方法は `hardware/kicad/KOGUMA-Mk4/README.md` の 2026-11-30 の「基板を作り直した」
- **メイン基板の配置と配線は作者が KiCad でやる**(配線 2026-11-26、配置 2026-11-30。今の基板は位置が決まっている部品だけを置き、ほかは IC ごとのグループにして基板の外に並べてある。**2026-12-03: 基板の上に置いてある部品は、あらかた場所が決まった**(作者。基板の外のグループは、作者がこれから置いていく))。手で置き始めたら・配線を始めたら、配置のスクリプト(`make_main.py` → `place_caps.py` → `place_main.py`)は走らせない(基板を最初から作り直すので、手の配線が消える)。基板を直すときは、今の `.kicad_pcb` を直接直す。部品の位置を変えるときは先に作者に聞く(とくに基板の上の部品は、DRC のためでも勝手に動かさない)
- 充電器(`hardware/kicad/KOGUMA-Mk4_Charger/`、[docs/charger.md](docs/charger.md))は **2026-12-14 に作らないことにした**(充電は市販の ToolkitRC M7(電源は USB-C PD → XT60 の変換))。ファイルは記録として残す。この充電器は `gen_charger_sch.py` → `check_charger_net.py` → `gen_charger_pcb.py` → `route_charger_pcb.py` で作った(2026-11-29、配線まで)。**作者が KiCad で手を入れたら、これらのスクリプトは走らせない**(作り直すので手の変更が消える)。直すときは今のファイルを直接直し、`check_charger_net.py` でつながりを確かめる。**基板は 2026-11-30 に手で直した(J1 を CUI UJC-HP-3-SMT-TR に替えて KiCad 10 で保存、裏のロゴ)ので、`gen_charger_pcb.py`・`route_charger_pcb.py` はもう走らせない**。kicad-cli(ERC・DRC など)はリポジトリのファイルに直接かけず、コピーにかける(KiCad 10 がファイルを保存し直すことがある)
- 部品を選ぶ・寸法を決めるときは、データシートで確かめ、PDF を `docs/reference/datasheets/` に保存して `docs/reference/README.md` に足す
