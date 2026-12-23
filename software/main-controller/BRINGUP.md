# 基板が届いた日の立ち上げの手順(2026-11-29)

**はじめに、[はんだ付けの手順](../../docs/assembly.md)をやります**(部品の向きの図つき。この手順は、その 4 段目から始まります)。

KOGUMA MK4 のメイン基板(t24)のはんだ付けができたら、上から順に進めます。**1 つうまくいかなかったら、先へ進まないでください。**
その手順の「だめなとき」を見るか、出てきた文字をそのまま Claude に見せてください。

- コマンドは、どれも `software/main-controller` のフォルダで打ちます(Windows のターミナル・PowerShell)
- `COM5` は、STLINK の仮想 COM ポートの番号に読み替えます(デバイスマネージャーの「ポート (COM と LPT)」の「STMicroelectronics STLink Virtual COM Port」)
- シリアルの画面は、ビューア(`../viewer/viewer.html` を Chrome で開いて「有線で接続」)か、`python tools/mouse.py --port COM5 listen --seconds 30` で見ます。どちらも 1Mbaud(1000000bps。2026-11-30 に 115200 から上げた)です
- 出てきたもの(シリアルの文字・ログ)は `logs/` に残します。値を決めるときに使います
  - `#BEGIN 〜 #END` のかたまり(走行ログ・センサ値の記録など)は、ビューア(「保存先フォルダ」)も `mouse.py` も自動で保存する
  - それ以外の行(起動の行・`#STATS`・モーターの同定の表など)は、ビューアの「ぜんぶ保存」か、`python tools/mouse.py --port COM5 listen --seconds 60 --save`(届いた行を全部 `logs/日時_listen.txt` に残す)で残す

## 0. 用意するもの

PC に入れるもの(VS Code・ビルドの道具・Python・ビューア。STM32CubeProgrammer はなくてもよい)の入れ方と確かめ方は [SETUP_PC.md](SETUP_PC.md) にまとめた。先にそちらを済ませる。

| もの | 使う所 |
|---|---|
| 電流の上限を決められる電源装置(12V・1A 以上) | 2 章〜 9 章。初めは電池を使わない(ショートしていても壊れないように)。電池は 10 章から |
| テスター | 1・2 章 |
| STLINK-V3MODS と、ToraNeko と同じケーブル(J7) | 3 章の書き込み、シリアル(仮想 COM ポート) |
| TP1 につなぐ線 | PC から機体へコマンドを送るとき(`docs/ble.md` の 6.4。J7 だけでは機体の受ける線(UART_RX)がつながらない) |
| Raspberry Pi Pico(debugprobe を入れたもの) | 9 章の HY0020 の書き込み(`docs/ble.md` の 6.6) |
| タイヤを浮かせる台 | 7〜8 章 |
| PC: VS Code と STM32Cube の拡張(STM32CubeProgrammer はなくてもよい)、Python(`pip install pyserial bleak`)、ビルドの道具(`KOGUMA-Mk4/` で `cmake --preset Release && cmake --build --preset Release` が通ること) | 3・4 章 |

モーター・ファンは、7 章まではつながなくてかまいません(つないであってもよいが、回るのは 8 章から)。

## 1. 電源を入れる前(テスター)

1. テスターを抵抗のレンジにし、**VBAT と PGND の間**を測る。**0Ω 近く(数 Ω 以下)ならショート**なので、電源を入れない
2. 同じく **3.3V と GND の間**を測る(3.3V はどこのパッドでもよい。例: J7 の 1 番と 5 番)。0Ω 近くならショート
3. 手ではんだ付けした LXDC55(3.3V の DC-DC)の足が、となりとつながっていないかをルーペで見る

**成功のしるし**: どちらも数 kΩ 以上(コンデンサが充電されて、だんだん大きくなるのもよい)。

## 2. 初めて電源を入れる(電源装置)

1. 電源装置を **12.0V、電流の上限 100mA** にする
2. 電源装置の + を電池の + のパッド、− を電池の − のパッドにつなぐ。電源スイッチ(SW1)を入れる
3. 電源装置の電流を見る。テスターで 3.3V(J7 の 1 番と 5 番の間)を測る

