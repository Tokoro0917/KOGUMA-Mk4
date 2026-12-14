# KOGUMA-Mk4_Charger(電池の充電器)

> **2026-12-14: この基板は作らない(注文しない)。** 充電は市販の ToolkitRC M7(電源は USB-C PD → XT60 の変換) で行う(理由は [docs/charger.md](../../../docs/charger.md) の最初)。ファイルは記録として残す。

機体の電池(3S)を充電する基板(2026-11-29)。USB-C の PD で 15V を受け、LTC4079 で 3S をまとめて 200mA で充電し、セルごとのシャント(TLV431 + PNP + 抵抗)で約 4.18V を超えないように押さえる。守りに、セルごとの過電圧の見張り(BQ771817、4.275V で充電を止める)、基板の温度の NTC、電池の線のヒューズ。電池は 1 個(J2)。設計の中身・部品の決め方・使い方は [docs/charger.md](../../../docs/charger.md)。

ケースは [mechanical/charger_case/](../../../mechanical/charger_case/README.md)。

KiCad 10 で開く(`KOGUMA-Mk4_Charger.kicad_pro`)。回路図は KiCad 7 の形式で作ったので、初めて開くと新しい形式に変換される。**基板(`.kicad_pcb`)は 2026-11-30 に J1 を替えたとき KiCad 10 で保存したので、KiCad 10 の形式**(KiCad 9 では開けない)。

**J1(USB-C)は 2026-11-30 に CUI UJC-HP-3-SMT-TR(電源だけの 6 ピン、20V 3A、秋月 116438)に替えた**(前は HRO の TYPE-C-31-M-12、16 ピン)。この充電器は D+・D−・SBU を使わないので 6 ピンで足りる。J1 は LCSC にないので、作者が秋月で買って手ではんだ付けする(JLC の BOM・CPL には入れない)。替えたとき: 回路図は `gen_charger_sch.py` で作り直し(J1 のほかは変わらないことを差分で確かめた)、基板は J1 の足の形を入れ替えて、J1 から出る線(CC1・CC2・VBUS・GND)だけを引き直した。ERC エラー 0、DRC エラー 0・つながっていないもの 0・回路図との食い違い 0、`check_charger_net.py` は一致。

