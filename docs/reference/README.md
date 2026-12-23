# 参考資料

| ファイル | 中身 |
|---|---|
| `KOGUMA-CHAN.MkII_v2.pdf` | MK3(KOGUMA MkIIl)の回路図(KiCad、A3、1枚)。MK4 の資料で「MK3 と同じ」と書いた回路(壁センサ、電源スイッチ、ファン、LED、ブザー、スイッチ、発振子など)の元 |
| [`sakuranezumi_gen3.md`](sakuranezumi_gen3.md) | 参考にした記事「さくらねずみ玄3のハードウェア紹介」(sshun さん、2026-12-02)の要点と、MK4 で確かめたこと(IMU のパスコン・加速度のレンジ、電池の電圧の分圧、壁センサの受光) |
| [`carmine_2023.md`](carmine_2023.md) | 参考にした記事「2023年度クラシックマウス XM702 carmine」(b4rrAcud4 さん、2024-02〜03、概要・メカ・ハードウェア・ソフトウェアの 4 本。全日本 2023 優勝、3S 180mAh)の要点と、MK4 と比べたこと(電流の制御・多段加速・壁切れ・IMU の振動・エンコーダ・ファン・スカート) |

## `datasheets/`(2026-11-23)

部品のデータシート。メーカーのサイトは自動の取得を受け付けないことが多いので、取れたものをここに残す。

