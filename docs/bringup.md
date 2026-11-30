# 実機の立ち上げの手順

KOGUMA MK4 の基板ができて、初めてファームウェアを動かすときの手順です(2026-11-30)。
`software/main-controller/README.md` の「実装の進め方」のステップ 0〜13 を、**上から順にやればよい形**に並べました。
各ステップに「何をする → 何が出れば成功 → だめなときに見る所」を書いています。

- 決まり: 1 つのステップが成功してから次へ進む。特に **5(モーターの向き)が終わるまで、走るモードを選ばない**
- 出力は全部 `software/main-controller/logs/` に残す(下の「出力の残し方」)。値を決めるときは、まずここを見る
- 符号や値を直したら、ビルドし直して書き込み、**同じステップをもう一度** やって確かめる
- 困ったら、そのときの出力(`logs/` のファイル)を Claude に渡す

## 0. 用意するもの

| もの | 使い道 |
|---|---|
| STLINK-V3MODS と J7 のケーブル | ブートローダ・プログラムの書き込み、シリアル(機体 → PC。J7 の 2 番 UART_TX) |
| PC: STM32CubeProgrammer | 書き込み(ステップ 0) |
| PC: Chrome か Edge と `software/viewer/viewer.html` | シリアルを見る・ログのグラフ(`software/viewer/README.md`) |
| PC: Python 3 と `pip install bleak pyserial` | `software/main-controller/tools/mouse.py`(出力を `logs/` に保存する・コマンドを送る) |
| 電源装置(電流の上限を決められるもの) | 最初の電源入れ(12.0V、上限 0.3A) |
| 3 セルのリポ(満充電で 12.6V) | ステップ 2 から |
| テスター | 電源の確かめ |
| 機体を浮かせる台(タイヤが机に付かないもの) | ステップ 5・6・7 |
| 線 1 本(STLINK の仮想 COM の送る側 → TP1) | PC からコマンドを送るとき(ステップ 10 から。それまではタイヤとスイッチだけで操作できる) |

**ビルド**(Claude がやってもよい。どちらも警告 0 で通ることを確かめてある):

```bash
cd software/bootloader && cmake --preset Release && cmake --build --preset Release
cd software/main-controller/KOGUMA-Mk4 && cmake --preset Debug && cmake --build --preset Debug
```

できるもの: `software/bootloader/build/Release/KOGUMA-Mk4-bootloader.hex` と `software/main-controller/KOGUMA-Mk4/build/Debug/KOGUMA-Mk4.hex`

### 出力の残し方

シリアルの出力は、次のどちらかで `software/main-controller/logs/` に残す。

- **ビューア**: 「保存先フォルダ」で `software/main-controller/logs/` を選んでおくと、`#BEGIN … #END` のかたまり(ログ・迷路など)が自動で保存される
- **mouse.py**(`software/main-controller/` で): ふつうの行(このあとの `CHECK …`・`MOTOR_ID,…` など)も全部残すときはこれを使う

```bash
python tools/mouse.py --port COM5 listen --seconds 20 --save bringup
```

`[保存しました] logs/20261201-103000_bringup.txt` と出れば成功。`COM5` は STLINK の仮想 COM ポート(Windows のデバイスマネージャーの「ポート (COM と LPT)」に出る「STMicroelectronics STLink Virtual COM Port」の番号)。**ビューアで同じポートを開いていると使えない**ので、ビューアの接続は切っておく。

### 機体の操作(MODES.md と同じ)

- **左タイヤでモード、右タイヤで No.** を選ぶ。タイヤを前に半回転させるごとに 1 つ上がる(後ろに回すと下がる)
- LED: V 字の先の 3 個(D92・D91・D90)がモードの 4・2・1、左の角 2 個(D96・D95)が No. の 8・4、右の角 2 個(D94・D93)が No. の 2・1
  - 例: モード5 No.7 は、V 字の先の D92・D90 と、D95・D94・D93