**成功のしるし**
- 電流は数十 mA まで(Flash がまだ空なので、MCU は何もしていない)
- 3.3V は 3.2〜3.4V
- 電源の LED(D2)が点く

**だめなとき**
- 電流が 100mA に張り付いて、電圧が下がる → すぐ切る。ショートか、部品の向きの間違い(電源装置の上限のおかげで、まだ壊れていないはず)
- 3.3V が出ない → LXDC55 のはんだ、電源スイッチの MOSFET のまわりを見る

## 3. ブートローダを書く(STLINK、最初の 1 回だけ)

1. ブートローダを作る: `software/bootloader` で `cmake --preset Release && cmake --build --preset Release`
2. STLINK を J7 につなぎ、機体の電源を入れる(電源装置のまま。上限は 100mA でよい)
3. 書く(どれか 1 つ。STM32CubeProgrammer は入れなくてよい。SETUP_PC.md の 3 章):
   - VS Code で `software/bootloader/` を開き、F5(実行)
   - `software/bootloader/` で `STM32_Programmer_CLI -c port=SWD -w build/Release/KOGUMA-Mk4-bootloader.hex -v -rst`
   - STM32CubeProgrammer を入れてあるなら: 右上で **ST-LINK** → **Connect** → 左の **Erasing & programming** → **File path** に `software/bootloader/build/Release/KOGUMA-Mk4-bootloader.hex` → **Start Programming** → **Disconnect**
4. 書けたと出たら(「File download complete」など)、機体の電源を入れ直す
5. シリアルの画面を開く(COM5、1000000)

**成功のしるし**
- 状態の LED 0(D114、前の LED の左)が速く点滅する(走るプログラムがまだないので、ブートローダが書き込みを待っている)
- シリアルに `#BOOT ready` が出る(10 秒ごとに出る)

**だめなとき**
- Connect できない → 線を確かめる(J7 は 1 3.3V、2 UART_TX、3 NRST、4 SWCLK、5 GND、6 SWDIO)。それでもだめなら、**TP4 を 3.3V につないだまま電源を入れて** Connect する(BOOT0 を H にして、Flash のプログラムを動かさない。`docs/pinmap.md`)
- `#BOOT ready` が出ない → COM の番号、1000000(1Mbaud)になっているか。ブートローダの送る線は PB6 → J7 の 2 番
- 線も速さも合っているのに文字が化ける・出ない → STLINK の仮想 COM ポートが 1Mbaud を使えていないかもしれない。出た文字を Claude に見せる(速さは、機体の `App/drv/uart.c`・ブートローダの `App/boot_uart.c`・HY0020・PC の道具の 4 か所で決めている。`App/drv/uart.c` の「速さ」)

## 4. 走るプログラムを書く(PC から UART で)

1. 走るプログラムを作る: `KOGUMA-Mk4/` で `cmake --preset Release && cmake --build --preset Release`
2. TP1 に線をつなぐ(PC から機体へ送る線)
3. `python tools/fw.py KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin --port COM5`

**成功のしるし**: 0〜100% → 「書けました」。そのあと `python tools/mouse.py --port COM5 status` で `#STATUS state=idle …` の行が返ってくる。
(2 回目からは、0% の前に「ブートローダに入りました」も出る。最初の 1 回は、ブートローダがもう待っているので出ない)

**だめなとき**
- 「返事がない。有線では @flash が使えないので…」
  - 最初の 1 回(走るプログラムがまだないとき): ブートローダは時間の切れ目なく待っているので、返事がないのは線のせい。下の TP1 の線を確かめる
  - 書いたプログラムが動かないとき: 電源を入れ直しても、ブートローダは「走るプログラムが正しい」と見て、すぐそちらへ移る(待たない)。走るプログラムが `fw begin` に返事をしなければ、有線では入れないので、下の STLINK で書く(無線なら `fw.py --ble` が `@flash` でブートローダに入れる)
