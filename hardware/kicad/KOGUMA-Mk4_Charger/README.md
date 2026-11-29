# KOGUMA-Mk4_Charger(電池の充電器)

機体の電池(3S)を充電する基板(2026-11-29)。USB-C の PD で 15V を受け、電池ごとに LTC4079 で 3S をまとめて 200mA で充電し、セルごとのシャント(TLV431 + PNP + 抵抗)で 4.19V を超えないように押さえる。電池は 2 個まで(J2 が電池 A、J3 が電池 B)。設計の中身・部品の決め方・使い方は [docs/charger.md](../../../docs/charger.md)。

KiCad 9 で開く(`KOGUMA-Mk4_Charger.kicad_pro`)。ファイルは KiCad 7 の形式で作ったので、初めて開くと新しい形式に変換される。

| ファイル | 中身 |
|---|---|
| `KOGUMA-Mk4_Charger.kicad_sch` | 回路図(A2 1 枚)。左に入力(USB-C、HUSB238、TVS、ポリスイッチ、15V の LED)、真ん中の列が電池 A(LTC4079 とシャント 3 つ、J2)、右の列が電池 B。線は引かず、ピンごとのラベル(ネットの名前)でつないである |
| `KOGUMA-Mk4_Charger.kicad_pcb` | 基板(74 × 66mm、2 層、1.6mm)。**部品を置いたところまで。配線は作者が KiCad で引く** |
| `KOGUMA-Mk4_Charger.kicad_pro` | プロジェクト。ネットクラス Power(0.5mm: GND、/VBUS、/VBUS_F、/A_BAL*・/B_BAL*、/A_C?・/B_C?)と Default(0.25mm) |
| `KOGUMA-Mk4_Charger.kicad_sym` | このプロジェクト用の記号: LTC4079(データシート Rev.A の PIN FUNCTIONS)、HUSB238(データシート Rev.2.5 の表 1)、TLV431(Diodes の SOT23: 1 REF・2 K・3 A)、D_TVS_Uni(単方向の TVS) |
| `sym-lib-table` | 上の記号をプロジェクトのライブラリとして登録する |
| `KOGUMA-Mk4_Charger_schematic.pdf` | 回路図の PDF(KiCad がなくても見られる) |
| `place_charger.png` | 部品の配置の図(表の面。銅・シルク・部品の外形) |
| `gen_charger_sch.py` | 回路図と記号を作るスクリプト |
| `check_charger_net.py` | 回路図のつながりを、「こうつながっているはず」の表と比べるスクリプト |
| `gen_charger_pcb.py` | 基板を作る(部品を置く)スクリプト。`.kicad_pro` も書く |

![部品の配置](place_charger.png)

足の形はすべて KiCad の標準のライブラリ。LTC4079・HUSB238 は `DFN-10-1EP_3x3mm_P0.5mm_EP1.65x2.38mm`(LTC の DD パッケージ。HUSB238 の裏のパッドは 1.7 × 2.4mm)。0603 の部品の番号はシルクではなく F.Fab に書いた(詰めて並べているため)。

## 部品の番号

- 入力は 1 けた: J1(USB-C)、U3(HUSB238)、D1(TVS)、C1、R1(VSET)、F1、R2・D3・D2(15V の LED)
- 電池 A は百の位が 1、電池 B は 2。十の位が 0 なら充電 IC のまわり(U100・R101〜R106・C101〜C103・D101)、1〜3 ならそのセルのシャント(セル 1 なら U110・Q110・R111〜R116・C111)
- J2(電池 A)・J3(電池 B)、H1〜H4(取り付けの穴)

## ネットの名前

| ネット | 中身 |
|---|---|
| `VBUS` | USB-C の VBUS(HUSB238 の VIN、TVS、F1 の前) |
| `VBUS_F` | F1 のあと。LTC4079 の IN、15V の LED、充電中の LED |
| `GND` | USB の GND = 電池 A・B の −(J2・J3 の 1 番) |
| `CC1`・`CC2`・`DP`・`DM`・`VSET` | HUSB238 のまわり |
| `A_BAL1`〜`A_BAL3`・`B_BAL1`〜`B_BAL3` | 電池のバランス端子の 2〜4 番。BAL3 が電池の +(LTC4079 の BAT)。セル *k* は BAL(*k*−1)(セル 1 は GND)〜 BAL*k* |
| `A_EN`・`A_PROG`・`A_FB`・`A_FBG`・`A_TIMER`・`A_CHRG`・`A_LED` | 電池 A の LTC4079 のまわり(電池 B は `B_`) |
| `A_REF1`・`A_K1`・`A_B1`・`A_C1` など | シャントの中(REF = TLV431 の REF、K = TLV431 のカソード、B = PNP のベース、C = PNP のコレクタ) |
| `PWR_Z`・`PWR_LED` | 15V の LED(R2・D3・D2) |

## 作り直し方(リポジトリの一番上で)

```
python3 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_sch.py          # 回路図と記号
python3 hardware/kicad/KOGUMA-Mk4_Charger/check_charger_net.py        # つながりの確かめ(「一致」と出れば OK)
/usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_pcb.py   # 基板(部品を置くまで)と .kicad_pro
```

- `kicad-cli` と `pcbnew`(KiCad 7 以上)が要る
- **作者が KiCad で回路図・基板に手を入れたら、これらのスクリプトは走らせない**(ファイルを最初から作り直すので、手で直したところが消える)。そのあとは KiCad で直接直す
- `check_charger_net.py` は、KiCad で回路図を直したあとでも使える(表と違う所を表示する)