- **SW2 で決定** → 前センサに手をかざして離す(または SW2 を 1 秒以上押し続けて離す)→ 1 秒後に始まる
- 終わったら「ロード中」(LED が 1 個ずつ点いていく。約 1 秒)のあと、同じモード・No. に戻る

## 1. 電源を入れる前(はんだ付けの確かめ)

1. テスターで、電池の + と GND、+3V3 と GND がショートしていないことを確かめる(抵抗が 0Ω 近くなら、電源を入れない)
2. 電源装置を **12.0V、電流の上限 0.3A** にして、電池のコネクタにつなぐ。SW1(電源)を入れる
3. 電流が上限に張り付いていないこと、+3V3 が 3.3V 前後であることをテスターで確かめる

**成功**: 電流が 0.3A に届かず、+3V3 が 3.2〜3.4V。
**だめなとき**: すぐ電源を切る。ショート・部品の向き(ダイオード・IC の 1 番ピン)を見る。

## 2. ステップ 0: 書き込み

1. 電源を入れたまま、STLINK-V3MODS を J7 につなぐ
2. STM32CubeProgrammer で「ST-LINK」を選び「Connect」。**Mode は「Under reset」**
3. 「Erasing & Programming」の画面で、`KOGUMA-Mk4-bootloader.hex` を選んで「Start Programming」(**「Full chip erase」は入れない**)
4. 続けて `KOGUMA-Mk4.hex` を同じように書く(.hex の中に番地 0x08010000 が入っているので、番地は打たなくてよい)
5. 「Disconnect」して、SW1 で電源を入れ直す

**成功**: 「ロード中」(7 個の LED が 1 個ずつ点いていく)が出る。ビューアの「有線で接続」で STLINK のポートを開くと、電源を入れ直したときに次のように出る(数字は機体ごとに違う):

```
KOGUMA-Mk4 boot (SYSCLK 240000000 Hz)
Encoder L OK (angle 1234567)
Encoder R OK (angle 765432)
IMU OK (LSM6DSR)
Current zero L 2048 R 2047 (2048 = 1.65V)
Battery 12.00 V
@link?
#STATUS state=idle batt=12.00 maze=16x16 explored=0 log=0 fs=none mode=0.0 link=0
```

この出力を `logs/` に残す(mouse.py の `listen --save boot` を走らせてから電源を入れ直す)。

| 出たもの | 見る所 |
|---|---|
| 何も出ない | STLINK でつながるか(つながらなければ下の「応答しないとき」)。ビューアのポートが正しいか。速さは 1Mbaud(1000000。ビューア・mouse.py は初めからこの速さで開く)。それでも出なければ、STLINK の仮想 COM ポートが 1Mbaud を使えていないかもしれないので、出力を Claude へ |
| `#BOOT ready` が出て、LED 0(D114)が速く点滅 | ブートローダが走るプログラムを見つけられない。4. の書き込みをやり直す |
| SYSCLK が 240000000 でない | HSE(Y1 の 10MHz)が発振していない。Y1 のはんだ |
| `Encoder L NG (status …)` | MT6835 の SPI2 の配線・電源、磁石との距離 |
| `IMU NG: WHO_AM_I=0x00`(か 0xFF) | LSM6DSR の SPI1 の配線・電源 |
| Current zero が 2048 から 100 以上ずれる | INA241 の基準の電圧(1.65V)・配線 |
| Battery が電源装置の値と 0.2V 以上違う | 電池の電圧を分ける抵抗。値は `drv/current.c` |
| `Battery low` で止まる | 電圧が 11.1V より低い。電源装置を 12.0V に |
| `Watchdog reset happened` が出て、くり返し起動する | 20kHz・4kHz の処理が止まっている。ステップ 2 の前に Claude へ |

**応答しないとき**(書いたあと STLINK でつながらない): `docs/firmware_memory.md` の 6 章。TP4(BOOT0)を 3.3V(J7 の 1 番)につないだまま電源を入れ、STLINK でつないで全部消す。消したら TP4 を外し、ブートローダから書き直す。