- 「送り直しても返事がない」→ TP1 の線(PC → 機体)を確かめる。`#BOOT ready` が見えていれば、機体 → PC の線はよい
- STLINK で直接書いてもよい: `STM32_Programmer_CLI -c port=SWD -w KOGUMA-Mk4/build/Release/KOGUMA-Mk4.hex -v -rst`(または CubeProgrammer)で書く(番地は 0x08010000 から。**「Full chip erase」は押さない**。押すとブートローダも消えるので、3 章をやり直す)

## 5. 起動の表示を見る

電源を入れ直すと、シリアルに次の行が出ます。1 行ずつ確かめます。

| 行 | よい値 | だめなとき |
|---|---|---|
| `KOGUMA-Mk4 boot (SYSCLK 240000000 Hz)` | 240000000 | 違う数なら、時計(HSE 10MHz の水晶 Y1)が動いていない。`Core/Src/main.c` の SystemClock_Config |
| `Watchdog reset happened before this boot` | **出ないこと** | 出たら、20kHz・4kHz の処理が止まってリセットされた。6 章の `stats` を見る |
| `Encoder L OK (angle …, warning …)`・`Encoder R OK (…)` | どちらも OK。`warning 1` は「磁界が弱い・強い」の印で、OK なら先へ進んでよい(7 章の 1 で見る) | `NG` なら、うしろの数を見る。`crc_ok 0`: エンコーダ基板のはんだ・J5・J6 の線・SPI1。`error 1`: 磁界が弱すぎるか SPI の誤り(次の行の `ERRFL`。`0x0002` なら磁界が半分より弱い)。左右とも `crc_ok 0` で線が正しければ、CRC の計算(実機でまだ確かめていない)を疑うので、行を Claude に見せる |
| `IMU OK (LSM6DSR)` | OK | `IMU NG: WHO_AM_I=0x..` なら、IMU のはんだ・SPI2 の線 |
| `Current zero L … R … (2048 = 1.65V)` | どちらも 1950〜2150 くらい | 大きく外れたら、INA241A3 のまわり(REF が電源の半分か) |
| `Battery 12.00 V` | 電源装置の電圧と ±0.2V | 違えば、分圧の抵抗(47k・10k)か `drv/current.c` の倍率 |
| `#STATUS state=idle batt=…` | 出ること | — |

あわせて: 7 個の LED が「ロード中」の合図をする(1 個ずつ順に点いて、全部点いたら消える。約 1 秒。起動のときは、ブザーは鳴らない)。

## 6. 20kHz・4kHz の処理が回っているか(`stats`)

1. `python tools/mouse.py --port COM5 send stats` を 2 回、1 秒くらいあけて打つ(数は「前に stats を送ってから」の分)
2. 2 回目の行を見る

```
#STATS n20k=20123 n4k=4024 busy20k_us=6 busy4k_us=70 period4k_us=249..251 encL=… encR=… encErrL=0 encErrR=0 imuErr=0 gyro_deg=0.03 iL_mA=… iR_mA=… batt=12.00 rxErr=0 rxDrop=0 txDrop=0
```

| 項目 | よい値 |
|---|---|
| `n20k`・`n4k` | あけた秒数 × 20000・× 4000(1 秒なら 20000・4000 くらい) |
| `busy20k_us` | 25 より小さい(20kHz の処理は 50µs ごと) |
| `busy4k_us` | 200 より小さい(4kHz の処理は 250µs ごと) |
| `period4k_us` | 249〜251 くらい |
| `encErrL`・`encErrR`・`imuErr` | 0(増えない) |
| `rxErr`・`rxDrop`・`txDrop` | 0 |

**だめなとき**:
- 20kHz・4kHz の処理のどちらかが止まると、ウォッチドッグ(約 50ms)でリセットされるので、`stats` は返ってこない。かわりに、5 章の起動の行が何度もくり返し出て、`Watchdog reset happened before this boot` も出る
  - 20kHz の処理: TIM1・ADC2(`Core/Src/tim.c`・`adc.c`)。4kHz の処理: TIM6 の割り込み(`sys/scheduler.c`)
  - `python tools/mouse.py --port COM5 listen --seconds 10 --save` で、くり返す行を残して Claude に見せてください