| ファイル | 部品 |
|---|---|
| `MP6551_MPS.pdf` | MPS MP6551(モータードライバ、Rev.1.0) |
| `STM32H725_DS13311.pdf` | ST STM32H725xE/G(MCU、DS13311)。2026-11-26 に H562 へ替えたので、今は使っていない |
| `STM32H562_DS14258.pdf` | ST STM32H562xx/563xx(MCU、DS14258 Rev 6。LCSC C24262461 の資料)。2026-11-26 に H725 から替えた。VFQFPN68 は LDO だけ(図22: VCAP 2 本に 2.2µF ずつ、ESR 100mΩ 以下は表22)、ピン配置は図6、パッケージは 6.3 章(B029、パッド 6.4 × 6.4mm) |
| `LXDC55FAAA_Murata.pdf` | 村田 LXDC55FAAA-203(3.3V の DC-DC) |
| `CSTNE10M0G52Z000R0_Murata.pdf` | 村田 CSTNE10M0G52Z000R0(発振子、JGC42-8974A。推奨ランドはこれを見る) |
| `CSTNE10M0G52A000R0_Murata.pdf` | 村田 CSTNE10M0G52A000R0(発振子、LCSC C907976 の資料。車載用、仕様は Z と同じ: 10.000MHz、±0.50%、−40〜125°C、温度で ±0.20%、経年 ±0.10%、40Ω 以下、10pF、3.2 × 1.3mm)。2026-11-26 に Y1 をこれに替えた |
| `MT6835_Rev1.3.pdf` | MagnTek MT6835(エンコーダ。在庫がないので 2026-12-12 に AS5147U へ替えた) |
| `AS5147U_Infineon_V1.00.pdf` | Infineon(ams)AS5147U(エンコーダ、V1.00 2026-09-10。ピンは表2(TSSOP-14)、3.3V で使うときは VDD と VDD3V3 をつなぐ(6.1 章)、SPI はモード1・最高 10MHz(6.5 章)、磁界は IC の面に垂直に 35〜70mT。2026-12-12 に MT6835 から替えた) |
| `NJU6080.pdf` | 日清紡 NJU6080(壁センサの発光の定電流ドライバ。在庫がないので 2026-11-26 に NJW4615A へ替えた) |
| `NJW4615A_Nisshinbo.pdf` | 日清紡 NJW4615A(壁センサの発光の定電流ドライバ。NJU6080 と同じピン、VDD 2.5〜35V、±1.2%、PWM で点くまで 3µs。2026-11-26) |
| `LP5009_LP5012_TI_SLVSEH2B.pdf` | TI LP5009・LP5012(表示の LED 7 個の I2C の定電流ドライバ U8。Rev. B、2020-08。ピンは 6 章、電流の決め方は 8.3.3、レジスタは 8.6、ランドは RUK0020B。2026-12-03) |
| `HY0020_FDK_Ver3.0.pdf` | FDK HY0020(BLE モジュール) |
| `HY0020_AppNote_FDK_Ver1.1.pdf` | FDK HY0020 のアプリケーションノート(2024-09-05)。**3 章にリフローの条件**: 150〜180℃ を 60〜120 秒、220℃ 以上 60 秒以下、255℃ 以上 5 秒以下、ピーク 260℃ まで、リフローは 2 回まで。防湿袋を開けたら 5〜30℃・60%RH 以下で 168 時間以内に付ける。2.5 章: 1pin マーク・管理記号・テスト端子ははんだ付けしない(メタルマスクを開けない)。4 章: 樹脂の筐体は 0.5mm 以上離す(2026-12-13 に保存) |
| `INA241A_TI_SBOSA30D.pdf` | TI INA241A(モーターの電流センスアンプ) |
| `DFE201610E_Murata_JETE243A.pdf` | 村田 DFE201610E(SMPS のインダクタ L1、2.2µH)。ユーザーから(2026-11-23) |
| `SMF_Littelfuse.pdf` | Littelfuse SMF シリーズ(VBAT の TVS D1、SMF13A)。ユーザーから(2026-11-23) |
| `IRLML6344_Infineon.pdf` | Infineon IRLML6344(ファンの MOSFET Q40)。ユーザーから(2026-11-23) |
| `LSM6DSR_ST.pdf` | ST LSM6DSR(IMU)。ユーザーから(2026-11-23) |
| `OPA2354_TI_ja.pdf` | TI OPAx354(受光アンプ、日本語版 Rev.H)。ユーザーから(2026-11-23) |
| `AN5419_STM32H72x_hardware.pdf` | ST AN5419(STM32H72x/73x のハードウェアの始め方。電源のコンデンサ)。ユーザーから(2026-11-23) |
| `AN2606_STM32_bootloader.pdf` | ST AN2606(STM32 の書き込み用のプログラム。H72x は USART1 が PA9・PA10 だけ)。ユーザーから(2026-11-23) |
| `OPV332_TT.pdf` | TT Electronics OPV332(壁センサの発光、VCSEL、Rev D)。足の間隔 約 1.0〜1.5mm、連続 12mA まで。ユーザーから(2026-11-23、ブランチ `claude/trusting-dirac-1tdt54`、`docs/bom_board.md`) |
| `SFH229FA_ams-OSRAM.pdf` | ams OSRAM SFH 229 FA(壁センサの受光、Version 1.6)。**2025-11-28 に生産終了**。ユーザーから(2026-11-23) |
| `APTD1608LSECK-J4-PF_Kingbright.pdf` | Kingbright APTD1608LSECK/J4-PF(LED、1608、高さ 0.95mm、1番がカソード)。ユーザーから(2026-11-23) |
| `APTD1608LVBC-D_Kingbright.pdf` | Kingbright APTD1608LVBC/D(青の LED、1608、高さ 0.95mm、1番がカソード、2mA で VF 2.2〜2.65〜3.0V・30〜65mcd)。JLC(LCSC C5879217)から(2026-12-04)。2026-12-04 から UI と表示の LED はこれ |
| `SMT-0540-S-R_PUI.pdf` | PUI Audio SMT-0540-S-R(ブザー、推奨ランド)。ユーザーから(2026-11-23) |
| `TVAF06-A020B-R_Jianfu.pdf` | Jianfu TVAF06-A020B-R(タクトスイッチ、仕様書 2011101401)。ユーザーから(2026-11-23)。2026-11-26 に TS-1088-AR02016 へ替えた |
| `TS-1088-AR_XUNPU.pdf` | XUNPU TS-1088-AR シリーズ(タクトスイッチ SW2 の TS-1088-AR02016、LCSC C720477)。3.0 × 3.9mm(つめを入れて 5.0)、高さ 2.0mm、160gf、DC 12V 50mA、位置決めの足なし。推奨ランド 2.00 × 1.05mm を外 5.50・内 3.40mm。2026-11-26 |
| `SSSS8_Alps.pdf` | Alps Alpine SSSS8 シリーズ(電源スイッチ SSSS810701 は図番 3。定格 0.3A 5V DC)。ユーザーから(2026-11-23) |
| `GRM219R61E106KA12_Murata.pdf` | 村田 GRM219R61E106KA12(10µF 25V 0805、厚さ 0.85±0.1mm)。ユーザーから(2026-11-23) |
| `AO4407A_AOS.pdf` | AOS AO4407A(電源スイッチの MOSFET Q1、Rev 11.1。SOA で電源を入れた瞬間を確かめた)。ユーザーから(2026-11-23) |
| `T52x_KEMET_T2076.pdf` | KEMET T52x(ポリマータンタル、T521V476M025ATE040 は V ケース 1.9±0.1mm、ESR 40mΩ)。ユーザーから(2026-11-23) |
| `PMR18_ROHM_ja.pdf` | ROHM PMR18EZP(モーターの電流のシャント 5mΩ、1W は端子 80°C まで、厚さ 0.42±0.15mm)。ユーザーから(2026-11-23)。5mΩ は 2026-11-26 に RLM12 へ替えた(10mΩ のファンの R43 はこのまま) |
| `RLM12_TA-I.pdf` | TA-I RLM12 シリーズ(TRLM-120S032E。モーターの電流のシャント R22・R32 の RLM12FTCMR005、LCSC C316225)。金属板、1W、±50ppm/°C、−55〜170°C、AEC-Q200、3.2 × 1.6 × 0.6±0.2mm。2026-11-26 |
| `MBR230LSFT1_onsemi.pdf` | onsemi MBR230LSFT1G(ファンの還流ダイオード D40、推奨パッド)。ユーザーから(2026-11-23)。2026-11-30 に PMEG40T30ERX へ替えた |
| `PMEG40T30ER_Nexperia.pdf` | Nexperia PMEG40T30ER(ファンの還流ダイオード D40 の PMEG40T30ERX、LCSC C552920。40V 3A、IFSM 40A、Tj 175°C、SOD-123W(CFP3))。LCSC から(2026-11-30) |
| `PE1206FRM7W0R047L_Yageo.pdf` | Yageo PE シリーズ(ファンの電流のシャント R43 の PE1206FRM7W0R047L、LCSC C875682。47mΩ ±1%、0.5W、±75ppm/°C、AEC-Q200)。LCSC から(2026-11-30) |
| `CL05A225KP5NSNC_Samsung.pdf` | Samsung の MLCC のカタログ(品番の決まり。VCAP の C54・C65 とエンコーダの C86・C87 の CL05A225KP5NSNC、LCSC C107369、2.2µF ±10% 10V X5R)。LCSC から(2026-11-30) |
| `GJM1555C1H2R2BB01D_Murata.pdf` | 村田 GJM のカタログ(受光アンプの帰還 C74〜C77 の GJM1555C1H2R2BB01D、LCSC C88886、2.2pF ±0.1pF 50V C0G)。LCSC から(2026-11-30) |
| `0402WGF4700TCE_UNI-ROYAL.pdf` | UNI-ROYAL 0402WGF シリーズ(PD_BIAS の R79・R86 の 470Ω、LCSC C25117)。LCSC から(2026-11-30) |
| `BLM18PG_Murata_ENFA0003.pdf` | 村田 BLM18 シリーズ(フェライトビーズ FB1・FB2、BLM18PG221SN1D)。ユーザーから(2026-11-23) |