**TP4 の復旧を一度試しておく**(`docs/software.md` の 13 章。困ってから初めてやるより安心): 上の「応答しないとき」の手順で全部消し、ブートローダとプログラムを書き直して、同じ表示が出ることを確かめる。

ここから先は、電源装置のかわりにリポを使ってよい(電源装置のまま進めるなら、上限を 2A に上げる)。

## 3. ステップ 1: LED・ブザー

1. 電源を入れる

**成功**: 「ロード中」(7 個の LED が 1 個ずつ点いていく)が出る。左タイヤを前に回すとモードの LED が変わる。モード・No. を選んで SW2 を押すと「ピッ」(2000Hz)と鳴る。
**だめなとき**: 点かない LED は、その LED の向きとはんだ。音が出なければ、ブザーの向きと `drv/buzzer.c`。

## 4. ステップ 2〜4: 割り込み・エンコーダ・IMU・電流の 0A(モード5 No.7)

**モーターは回らない**。机の上に置いたまま、ケーブルをつないでおく。

1. ビューアの接続を切り、mouse.py で保存を始める: `python tools/mouse.py --port COM5 listen --seconds 120 --save bringup`
2. モード5 No.7 を選んで SW2 を押す(スタート待ちはなく、すぐ始まる)
3. 1 秒ごとに次の 4 行が出る。下の表のとおりに機体を動かして、値を見る
4. 終わったら SW2 を押す

```
CHECK tick20k=20000 busy20k_us=12 tick4k=4000 busy4k_us=60 period4k_us=249-251
ENC L_rev=0.000 R_rev=0.000 L_angle=1234567 R_angle=765432 L_err=0 R_err=0 status=0
IMU gyro_dps=0.012 angle_deg=0.05 ax_mps2=0.02 ay_mps2=-0.01 err=0
CUR L_mA=3.2 R_mA=-1.5 L_raw=2049 R_raw=2047 batt_V=12.31
```

| 行 | すること | 成功 | だめなとき(直す所) |
|---|---|---|---|
| CHECK | 置いたまま | `tick20k` が 20000、`tick4k` が 4000(±1)。`period4k_us` が 249〜251。`busy20k_us` が 30 より小さい、`busy4k_us` が 200 より小さい | 回数が足りない・`busy` が大きいときは、処理が間に合っていない。出力を Claude へ |
| ENC | 机の上で、機体を手で **前に** 約 75mm(タイヤ 1 回転)押す | `L_rev`・`R_rev` が両方 **+1.0 くらい増える**。`L_err`・`R_err` は 0 のまま | 減るほうは `App/drv/encoder.c` の `ENCODER_LEFT_SIGN`・`ENCODER_RIGHT_SIGN` の符号を逆にする。エラーが増えるなら SPI2 の配線 |
| IMU(角速度) | 置いたまま 10 秒 | `gyro_dps` が ±0.2 の中。`angle_deg` が 10 秒で 1° も動かない。`err` は 0 | ゆれが大きいなら、置き台がゆれていないか。続くなら Claude へ |
| IMU(向き) | 上から見て **左回り(反時計回り)に 90°** 回す | `angle_deg` が **+90 くらい** になる | −90 なら `App/drv/imu.c` の `GYRO_Z_SIGN` を逆に。80 や 100 のように大きさが違うときは、出力を Claude へ |
| IMU(加速度) | 機体の **前を上にして** 立てる(お尻を机に付ける) | `ay_mps2` が **+9.8 くらい** | −9.8 なら `App/ctrl/odometry.c` の `FORWARD_ACCEL_SIGN` を逆に |
| IMU(加速度) | 機体の **左を上にして** 立てる | `ax_mps2` が ±9.8 くらい(符号を書きとめる。今は使っていない) | — |
| CUR | 置いたまま | `L_mA`・`R_mA` が ±50 の中。`batt_V` がテスターの値と 0.1V くらいで合う | 0A の値がずれるなら INA241 のまわり |