- 数が合わないとき(`n20k`・`n4k` が少ない、`busy`・`period` が大きい)も、結果の行を Claude に見せてください

## 7. 向きを合わせる(手で動かす。タイヤは浮かせる)

向き(1・2)がまちがっていたら、`#define` の 1 と −1 を入れ替えて、4 章で書き直します。倍率(3)は `set` で入れます。

1. **エンコーダ**: `stats` を打つ → 左右のタイヤを**前に進む向き**に手で 1 回転ずつ回す → もう一度 `stats`
   - よい: `encL`・`encR` がどちらも**増える**(1 回転で約 65536)。`encErrL`・`encErrR` は 0 のまま
   - 減ったら: `App/drv/encoder.c` の `ENCODER_LEFT_SIGN`・`ENCODER_RIGHT_SIGN`
   - あわせて、モードを選ぶ(左タイヤでモード、右タイヤで No.)ときに、LED の数が回した向きに増えるか
   - **磁石の磁界を見る**: モード6 No.5(スイッチで決定 → 手をかざして離す)。0.5 秒ごとに 10 秒、`ENCODER_CHECK L agc … mag … errfl … | R …` が出る。タイヤは手でゆっくり回してよい
     - よい: `ENCODER_CHECK result OK`(`agc` が 0 でも 255 でもなく、`errfl` に `0x0002` が立たない)
     - `agc 255` だけで、`errfl` に `0x0002` がなく、`errors` も増えないとき: 磁界は弱いが角度は読めている。ToraNeko も同じ磁石でいつもこうだった(`docs/spec.md` の「エンコーダの磁石の磁界」)。先へ進んでよいが、出た行は `logs/` に残す
     - `errfl 0x0002` が出る・`errors` が増えるとき: 角度を読めない回がある。**モーターを回す前に止めて**、磁石と IC のすき間を縮めるか、強い磁石に替える
2. **ジャイロ**: 機体を机の上に置いて `stats` → 上から見て**左回り(反時計回り)に 90°** 回す → `stats`
   - よい: `gyro_deg` が約 **+90** 増える。置いたまま 10 秒で 1° も動かない
   - −90 なら: `App/drv/imu.c` の `GYRO_Z_SIGN`
3. **ジャイロの倍率を測る**(大事。2026-11-29): LSM6DSR の倍率は部品ごとに ±1% ばらつく。1% ずれると、迷路のシミュレーションでは最短走行の約 3 割が柱に当たった(0.2% でも少し当たる)。0.1% より正しく合わせる
   1. `python tools/mouse.py --port COM5 send "set imu.gyro_scale 1"` → `send save`(測るあいだは直さない。次で電源を入れ直すので、`save` までしておく。しないと、前に保存した値に戻る)
   2. 机の上に、まっすぐな板か定規を置く。機体の後ろ(または横)をぴったり当てて置き、電源を入れて 2 秒待つ(ジャイロのゼロ点を測る)
   3. `stats` → `gyro_deg` を書き留める(A)
   4. 機体を机に置いたまま、上から見て**左回りに 10 回転**させる(手で、ゆっくり。速さは何でもよい)。もう一度、同じ板にぴったり当てる
   5. `stats` → `gyro_deg`(B)。倍率 = 3600 ÷ (B − A)。例: B − A が 3618 なら 3600 ÷ 3618 = 0.9950
   6. `set imu.gyro_scale 0.9950` → `save`。もう一度 2〜5 をして、B − A が 3600 ± 4(0.1%)に入ればよい
   7. 右回りでも同じくらいになるかを見る(B − A が −3600 ± 4)
