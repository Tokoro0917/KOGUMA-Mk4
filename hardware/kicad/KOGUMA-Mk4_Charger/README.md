# KOGUMA-Mk4_Charger(電池の充電器)

機体の電池(3S)を、USB-C の 5V からセルごとに充電する基板(2026-11-29)。200mAh の電池を 1C(1 セル 200mA)で、**2 個同時に**充電する(J2 が電池 A、J3 が電池 B)。設計の中身・部品の決め方・使い方は [docs/charger.md](../../../docs/charger.md)。

KiCad 9 で開く(`KOGUMA-Mk4_Charger.kicad_pro`)。ファイルは KiCad 7 の形式で作ったので、初めて開くと新しい形式に変換される。

| ファイル | 中身 |
|---|---|
| `KOGUMA-Mk4_Charger.kicad_sch` | 回路図(A2 1 枚)。入力(USB-C → F1 → D1 → Q1 → +5V)、セルの充電 6 組(PS*c* → U*c*。*c* = 1〜3 が電池 A、4〜6 が電池 B)、バランス端子 J2・J3。線は引かず、ピンごとのラベル(ネットの名前)でつないである |
| `KOGUMA-Mk4_Charger.kicad_pcb` | 基板(74 × 84mm、2 層、1.6mm)。**部品を置いたところまで。配線は作者が KiCad で引く** |
| `KOGUMA-Mk4_Charger.kicad_pro` | プロジェクト。ネットクラス Input(1.0mm: GND、+5V、/VBUS、/VBUS_F)、Power(0.5mm: /VCHG*、/A_BAL*、/B_BAL*)、Default(0.25mm) |
| `KOGUMA-Mk4_Charger.kicad_sym` | このプロジェクト用の記号: BQ21040(TI のデータシート SLUSCE2D の 6 章のピン)、B0505S-2WR3(YLPTEC のデータシートの 5 ページのピン: 1 +Vin、2 −Vin、4 −Vout、6 +Vout)、D_TVS_Uni(単方向の TVS) |
| `sym-lib-table` | 上の記号をプロジェクトのライブラリとして登録する |
| `KOGUMA-Mk4_Charger_schematic.pdf` | 回路図の PDF(KiCad がなくても見られる) |
| `place_charger.png` | 部品の配置の図(表の面。銅・シルク・部品の外形) |
| `gen_charger_sch.py` | 回路図と記号を作るスクリプト |
| `check_charger_net.py` | 回路図のつながりを、「こうつながっているはず」の表と比べるスクリプト |
| `gen_charger_pcb.py` | 基板を作る(部品を置く)スクリプト。`.kicad_pro` も書く |

![部品の配置](place_charger.png)

足の形はすべて KiCad の標準のライブラリ(DC-DC は TRACO TBA2 の足の形。1・2・4・6 番のピンの位置・穴が B0505S-2WR3 と同じ)。

## ネットの名前

| ネット | 中身 |
|---|---|
| `VBUS` | USB-C の VBUS(F1 の前) |
| `VBUS_F` | F1 のあと(D1・C1・Q1 のソース・C2) |
| `SS_G` | Q1 のゲート(ゆっくり ON にする C2・R3) |
| `+5V` | Q1 のあと。PS1〜PS6 の入力 |
| `GND` | USB の GND。PS1〜PS6 の −Vin(2 番)まで |
| `VCHG1`〜`VCHG6` | PS*c* の出力(+Vout、6 番)= U*c* の VIN |
| `A_BAL0`〜`A_BAL3`・`B_BAL0`〜`B_BAL3` | 電池 A(J2)・電池 B(J3)のバランス端子。BAL0 が電池の −、BAL3 が +。セル *k* は BAL(*k*−1)(−)〜 BAL*k*(+)。セルの充電の部品の GND は BAL(*k*−1) |
| `TS1`〜`6`・`ISET1`〜`6`・`CHG1`〜`6`・`LED1`〜`6`・`CC1`・`CC2`・`LED_PWR` | IC のまわりの小さなネット |

## 作り直し方(リポジトリの一番上で)

```
python3 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_sch.py          # 回路図と記号
python3 hardware/kicad/KOGUMA-Mk4_Charger/check_charger_net.py        # つながりの確かめ(「一致」と出れば OK)
/usr/bin/python3.12 hardware/kicad/KOGUMA-Mk4_Charger/gen_charger_pcb.py   # 基板(部品を置くまで)と .kicad_pro
```

- `kicad-cli` と `pcbnew`(KiCad 7 以上)が要る
- **作者が KiCad で回路図・基板に手を入れたら、これらのスクリプトは走らせない**(ファイルを最初から作り直すので、手で直したところが消える)。そのあとは KiCad で直接直す
- `check_charger_net.py` は、KiCad で回路図を直したあとでも使える(表と違う所を表示する)