**CHECK の `period4k_us` が `4294967295-0`** と出るときは、4kHz の処理が 1 回も来ていない(TIM6 の割り込み)。Claude へ。

符号を直したら、ビルドし直して書き込み、この 4. をもう一度やる。**ENC の符号が合うまで 5. に進まない**(合っていないと、モーターの向きを正しく決められない)。

## 5. ステップ 5: モーターの向き(モード4 No.15)

**タイヤを浮かせる**(機体を台にのせる)。モーターは 0.5V・1.0V・1.5V・2.0V で約 0.8 秒ずつ回って止まる(約 4 秒)。

1. `python tools/mouse.py --port COM5 listen --seconds 60 --save motor_id` を走らせておく
2. モード4 No.15 を選んで SW2 → 前センサに手をかざして離す → 1 秒後に回り始める
3. 次のような行が 4 本出る:

```
MOTOR_ID,voltage_V,i_L_mA,i_R_mA,v_L_mm_s,v_R_mm_s (battery 12.30 V)
MOTOR_ID,0.50,60.0,58.0,600.0,610.0
...
```

| 左(`i_L_mA` と `v_L_mm_s`)・右も同じ | すること |
|---|---|
| 速さも電流も **+**(電圧を上げると速くなる) | 成功 |
| 速さも電流も **−** | `App/config/robot_params.h` の `MOTOR_LEFT_SIGN`(右は `MOTOR_RIGHT_SIGN`)の符号を逆にする |
| **速さと電流の符号がちがう** | 電流を測る向きが逆(回路図どおりなら起きない。基板の配線が違う)。**このまま 7. 以降に進まない**(電流の制御が、電流が増える向きに働いて止まらない)。`App/drv/current.c` の `CURRENT_SENSE_LEFT_SIGN`(右は `CURRENT_SENSE_RIGHT_SIGN`)を −1 にして、もう一度この 5. をやる。出力は Claude にも渡す |
| 速さが 0 のまま | モーター・MP6551 の配線。`#STATUS` の `fs=motor_fault` なら MP6551 の異常 |

速さは、計算では 0.5V で約 650mm/s、2.0V で約 2700mm/s(摩擦の分だけ遅くなる)。
直したら書き込み直して、もう一度この 5. をやる。**4 本とも速さ・電流が + になってから** 次へ。
このファイルは、モーターの抵抗 R と逆起電力の定数 Ke を決めるのにも使う(Claude が計算する)。

巻線の抵抗だけを測るとき: タイヤを手で押さえて止めたまま、同じモード4 No.15(速さが 0 になる。押さえる力が足りないと回る)。

## 6. エンコーダの校正(モード6 No.5)

5. が終わってから(モーターの向きが逆だと、速さを合わせられずに電圧が上限まで上がる)。**タイヤを浮かせる**。

1. `python tools/mouse.py --port COM5 listen --seconds 60 --save encoder_cal` を走らせておく
2. モード6 No.5 を選んで SW2 → 手をかざして離す
3. 左右のタイヤが 2 秒で速さをそろえ、そのあと 15 秒回る

**成功**: `ENCODER_CAL result L OK R OK` → `ENCODER_CAL done. Turn the power off and on` が出て、「うまくいった」(7 個が 1 秒点く)。**7 秒待ってから** 電源を入れ直す(MT6835 の決まり)。
**だめなとき**: `FAILED` なら、`ENCODER_CAL speed L … R … mm/s` が 377 くらいにそろっているかを見る。そろっていなければタイヤ・ギアの引っかかり。もう一度やっても FAILED なら、出力を Claude へ。

校正したあと、4. の ENC をもう一度やって、エラーが 0 のままかを確かめる。

## 7. ステップ 5a: 電流の制御(モード4 No.14)

**タイヤを浮かせる**。左右に 500mA を 0.2 秒入れる。