### 充電器(`docs/charger.md`、2026-11-29。PD 15V + LTC4079 + セルごとのシャント)

| ファイル | 部品 |
|---|---|
| `LTC4079_ADI.pdf` | ADI LTC4079(60V・250mA のリニアの充電 IC、U100、Rev.A)。ピンは PIN FUNCTIONS(7 ページ)、FB 1.165〜1.175V・ICHG = 250 × 1.19V / RPROG・C/10 は電気的特性の表、分圧の決め方と FBG の 160Ω は 14 ページ、TIMER は 18.2nF で 1 時間、EN 1.19V、θJA 43°C/W |
| `HUSB238_Hynetek.pdf` | Hynetek HUSB238(USB PD の受け側の IC、U3、Rev.2.5。中国語)。ピンは表 1、VSET の抵抗は表 6(14kΩ で 15V)、ISET は表 7(0Ω で 1.25A)、`_002DD` は頼んだ電圧がないと次に低い電圧を頼む(注文の表)。裏のパッド 1.7 × 2.4mm |
| `TLV431_Diodes.pdf` | Diodes TLV431(1.24V のシャントの基準、U110 など、DS32088)。SOT23 のピンは 1 REF・2 CATHODE・3 ANODE。B は 1.234〜1.246V(25°C)、IREF 0.15µA(最大 0.5µA)、最小の電流 80µA |
| `BCX53_Nexperia.pdf` | Nexperia BCX53(PNP 80V 1A、SOT-89、Q110 など)。Nexperia の足の番号は 1 エミッタ・2 コレクタ・3 ベース(Table 3)。KiCad の記号・足の形は 1 ベース・3 エミッタ(Infineon の番号)だが、足の位置は同じ(放熱板を上にして上から見ると左がベース・右がエミッタ)。hFE は -16 で 100〜250 |
| `SMD1210-050-24V_TECHFUSE.pdf` | TECHFUSE SMD1210-050-24V(ポリスイッチ、F1)。24V、保持 0.5A・遮断 1.0A(25°C)、抵抗 0.18〜0.9Ω |
| `0466_Littelfuse.pdf` | Littelfuse 0466 シリーズ(1206 の速断ヒューズ。F2 は 0466.500NRHF = 0.5A・冷えた抵抗 0.248Ω、F3・F4 は 0466002.NRHF = 2A・0.030Ω。63V) |
| `BQ7718_TI.pdf` | TI BQ7718(2〜5 セルの過電圧の見張り、U200、SLUSAX1L)。BQ771817 は 4.275V・ヒステリシス 標準 50mV(最小 0・最大 100mV)・遅れ 1 秒・OUT は CMOS で High。ピンは表 6-1、3 セルのつなぎ方は図 9-10(V5・V4・V3 をまとめる)、RIN 1kΩ・CIN 0.01〜0.1µF・RVD 100Ω〜1kΩ・CVD 0.1µF は表 9-1。足の形(DPJ0008A)は最後の EXAMPLE BOARD LAYOUT: パッド 0.7 × 0.25mm、列の間 3.7mm、ピッチ 0.65mm、裏のパッド 2.3 × 2.3mm |
| `NCP18_Murata.pdf` | Murata NCP18 シリーズ(0603 の NTC、TH1 は NCP18XH103F03RB = 10kΩ・B 3380K)。温度と抵抗の表: 75°C で 1.925kΩ、80°C で 1.669kΩ(基板の温度で充電を止める所 1.87kΩ ≈ 76°C の確かめ) |
| `2N7002_onsemi.pdf` | onsemi 2N7002(N チャネル MOSFET 60V、SOT-23、Q201・Q203・Q206。部品は CJ の 2N7002)。ピンは 1 ゲート・2 ソース・3 ドレイン、しきい値 最大 2.5V |
| `AO3401A_AOS.pdf` | AOS AO3401A(P チャネル MOSFET 30V、SOT-23、ラッチの Q204 と入力のスイッチの Q205)。ピンは 1 ゲート・2 ソース・3 ドレイン、VGS は ±12V まで(15V のときは R207・R208、R209・R210 で半分にする)、しきい値 −0.5〜−1.3V |
| `RC2512_Yageo.pdf` | YAGEO RC シリーズ(厚膜のチップ抵抗。シャントの逃がす抵抗 R115 など RC2512FK-0730RL = 30Ω 1W 2512。電力は 70°C から 155°C まで直線で下がる) |
| `RT0603_Yageo.pdf` | YAGEO RT シリーズ(薄膜 0.1% のチップ抵抗。R104・R105・R112 など、満充電とシャントのしきい値を決める抵抗。R111 も 2026-12-14 まではこれ) |
| `AR03_Viking.pdf` | Viking AR シリーズ(薄膜のチップ抵抗)。R111・R121・R131 の AR03BTCX4752(C319611、2026-12-14 から)。品番の読み方(Part Numbering): AR03 = 0603、B = ±0.1%、T = テープ、C = ±25ppm/°C、X = 1/10W、4752 = 47.5kΩ。0603 の大きさ 1.55 × 0.80mm、最大の電圧 50V |
| `KT-0603R_KENTO.pdf` | KENTO KT-0603R(赤の LED 0603、D101・D111〜D131・D201) |
| `KT-0603W_KENTO.pdf` | KENTO KT-0603W(白の LED 0603、D2) |
| `1206W4F1001T5E_UniRoyal.pdf` | UNI-ROYAL 1206W4F1001T5E(1kΩ 1/4W 1206、BQ771817 の VDD の R201) |
| `CL10B105KA8NNNC_Samsung.pdf` | Samsung CL10B105KA8NNNC(1µF 25V X7R 0603、LTC4079 の BAT の C102)。品番の B = X7R(125°C まで)、A = 25V |
| `CL21A226MAQNNNE_Samsung.pdf` | Samsung CL21A226MAQNNNE(22µF 25V X5R 0805、シャントのダンパの C112・C122・C132)。品番の A = X5R、A = 25V。DC バイアスの図: 4.2V で約 −45〜−50%(実際は約 11µF) |
| `0805W8F330LT5E_UniRoyal.pdf` | UNI-ROYAL 0805W8F330LT5E(0.33Ω ±1% 1/8W 0805、ダンパの R117・R127・R137) |
| `1N4148W_Semtech.pdf` | 1N4148W(小信号ダイオード 75V、SOD-123、ラッチの D202)。1 番がカソード |
| `BZT52C10_CJ.pdf` | CJ BZT52C10(10V のツェナー)。初めの D3(C2103)。2026-11-30 に下の R+O の品に替えた |
| `BZT52C10_RO.pdf` | R+O(Hongjiacheng)BZT52C10(10V のツェナー、350mW、SOD-123、D3。C19077408、JLC の Preferred なので Economic の組み立てで拡張部品の手数料がかからない)。15V が来たときだけ電源の LED を点ける。LCSC の表では 9.5〜10.5V |
| `TYPE-C-31-M-12_HRO.pdf` | Korean Hroparts TYPE-C-31-M-12(USB-C 16 ピン、20V 5A)。2026-11-30 まで J1(CUI に替えた) |
| `UJC-HP-3-SMT-TR_CUI.pdf` | CUI UJC-HP-3-SMT-TR(電源だけの USB-C 6 ピン、20V 3A、秋月 116438)。**2026-11-30 から J1**。Recommended PCB Layout(2 ページ): パッドの高さ 1.15mm、幅 GND 0.90・VBUS 0.80・CC 0.70mm、中心の間 GND 5.50・VBUS 3.04・CC 1.00mm。シェルの足はパッド 1.00 × 1.70mm・穴 0.50 × 1.20mm、左右 8.64mm・前後 3.80mm(後ろの足はパッドと同じ列)。本体の前の面から前の足まで 2.60mm。図は文字が線で描かれていて、テキストでは読めない |
| `5077CR-16-SMC2_Neltron.pdf` | Neltron 5077CR-16-SMC2-BK-TR(USB-C 16 ピン、秋月 114356)。2026-11-30 に J1 の候補として比べた(使わなかった。J1 は CUI にした)。推奨の基板の寸法(パッドの位置と幅、ピンの穴 φ0.65、シェルの足の穴の位置 8.64・4.18、足の長さ 1.10・0.80、前の面から足まで 2.60)が HRO と同じ(差は 0.03mm 以内)なので、今の足の形にそのまま付く。定格の電圧が 5V と書いてある(HRO は 20V)。耐電圧は AC 100V 1 分 |
| `XH_JST.pdf` | JST XH コネクタ(バランス端子 J2 の B4B-XH-A)。3A、2.5mm。1 ページの PC board layout(Top entry type): 穴は 3 ピン以上で φ0.9(+0.1/−0)、高さ 9.8mm。図の数字は poppler(pdftoppm)では字体がなくて出ない。PyMuPDF なら読める |

SMF18A(D1)は上の `SMF_Littelfuse.pdf`(VR 18V、VBR 20.0〜22.1V、29.2V で抑える)。