4. **壁センサ**(**発光は目に見えないレーザー。電源が入っているあいだは、正面からのぞかない**。光っているかはスマホのカメラの画面で見る): モード5 No.1(センサ値の表示。決定するとすぐ始まる)。シリアルに `FL = … // L = … // R = … //FR = …` が出続ける
   - 何もないところでは小さい値。手や白い紙を、それぞれのセンサの前 5cm くらいに近づけると、その値だけが大きくなる
   - **左の壁を見るセンサ(L)は機体の右側にあって左前を見る**(左右で交差している。`docs/vehicle.md`)。紙を当てる向きに注意
   - 決めたらスイッチで止める

## 8. モーターを回す(タイヤは浮かせる)

1. 電源装置の電流の上限を **1A** にする。モーターをつなぐ
2. **モーターの同定**: モード4 No.15(タイヤを浮かせて、スイッチで決定 → 手をかざして離す)
   - シリアルに `MOTOR_ID,voltage_V,i_L_mA,i_R_mA,v_L_mm_s,v_R_mm_s` の表が出る(0.5〜2.0V を段ごとに)
   - よい: 電圧が + のとき、**どちらのタイヤも前に進む向きに回り**、`v_L`・`v_R` が + になる。電圧に比べて速さがだいたい比例する
   - 後ろに回ったら: `App/config/robot_params.h` の `MOTOR_LEFT_SIGN`・`MOTOR_RIGHT_SIGN`
   - **`i_L`(`i_R`)と `v_L`(`v_R`)の符号が食い違ったら、ここで止める**(電流を測る向きが逆。このまま 3 の電流の制御を使うと、電流が増える向きに働いて止まらない)。
     回路図どおりなら起きない(2026-11-30 に `motor.kicad_sch` と MP6551・INA241 のデータシートで確かめた。2026-12-23 に、注文した回路図でも同じことを確かめた)。起きたら基板の配線が違うので、
     `App/drv/current.c` の `CURRENT_SENSE_LEFT_SIGN`(右は `CURRENT_SENSE_RIGHT_SIGN`)を −1 にして、この 2 をやり直す。出た表は Claude にも見せる
   - この表を `logs/` に残す(`#BEGIN 〜 #END` の形ではないので、自動では保存されない。走らせる前に別のターミナルで `python tools/mouse.py --port COM5 listen --seconds 120 --save` を動かしておくか、ビューアの「ぜんぶ保存」)→ Claude が巻線の抵抗 R と Ke を計算し、`robot_params.h` とシミュレーションのモデルを実測の値にする
3. **電流のステップの応答**: モード4 No.14 → 終わったら `python tools/mouse.py --port COM5 log`(kind=current のログ)
   - よい: 目標の 500mA に 1ms くらいで追いつき、行きすぎ・ゆれが小さい
   - ログを Claude に見せる → `CURRENT_KP`・`CURRENT_KI`(`ctrl/current_ctrl.c`)を決める

(前にあった「エンコーダの校正」は、2026-12-12 に IC を MT6835 から AS5147U に替えてなくなった。モード6 No.5 は、7 章の 1 の「磁石の磁界を見る」になった)

## 9. 無線(HY0020)

1. `docs/ble.md` の **6.6** のとおりに、Pico で HY0020 に書く(最初の 1 回だけ。BLE のプログラムは `software/ble/`)
2. 機体の電源を入れ直す → 状態の LED 0(D114)が**ゆっくり点滅**(1 秒に 1 回。PC を待っている)
3. ビューアで「無線で接続」→ `KOGUMA-MK4` を選ぶ → D114 が**点きっぱなし**になる
4. ビューアのコマンドの欄で `status` → `#STATUS … link=1` が返る
5. 無線で書き込めるかも試す: `python tools/fw.py KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin --ble`

## 10. 電池で、床の上で