1. ビューアで「保存先フォルダ」を `logs/` にして、有線で接続しておく
2. モード4 No.14 を選んで SW2 → 手をかざして離す
3. 終わったらモード7 No.1(ログ出力)を選んで SW2 → 手をかざして離す。ログがビューアに届き、`logs/…_log_current.txt` に保存される

**成功**: ビューアの電流のグラフで、測った電流が目標(500mA)に 1ms 前後で追いつき、行き過ぎ(オーバーシュート)が小さい。
**だめなとき**: 追いつくのが遅い・ゆれるときは、`App/ctrl/current_ctrl.c` の `CURRENT_KP`・`CURRENT_KI` を Claude と決める(ログを渡す)。

## 8. ステップ 6: 壁センサ

1. モード5 No.1(センサ値の表示)を選んで SW2。0.2 秒ごとに `FL = … // L = … // R = … //FR = …` が出る。スイッチで終わる
2. 手や壁の板を各センサの前に近づけて、そのセンサの値が大きくなること、壁の表示 LED(D110〜D113)が点くことを確かめる

**成功**: 4 つとも、近づけると値が大きくなる。何もないときは小さい値(0 に近い)。
**だめなとき**: 変わらないセンサは、発光(LED)と受光(フォトトランジスタ)の向き・はんだ。
オシロがあれば、発光の LED の電流と、モーターの PWM(TIM1)の位置関係も見ておく(`docs/software.md` の 4.3。発光の順番は `App/drv/wall.c`)。

**壁までの距離の表**(`App/ctrl/wall_dist.c`。今の表は ToraNeko の値を形だけ合わせた仮のもの):

1. 迷路の区画に機体を置き、壁までの距離をものさしで決める(横: 機体の中心線から横の壁の表面まで。前: タイヤの軸から前の壁の表面まで)
2. モード5 No.3(壁までの距離の表示)を選んで SW2(すぐ始まる)
3. 距離ごとに `python tools/mouse.py --port COM5 listen --seconds 5 --save wall_R_64mm` のように、**名前にセンサと距離を入れて** 5 秒ずつ保存する(機体を動かしてから次の距離へ)
4. 横は 40〜130mm、前は 30〜250mm くらいを 10mm ごと。区画のまん中は横・前とも 84mm
5. 終わったら `python tools/wall_table.py` を走らせる。センサごとに、距離・平均・行の数の表と、`App/ctrl/wall_dist.c` にそのまま貼れる 3 行(`#define …_POINT_COUNT`・`…_MM`・`…_VALUE`)が出る
6. `[注意] … の値が … より大きい` と出たら、その距離を測り直す(値は遠くなるほど小さくないと、表に使えない)。出なければ、3 行を `wall_dist.c` の同じ名前の所と入れ替える(Claude に頼んでもよい)
7. モード5 No.3 で、ものさしの距離と `CAL,…` の後ろの 4 つ(距離 [mm])が合うことを確かめる

## 9. ステップ 7: 速度・角度の制御(床の上で初めて走る)

ここから機体が床の上で動く。広い所で、すぐ持ち上げられるようにしておく。止まらないときは SW1 で電源を切る。

1. **直進**: 迷路のスタート区画に、お尻を後ろの壁に付けて置く。モード6 No.1(574mm を 200mm/s)を選んで SW2 → 手をかざして離す
2. **その場 180° 旋回**: 区画のまん中に置き、モード2 No.3
3. それぞれのあとに、モード7 No.1 でログを出す(ビューアが `logs/` に保存する)

**成功**: まっすぐ 4 区画目のまん中で止まる。旋回で 180° 回って止まる。フェイルセーフ(7 個の点滅)にならない。
**だめなとき**: 走り出してすぐ止まる(7 個の点滅)なら、`#STATUS` の `fs=` を見る(下の「フェイルセーフのわけ」)。ゆれる・ずれるときはログを Claude に渡して、`App/config/ctrl_gains.h` を合わせる。

続けて(同じくログを残す):