| ファイル | 中身 |
|---|---|
| `KOGUMA-Mk4_Charger.kicad_sch` | 回路図(A2 1 枚)。左上に入力(USB-C、ポリスイッチ、HUSB238、TVS、15V の LED)、左下に守り(過電圧の見張り BQ771817、ラッチ、基板の温度)、真ん中の上に LTC4079、その下にシャント 3 つ、右上に J2・ヒューズ・0Ω(R301〜R304)。シャントとラッチはブロックの中を線でつなぎ、ブロックの間はラベル(ネットの名前)でつなぐ |
| `KOGUMA-Mk4_Charger.kicad_pcb` | 基板(84 × 36mm、2 層、1.6mm)。配線済み(表に信号、裏はほぼ全面 GND のベタ)。KiCad 10 の DRC でエラー 0・つながっていないもの 0・回路図との食い違い 0(2026-11-30)。裏のシルクに JLCPCB の公式のロゴ(グループ「JLCPCB_logo」)と文字。U100 の足の形はペーストの窓を変えてある(ライブラリから更新しない) |
| `KOGUMA-Mk4_Charger.kicad_pro` | プロジェクト。ネットクラス Power(0.5mm: GND、/VBUS、/VBUS_F、/IN_SW、/BAL*、/S?_C)、Battery(0.25mm・間 0.45mm: /BAT_*)と Default(0.25mm) |
| `KOGUMA-Mk4_Charger.kicad_sym` | このプロジェクト用の記号: LTC4079(データシート Rev.A の PIN FUNCTIONS)、HUSB238(データシート Rev.2.5 の表 1)、TLV431(Diodes の SOT23: 1 REF・2 K・3 A)、D_TVS_Uni(単方向の TVS)、BQ7718(データシート SLUSAX1L の表 6-1)、USB_C_PowerOnly_UJC-HP-3(J1。VBUS A9・B9、CC1 A5、CC2 B5、GND A12・B12・シェル S1) |
| `sym-lib-table` | 上の記号をプロジェクトのライブラリとして登録する |
| `KOGUMA-Mk4_Charger.pretty/` | このプロジェクト用の足の形: BQ7718 の WSON-8(TI の DPJ0008A、4 × 3mm、データシートの Land Pattern から。KiCad の標準にない)、J1 の CUI UJC-HP-3-SMT-TR(データシートの Recommended PCB Layout から。前の面の位置は前の HRO と同じで、口が基板の縁から 0.4mm 出る) |
| `fp-lib-table` | 上の足の形をプロジェクトのライブラリとして登録する |
| `KOGUMA-Mk4_Charger_schematic.pdf` | 回路図の PDF(KiCad がなくても見られる) |
| `logo/jlcpcb_logo.png` | JLCPCB の公式のロゴ(2026-11-30 に JLCPCB のヒカリさんからもらったもの。黒の地に青)。基板の裏のシルクのロゴはこれから作った(docs/charger.md の 5 章) |
| `board_charger.png` | 基板の 3D の絵(上が表、下が裏。2026-11-30 に J1 を替えたあとのもの) |
| `jlcpcb/` | JLCPCB に上げるファイル: ガーバーとドリルの zip、BOM、CPL(部品の位置)。注文の手順は docs/charger.md の 6 章 |
| `make_jlc_files.py` | `jlcpcb/` のファイルを作るスクリプト。基板・回路図を読むだけ(書きかえない)なので、KiCad で手を入れたあとも走らせてよい |
| `gen_charger_sch.py` | 回路図と記号を作るスクリプト |
| `check_charger_net.py` | 回路図のつながりを、「こうつながっているはず」の表と比べるスクリプト |
| `gen_charger_pcb.py` | 基板を作る(部品を置く)スクリプト。`.kicad_pro` も書く |
| `route_charger_pcb.py` | 配線のスクリプト。0.05mm の格子の上で道を探して(A*)線を引き、縦・横・45° にならす。つなげないネットがあれば、それを先にして引き直す。そのあと GND のビア、ベタ(GND と熱のためのベタ)、最後に DRC |

![配線(上が表、下が裏)](board_charger.png)

足の形は BQ7718 のほかはすべて KiCad の標準のライブラリ。LTC4079・HUSB238 は `DFN-10-1EP_3x3mm_P0.5mm_EP1.65x2.38mm`(LTC の DD パッケージ。HUSB238 の裏のパッドは 1.7 × 2.4mm)。0603・0805・ヒューズ・D202・R201 の番号はシルクではなく F.Fab(組み立て図)の部品の真ん中に書いた(詰めて並べているため)。

## 部品の番号

- 入力は 1 けた: J1(USB-C)、U3(HUSB238)、D1(TVS)、C1、R1(VSET)、F1、R2・D3・D2(15V の LED)、TP1〜TP3(テスト用のパッド)
- 充電の部品は百の位が 1。十の位が 0 なら充電 IC のまわり(U100・R101〜R109・C101〜C103・D101・TH1)、1〜3 ならそのセルのシャント(セル 1 なら U110・Q110・R111〜R118・C111・C112・D111)
- 百の位が 2 は過電圧の見張り・ラッチ・入力のスイッチ(U200・Q201・Q203〜Q206・R201〜R210・C201〜C206・D201・D202。Q202 はなくした)
- J2(電池のバランス端子)、F2〜F4(電池の線のヒューズ)、R301〜R304(BAL と SNS を分ける 0Ω。R304 は FB 用)、H1〜H4(取り付けの穴)

## ネットの名前