1. 電池(3S)につなぎ替える。`status` の `batt=` が 11.1V より高いこと(低いと「電池が少ない」の合図)
2. **直進**: モード6 No.1(スタート区画に、お尻を後ろの壁に付けて置く。574mm を 200mm/s)→ 終わったら `python tools/mouse.py --port COM5 log`
   - よい: まっすぐ走って止まる。ログの `v` が `v_target` に付いていく
   - 止まったら、後ろの壁からお尻までをものさしで測る(走った距離)。モード7 No.1 の `RESULT` の `encoder`(エンコーダで測った距離)とくらべて、タイヤの直径(`TIRE_DIAMETER_MM`)を「今の直径 × ものさしの距離 ÷ encoder の距離」にする(574mm とくらべない。止まるときのずれで、encoder は 574mm より短くなることがあるため。`sys/adjust.c` の先頭)。長い直進(モード6 No.6、2734mm)で合わせると精しい
3. **その場 180°**: モード2 No.3 → ログ。角度が 180° で止まるか
   - 最短走行の大回り・斜めのターンは、始めるときの向きのずれ(横の壁の補正で 1〜2° 傾いていることがある)の分だけ曲がる角度を直す(2026-11-29。`ctrl/run.c` の `fast_turn()`)。ターンの調整(モード3)のログで、ターンのあとの向きが迷路の向きにそろっているかを見る
4. **壁までの距離の表を作る**(`App/ctrl/wall_dist.c` の先頭の「表の作り方」):
   1. 機体を、右の壁まで 104mm の所に置く(ほかの壁は、今の仮の表を測ったときと同じく左右の壁あり・前の壁なし。前は前の壁だけ)
   2. `python tools/mouse.py --port COM5 sensor "R 104mm"` → 機体に触らずに、前センサへ手をかざして離す。`[保存しました] logs/…_sensor_R-104mm.txt` と出れば成功
      (ビューアでもよい: 「保存先フォルダ」で `logs/` を選び、「メモ」の欄に `R 104mm` と書いてから、モード5 No.2 で測る。一覧に `[R 104mm]` が付けば成功)
   3. 距離を変えて 1〜2 をくり返す。横は 56・68・80・92・104・116・128mm くらい(まん中の 84mm をはさむ 78mm と 90mm より外にも点を取る)、前は区画の入口(174mm)より遠くまで
   4. `python tools/wall_table.py`(`logs/` の sensor のファイルを全部読む)→ 出た表の行を `wall_dist.c` の同じ名前の行と置きかえる。「注意」が出たら、その点を測り直す
   - 表を変えたら、`test/` で `make sim_maze && ./sim_maze` を走らせて、壁のしきい値(`ctrl/wall_ctrl.h` の `*_WALL_THRESHOLD`)を決め直す。`./sim_maze` と `python3 ../tools/sim_maze_sweep.py` が「しきい値の案」を出す(README の「迷路を通しで走るシミュレーション」)。Windows には、このためのコンパイラを入れていないので、表を push して Claude に頼む
   - **横の壁の補正の目標も合わせる**: モード7 No.3(区画のまん中で測って保存)。家の値のままだと、まん中からずれた所を走る(シミュレーションでは、柱に当たる数が増えた。ターンの向きの直しがないと 9 → 27、ゆれを実機に近くすると直しがあっても 0 → 9。README の表)
   - **横の壁の補正の強さを、表に合わせて直す**: 4 の `wall_table.py` が、`WALL_KP`・`WALL_KD`・`HEADING_RESET_WALL_ERROR_MAX`・`HEADING_RESET_WALL_RATE_MAX` の新しい値も出す。`config/ctrl_gains.h` の同じ名前の値を置きかえる(まん中の前後 1mm あたりの値の差が、今の仮の表の 37.5 からどれだけ変わったかで決める。1mm ずれたときに曲げる強さを、シミュレーションで走れている今の強さにそろえる。`WALL_KP` のコメント)
   - `wall_table.py` は、区画のまん中(84mm)の値も出す。家の迷路の値(`ctrl/wall_ctrl.h` の `WALL_HOME_CENTER_LEFT`・`RIGHT`。今は ToraNeko の 1460・815)の候補にする