| すること | モード | 決める値 |
|---|---|---|
| タイヤの直径 | 6 No.6(16 区画 2734mm) | `robot_params.h` の `TIRE_DIAMETER_MM` |
| 壁に沿って直進 | 6 No.2 | 壁の制御の係数 |
| 感度の倍率・壁制御の目標 | 7 No.2・No.3(区画の境目・まん中に置く) | Flash に保存される |
| 吸引 | 6 No.3(机の上)・No.4(はかりの上に浮かせる) | 吸引の強さ |

## 10. ステップ 8・9: 探索

1. 小さい迷路(4 × 4 など)を組み、ゴールをモード7 No.14 で入れる(No.0 から右タイヤを 2 段戻すと No.14)
2. モード0 No.2(片道)→ うまくいったら No.1(往復)
3. 走り終わったらモード7 No.1 で迷路・探索の判断・ログを出す
4. 電源を入れ直して、モード7 No.15(迷路呼び出し。No.0 から右タイヤを 1 段戻す)で迷路が戻ることを確かめる

**成功**: ゴールに着いて戻ってくる。電源を入れ直しても迷路が残っている。
**だめなとき**: 壁の見まちがいは、探索の判断のログ(`logs/…_explore.txt`)を Claude に渡す。

## 11. ステップ 10: コマンドと値の保存

STLINK の仮想 COM の送る側の線を **TP1** につなぐ(ダイオード D100 を通るので、つないだままでよい)。

1. `python tools/mouse.py --port COM5 status` → `#STATUS …` が返る
2. `python tools/mouse.py --port COM5 send "get params" --seconds 3` → 値の一覧が出る
3. `send "set buzzer.mute 1"` → `#OK set buzzer.mute`、`send "save"` → `#OK save`
4. 電源を入れ直して、`get params` で `buzzer.mute` が 1 のまま。確かめたら `set buzzer.mute 0` → `save` で戻す

## 12. ステップ 11・13: 無線(BLE)と無線の書き込み

1. HY0020 は中が空で届くので、最初に `docs/ble.md` の 6.6 の手順で書き込む(`software/ble/README.md`)
2. ビューアの「無線で接続」で `KOGUMA-MK4` を選ぶ。状態の LED 0(D114)が点灯になれば、つながっている(待っているときはゆっくり点滅)
3. `python tools/mouse.py status`(`--ble` が初めの値)→ `#STATUS … link=1`
4. 無線の書き込み: Release でビルドして `python tools/mouse.py fw KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin`(ビューアの「書き込み」でもよい)。書き終わると機体が起動し直し、`#STATUS` が返る

## 13. ステップ 12: ターンの調整

探索のターン(モード2)、最短走行のターン(モード3)を、PC から値を変えてくり返す(`software/main-controller/README.md` のモード一覧の 2・3)。

```bash
python tools/tune.py --port COM5 big90         ← 大回り 90° を、ずれが 1mm より小さくなるまでくり返す(6 回まで)
python tools/tune.py --port COM5 big90 --save  ← 合ったら set と save で機体に残す
python tools/mouse.py run turn_test 1 turn.big90.post_mm=2.5   ← 1 回だけ、値を決めて走らせる
```

**まず `fit` で全部のターンの値を出すとよい**(大回り 90° と 180° を 2 回ずつ、合わせて 4 回走らせるだけで、7 つのターンの値が出る):

```bash
python tools/tune.py --port COM5 fit --save        ← 2 本から滑りの係数を決め、7 つのターンの値を機体に残す
python tools/tune.py --port COM5 fit --all-sets    ← 組 1〜6 の全部を計算する(config/turn_params.h に貼る #define の行も出す)
```

「合わない分」が 1.5mm より大きいと `[注意]` が出る(滑りの式がこの機体に合っていない)。そのときは計算した値を使わずに、下のように 1 つずつ合わせる。
`fit` のあとも、測れるターン(big90・big180・out45・out135)は `tune.py <ターン>` で 1 回ずつ確かめる。