| ネット | 中身 |
|---|---|
| `VBUS` | USB-C の VBUS(F1 の前) |
| `VBUS_F` | F1 のあと。HUSB238 の VIN、TVS、入力のスイッチ(Q205)、15V の LED、充電中の LED、ラッチの電源 |
| `GND` | USB の GND = 電池の −(J2 の 1 番) |
| `BAT_B1`・`BAT_B2`・`BAT_P` | J2 の 2・3・4 番(ヒューズ F4・F3・F2 の前) |
| `CC1`・`CC2`・`VSET` | HUSB238 のまわり(D+・D− はつながない) |
| `SNS1`〜`SNS3`・`SNS_FB` | ヒューズの出口から 0Ω(R301〜R304)で分けた、電圧を測る線(シャントの分圧・TLV431 のアノード。SNS_FB は FB の分圧の上)。電流はほとんど流れない |
| `BAL1`〜`BAL3` | ヒューズのあと。BAL3 が電池の +(LTC4079 の BAT)。セル *k* は BAL(*k*−1)(セル 1 は GND)〜 BAL*k* |
| `EN`・`PROG`・`FB`・`FBG`・`TIMER`・`CHRG`・`CHRG_LED` | LTC4079 のまわり |
| `NTCBIAS`・`NTC`・`NTC_T` | 基板の温度(R107・R108・TH1) |
| `S1_REF`・`S1_K`・`S1_B`・`S1_C`・`S1_D`・`S1_L` など | セル 1〜3 のシャントの中(REF = TLV431 の REF、K = TLV431 のカソード、B = PNP のベース、C = PNP のコレクタ、D = ダンパ、L = LED) |
| `OVP_VDD`・`OVP_V1`〜`OVP_V3`・`OVP` | 過電圧の見張り(BQ771817 の電源・セルの入力・OUT) |
| `OVP_L`・`OVP_PG`・`OVP_N`・`OVP_LED` | ラッチ(OVP_L が High で止まったまま。Q201 のゲートへ。OVP_N はラッチが入ると 0V) |
| `IN_SW`・`SW_G`・`SW_N` | 入力のスイッチ(Q205 のあとが IN_SW = LTC4079 の IN。見張りが働くと切れる) |
| `PROG_TP` | TP3(R109 の先) |
| `PWR_Z`・`PWR_LED` | 15V の LED(R2・D3・D2) |

## 作り直し方(リポジトリの一番上で)

```
python3 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_sch.py          # 回路図と記号
python3 hardware/kicad/KOGUMA-Mk4_Charger/check_charger_net.py        # つながりの確かめ(「一致」と出れば OK)
/usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_pcb.py   # 基板(部品を置く)と .kicad_pro
/usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/route_charger_pcb.py # 配線・GND のベタ・DRC(5〜15 分)
kicad-cli sch export pdf -o hardware/kicad/KOGUMA-Mk4_Charger/KOGUMA-Mk4_Charger_schematic.pdf hardware/kicad/KOGUMA-Mk4_Charger/KOGUMA-Mk4_Charger.kicad_sch   # 回路図の PDF
```

- `board_charger.png`(基板の絵)は、`kicad-cli pcb render --side top`・`--side bottom` で出した 2 枚を上下に並べたもの(並べるスクリプトはリポジトリにない)

- `kicad-cli` と `pcbnew`(KiCad 7 以上)、配線には numpy と scipy(`python3-numpy`・`python3-scipy`)が要る
- **基板は 2026-11-30 に手で直した(J1 の入れ替え、ロゴ)ので、`gen_charger_pcb.py`・`route_charger_pcb.py` はもう走らせない**(走らせると J1 が前の HRO に戻り、ロゴも消える)。`gen_charger_sch.py` は J1 を CUI にしてあるので走らせてよいが、Linux 以外では環境変数 `KICAD_SYMBOLS` に KiCad の記号のライブラリの場所を入れる
- **作者が KiCad で回路図・基板に手を入れたら、これらのスクリプトは走らせない**(ファイルを最初から作り直すので、手で直したところが消える)。そのあとは KiCad で直接直す
- `check_charger_net.py` は、KiCad で回路図を直したあとでも使える(表と違う所を表示する)。ただし KiCad 9 で保存したファイルは KiCad 7 の kicad-cli では読めないので、作者の PC の KiCad 9 の kicad-cli で走らせる