5. **探索**: 小さい迷路(4 × 4 くらい)をゴールにして、モード0 No.1。ログと探索の判断(`get explore`)を Claude に見せる
6. **向きの基準のリセットをくらべる**: 最短走行が走れるようになったら、`set ctrl.heading_reset 1`(初め)と `0` で同じ最短走行を何回か走らせ、ターンのあとの向き・柱とのすきまをくらべる
   - シミュレーションでは、ジャイロのかたよりには効き(ぶつかった数 28 → 11)、倍率がずれていると逆に悪くなった(61 → 76)。7 章でジャイロの倍率を合わせてからくらべる
   - センサのゆれが大きいと、リセットはほとんど起きない(README の「迷路を通しで走るシミュレーション」)。ログの `wall` が 3 のところで、`s_L`・`s_R` のゆれの大きさも見る
7. **タイヤの空転の抑えを入れるか決める**(`docs/control.md` の「タイヤが空転したとき」): 初めは切ってある
   1. 切ったまま(初めのまま)で、探索と最短走行を走らせ、ログをビューアで開く
   2. 「異常の印」のグラフを見る。**32 以上の所が、空転と見なした所**
   3. よい: ふつうに走れたところでは、いつも 32 より小さい → `set ctrl.spin_guard 1` → 同じ走りで変わりがなければ `save`
   4. 滑っていないのに 32 以上になる: 入れずに、ログを Claude に見せる(ふだんのずれの上限 `SPIN_ALLOW_BASE_MM_S`・`SPIN_ALLOW_RATIO` を直す)

## 11. 最短走行のターンを合わせる(2026-11-30)

大回り・斜めのターンの前距離・後距離は、ターンの途中でタイヤが滑る分だけずれる。PC の `tools/tune.py` で合わせる。
止まったところで、機体が壁センサで出口のずれを測って返す(`#BEGIN TURN_EXIT`。`docs/log.md` の 5.1)。

**置き方**: 区画のまん中で止まるターン(大回り 90°・180°、斜め出 45°・135°)は、**止まる区画の左・右・前に壁を置く**。ほかは柱だけの広い所。
どこで止まるかは `App/sys/turn_test.c` の「置き方」(大回り 90° はスタート区画に北向きに置いて (−2, 2) で西向き、大回り 180° は (−1, 0) で南向き)。

1. **滑りの係数を決める**: 大回り 90° と 180° を 2 回ずつ(合わせて 4 回)走らせる。1 回ごとに「機体を置いて、前センサに手をかざして離す」と出るので、そのとおりにする
   - `python tools/tune.py --port COM5 fit --save`
   - よい: 「合わない分」がどれも 1.5mm より小さい。係数が機体に残り(`slip.creep`・`slip.angle`)、そのあとは機体が、どの組・どの速さのターンでも前距離・後距離を自分で直す(`App/ctrl/turn_slip.c`)
   - `[注意] 合わない分が …` と出たら、滑りの式がこの機体に合っていない。係数は残らないので、2 で 1 つずつ合わせ、出た表を Claude に見せる
   - 組 1〜6 の全部で、機体が足す分を見るとき: `python tools/tune.py --port COM5 fit --all-sets`
   - 大回り 180° の横のずれ(幅)は前距離・後距離では直せない。出てくる `BIG180_WIDTH_ADJUST_MM` の値を Claude に渡す(`test_turn --calc` で作り直す)
2. **1 つずつ確かめる**: 測れるターンを 1 回ずつ。ずれが 1mm より大きければ、くり返して合わせる(残ったずれの分だけが `turn.*` に入る)
   - `python tools/tune.py --port COM5 big90`
   - `python tools/tune.py --port COM5 out45 --save`(合ったら機体に残す)
   - 測るたびに値が行ったり来たりするときは `--gain 0.5` を付ける
   - 斜めの上で止まるターン(`in45`・`in135`・`v90`)は壁センサで測れないので、1 の係数に任せる。モード3 で走らせて、ログで見る
3. 結果は `logs/` に残る(`…_tune_fit.txt`・`…_tune_<ターン>.txt`・`…_turn_exit.txt`)

ここまで来たら、あとはモードごとの調整です(README の「実装の進め方」の表の「実機で確かめること」)。