`tune.py` は 1 回ごとに「機体を置いて、前センサに手をかざして離す」と出すので、そのとおりに置き直す。合わせられるのは
`big90`・`big180`・`out45`・`out135`(斜めの上で止まる `in45`・`in135`・`v90` は、モード3 で走らせてログで見る)。

走り終わると届くログと、出口のずれ(`#BEGIN TURN_EXIT`。`logs/…_turn_exit.txt`)が `logs/` に保存される。
大回り 90°・180°、斜め出 45°・135°(No.1・2・5・6)は、**止まる区画の左・右・前に壁を置く**(どこで止まるかは `App/sys/turn_test.c` の「置き方」)。
`front_gap_mm` が + なら手前で止まっている(後距離を足す)、`left_shift_mm`・`wall_angle_deg` は横と向きのずれ(`docs/log.md` の 5.1)。
これらとログを Claude に渡して、次に試す値を決める。

## 困ったとき

### フェイルセーフのわけ(`#STATUS` の `fs=`)

7 個の LED が点滅して止まったら、SW2 を押すと解除される(PC から `clear` でもよい)。わけは `status` で見る。

| `fs=` | わけ | まず見る所 |
|---|---|---|
| `control` | 位置・角度のずれが大きい、速さがおかしい | ぶつかった・持ち上げた。くり返すなら `ctrl_gains.h`、ENC・IMU の符号(4.) |
| `overcurrent` | 電流が 6A を 1ms 超えた | モーターの向き(5.)、電流の制御(7.) |
| `motor_fault` | MP6551 が異常を知らせた | モーターの配線・ショート |
| `encoder` | エンコーダの読み取りのエラーが 10ms 続いた | SPI2 の配線(4. の `L_err`・`R_err`) |
| `imu` | IMU の読み取りのエラーが続いた | SPI1 の配線(4. の `err`) |
| `stall` | 4kHz の処理が止まった | 出力を Claude へ |
| `stop` | PC から `stop` を送った | — |

### そのほか

| 起きたこと | 見る所 |
|---|---|
| モードを選ぶとき、タイヤを前に回すと数が下がる | エンコーダの符号(4. の ENC) |
| 電源を入れてすぐ、角の 4 個の LED(D96・D95・D94・D93)が点滅し続ける | 電池が少ない(11.1V より低い。シリアルに `Battery low`)。充電する |
| 有線で書き込めない・応答しない | `software/viewer/README.md` の「書き込みがうまくいかないとき」、上の「応答しないとき」 |

## まとめ: ステップごとに直す所

| 確かめること | ステップ | 直す所 |
|---|---|---|
| エンコーダの向き | 4 | `App/drv/encoder.c` の `ENCODER_LEFT_SIGN`・`ENCODER_RIGHT_SIGN` |
| ジャイロの向き | 4 | `App/drv/imu.c` の `GYRO_Z_SIGN` |
| 前後の加速度の向き | 4 | `App/ctrl/odometry.c` の `FORWARD_ACCEL_SIGN` |
| モーターの向き | 5 | `App/config/robot_params.h` の `MOTOR_LEFT_SIGN`・`MOTOR_RIGHT_SIGN` |
| 電流を測る向き(速さと電流の符号が食い違ったときだけ) | 5 | `App/drv/current.c` の `CURRENT_SENSE_LEFT_SIGN`・`CURRENT_SENSE_RIGHT_SIGN` |
| モーターの R・Ke | 5 | `robot_params.h` の `MOTOR_RESISTANCE_OHM`・`MOTOR_KE_V_PER_RAD_S`・`MOTOR_KT_NM_PER_A` |
| 電流の制御 | 7 | `App/ctrl/current_ctrl.c` の `CURRENT_KP`・`CURRENT_KI` |
| 壁までの距離の表 | 8 | `App/ctrl/wall_dist.c` |
| 速度・角度の制御 | 9 | `App/config/ctrl_gains.h` |
| タイヤの直径 | 9 | `robot_params.h` の `TIRE_DIAMETER_MM` |
