# STM32H562RG ピンの割り当て(MK4)

2026-10-12作成、同日モータードライバをMP6551に変え、ファンの電流を追加、水晶をなくして更新。2026-10-17にエンコーダを磁気式(AS5047P、SPI2)に変えて更新。2026-10-29に発振子(HSE、10MHz、MK3 と同じ CSTNE10M0G52Z000R0)を付けることにして PH0・PH1 を使う。同日にエンコーダを MT6835 に変え、校正の CAL_EN を PC15 から出す。2026-10-31 に PD2 を IMU の INT1(データ準備完了の割り込み)に、PB3 を前の LED にする。これで46本すべて使う。パッケージはVFQFPN68(8×8mm)、使えるIOは46本。**2026-11-26 に MCU を STM32H725RG から STM32H562RG(同じ VFQFPN68、IO 53本)に替えた**(H725 はどこにも在庫がないため。`docs/spec.md` の「MCU」)。ピンの機能の名前は同じなので割り当てはそのまま移し、ピンの番号を H562 に直した。H562 には PD2 がないので、IMU の INT1 を PB3 へ、前の LED を PB3 から PE0 へ移した。

**2026-12-03 にピンを並べ直した**(ユーザー: マイコンのピン配置を最適化してほしい。`docs/plan_2026-12-03_pins_place.md`)。マイコン U4 の向きと場所(基板の後ろの左、90°)に合わせて、それぞれの信号を相手の部品のある辺から出す。**表示の LED 7 個は I2C の LED ドライバ LP5009(U8)で点ける**(ユーザー: LP5009 で反映)ので、マイコンからは I2C の 2 本(PB8・PB9)だけになった。そのため吸引ファンを PB5(TIM3_CH2)、ブザーを PA2(TIM15_CH1)へ移し、エンコーダと IMU の SPI を入れ替えた(エンコーダ = SPI1、IMU = SPI2)。

## 確かめ方

STが公開しているピン定義(STM32CubeMXと同じデータ、[STM32_open_pin_data](https://github.com/STMicroelectronics/STM32_open_pin_data))で、`docs/calc/check_pins.py`が次を確かめる。割り当てを変えたら走らせ直す。

```sh
git clone --depth 1 https://github.com/STMicroelectronics/STM32_open_pin_data
python3 docs/calc/check_pins.py STM32_open_pin_data/mcu/STM32H562RGVx.xml
```

- ピンがVFQFPN68にあるか
- そのピンに、割り当てた機能(タイマのチャンネル、ADCの入力、SPI、USARTなど)があるか
- 同じピン、同じタイマのチャンネル、同じADCの入力を2回使っていないか

**結果: OK**。使う43本、残り10本(2026-12-03、STM32H562RGVx。ピンを並べ直し、表示の LED を LP5009 に移したあと)。

確かめていないこと(CubeMXで.iocを作るときに確かめる): クロックの設定、DMAの割り当て、ADCを2つ同時に動かす設定、タイマの周波数。

## 割り当て表

| ピン番号 | ピン | 機能 | ネット名 | 用途 |
|---|---|---|---|---|
| 2 | PC13 | GPIO_Output | ENC_R_CS | 右エンコーダ チップセレクト。2026-12-03 に PC7 から(右の辺。PC13 は 2MHz・3mA までのピンだが、CS は遅くてよい) |
| 3 | PC14-OSC32_IN | GPIO_Input | SW | スイッチ |
| 4 | PC15-OSC32_OUT | GPIO_Output | ENC_CAL | **2026-12-12 から使わない**(エンコーダを AS5147U に替え、エンコーダ基板の J1 の 2 番はどこにもつながない。基板の線はそのまま、出力は L のまま)。前は MT6835 の CAL_EN(左右共通) |
| 5 | PH0-OSC_IN | RCC_OSC_IN | OSC_IN | 発振子(HSE、10MHz) |
| 6 | PH1-OSC_OUT | RCC_OSC_OUT | OSC_OUT | 発振子(HSE、10MHz) |
| 8 | PC0 | ADC2_INP10 | BATT | 電池の電圧(分圧)。2026-12-03 に PB1 から |
| 9 | PC1 | ADC1_INP11 | FAN_ISENSE | 吸引ファンの電流(シャント抵抗の電圧をRCで平均)。2026-12-03 に PB0 から |
| 10 | PC2 | ADC1_INP12 | WALL_L | 壁センサ 左。2026-12-03 に PC1 から |
| 11 | PC3 | ADC1_INP13 | WALL_FR | 壁センサ 右前。2026-12-03 に PC0 から |
| 14 | PA0 | GPIO_Output | WALL_LED_L | 壁センサの発光 L(NJW4615A U71 の PWM 端子)。2026-12-03 に PB3 から |
| 15 | PA1 | GPIO_Output | WALL_LED_FR | 壁センサの発光 FR(NJW4615A U73 の PWM 端子)。2026-12-03 に PC12 から |
| 16 | PA2 | TIM15_CH1 | BUZZER | ブザー(PWM)。2026-12-03 に PB9(TIM17)から |
| 17 | PA3 | GPIO_Output | LED_STATUS1 | 状態の LED 1(D115、前の LED の右)。2026-12-03 に PA1 から |
| 20 | PA4 | GPIO_Output | LED_FRONT | 前の LED(D98。前の円弧の切り欠きの真ん中)。2026-12-03 に PE0 から |
| 21 | PA5 | SPI1_SCK | ENC_SCK | エンコーダ SPIクロック。2026-12-03 に SPI2(PA12)から SPI1 へ |
| 22 | PA6 | SPI1_MISO | ENC_MISO | エンコーダ MISO。2026-12-03 に PB14 から |
| 23 | PA7 | SPI1_MOSI | ENC_MOSI | エンコーダ MOSI。2026-12-03 に PB15 から |
| 24 | PC4 | ADC1_INP4 | WALL_R | 壁センサ 右。2026-12-03 に PC2 から |
| 25 | PC5 | ADC1_INP8 | WALL_FL | 壁センサ 左前。2026-12-03 に PC3 から |
| 26 | PB0 | ADC2_INP9 | MOT_R_I | 右モーターの電流(INA241A3 の出力)。2026-12-03 に PA4 から |
| 27 | PB1 | ADC2_INP5 | MOT_L_I | 左モーターの電流(INA241A3 の出力)。2026-12-03 に PC4 から |
| 28 | PB2 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L)。2026-12-03 に MOT_EN を PA12 へ移して空いた |
| 29 | PB10 | GPIO_Output | WALL_LED_R | 壁センサの発光 R(NJW4615A U72 の PWM 端子)。2026-12-03 に PB4 から |
| 30 | PB11 | GPIO_Output | WALL_LED_FL | 壁センサの発光 FL(NJW4615A U70 の PWM 端子)。2026-12-03 に PB5 から |
| 34 | PB12 | GPIO_Output | LED_STATUS0 | 状態の LED 0(D114、前の LED の左)。2026-12-03 に PA2 から |
| 35 | PB13 | SPI2_SCK | IMU_SCK | IMU SPIクロック。2026-12-03 に SPI1(PA5)から SPI2 へ |
| 36 | PB14 | SPI2_MISO | IMU_MISO | IMU MISO。2026-12-03 に PA6 から |
| 37 | PB15 | SPI2_MOSI | IMU_MOSI | IMU MOSI。2026-12-03 に PA7 から |
| 38 | PD11 | GPIO_EXTI11 | IMU_INT | IMU の INT1(データ準備完了。EXTI11)。2026-12-03 に PB11 から。今は割り込みにせず、ふつうの入力 |
| 39 | PD12 | GPIO_Output | IMU_CS | IMU チップセレクト。2026-12-03 に PB10 から |
| 40 | PC6 | GPIO_Output | ENC_L_CS | 左エンコーダ チップセレクト |
| 41 | PC7 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 42 | PC8 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 43 | PC9 | GPIO_Input | MOT_nFAULT | ドライバ2個のnFAULT(オープンドレインを共通に) |
| 44 | PA8 | TIM1_CH1 | MOT_L_IN1 | 左モーター IN1(PWM) |
| 45 | PA9 | TIM1_CH2 | MOT_L_IN2 | 左モーター IN2(PWM) |
| 46 | PA10 | TIM1_CH3 | MOT_R_IN1 | 右モーター IN1(PWM) |
| 47 | PA11 | TIM1_CH4 | MOT_R_IN2 | 右モーター IN2(PWM) |
| 48 | PA12 | GPIO_Output | MOT_EN | ドライバ2個のEN1・EN2(共通。Lでスリープ)。2026-12-03 に PB2 から(PB2 は反対側の辺で、ドライバまで線が遠回りだった。PA12 は TIM1 の 4 本の隣) |
| 49 | PA13(JTMS/SWDIO) | DEBUG_JTMS-SWDIO | SWDIO | 書き込み・デバッグ |
| 52 | PA14(JTCK/SWCLK) | DEBUG_JTCK-SWCLK | SWCLK | 書き込み・デバッグ |
| 53 | PA15(JTDI) | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 54 | PC10 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 55 | PC11 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 56 | PC12 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 57 | PB3(JTDO/TRACESWO) | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 58 | PB4(NJTRST) | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |
| 59 | PB5 | TIM3_CH2 | FAN_PWM | 吸引ファン(PWM)。2026-12-03 に PB8(TIM16)から |
| 60 | PB6 | USART1_TX | UART_TX | PCへ(USBシリアル変換)と BLE モジュール HY0020 の受信(P0.08) |
| 61 | PB7 | USART1_RX | UART_RX | PCから(TP1、D100)と HY0020 の送信(P0.06、D99)。R101 4.7kΩ で引き上げ、ダイオードで L に引くだけ(ワイヤード AND。`docs/ble.md` の9章) |
| 63 | PB8 | I2C1_SCL | I2C_SCL | 表示の LED のドライバ LP5009(U8)の SCL。R103 4.7kΩ で引き上げ。2026-12-03 に足した |
| 64 | PB9 | I2C1_SDA | I2C_SDA | LP5009 の SDA。R104 4.7kΩ で引き上げ。2026-12-03 に足した |
| 65 | PE0 | GPIO_Output | - | 使わない(回路図では ×。ソフトで出力の L) |

## 残りのピン

**10本**(2026-12-03): PB2(28 番。2026-12-03 に MOT_EN を PA12 へ移して空いた)・PC7(41 番)・PC8(42 番)・PA15(JTDI)(53 番)・PC10(54 番)・PC11(55 番)・PC12(56 番)・PB3(JTDO/TRACESWO)(57 番)・PB4(NJTRST)(58 番)・PE0(65 番)。回路図では × にしてある。ソフトで出力の L にしておく。PA15・PB4 はリセットのあと中で引き上げられる(JTAG のピン)が、つながっていないので問題ない。PC7(TIM3_CH2・TIM8_CH2)・PC8(TIM3_CH3・TIM8_CH3)・PB4(TIM3_CH1)・PC12(TIM15_CH1)はタイマーの出力にもできる

## 割り当ての考え方

- **モーター(MP6551 × 2)**: TIM1のCH1〜CH4(PA8〜PA11)で、左右それぞれIN1・IN2の両方をPWMにする。前進はIN1にPWM・IN2を0、後退はIN1を0・IN2にPWM。止めている間(PWMのオフ)はどちらの向きも両側の出力がLになり、下側のFETで減衰する。こうすると、電流の出力(CM)をどちらの向きでも同じように読める(下記)。4本とも同じタイマなので、周期がそろう
- **モーターの電流**(2026-11-23 から): OUT1 とモーターの間の 5mΩ を INA241A3 で測り、ADC2 で読む(MOT_L_I PB1・MOT_R_I PB0。2026-12-03 に PC4・PA4 から)。MP6551 の CM1・CM2 は使わない(2026-12-03 にやめた(ユーザー: いらないのでつながないで)。CM1・CM2 は IC のそばで PGND につなぐ。それまでは 4.7k × 2 で終端して PC5・PA3 で読んでいた)。ADC2 は TIM1 で起動し、PWM の真ん中で読む(`docs/software.md` の4章)。それまでの CM の読み方は `docs/spec.md` の「駆動のしかたと電流の測り方」に記録
- **ADC**: 壁センサの4本とファンの電流はADC1(WALL_FL INP8・WALL_L INP12・WALL_R INP4・WALL_FR INP13・FAN_ISENSE INP11)、モーターの電流2本と電池はADC2(MOT_L_I INP5・MOT_R_I INP9・BATT INP10)(2026-12-03 に並べ直した。どのピンも ADC1・ADC2 の両方につながっている)。ADC2 の injected は 4 本のまま、3・4 本目で同じ電流をもう 1 回読んで ADC1 と終わりをそろえる。ADC1とADC2を同時に動かせる
- **エンコーダ**: **AS5147U × 2**(2026-12-12 に MT6835 から。SPI はモード1・7.5MHz で、`drv/encoder.c` が起動のときに設定し直す)をSPI1(SCK PA5、MISO PA6、MOSI PA7。前の辺)で読み、CSは左PC6・右PC13(GPIO)。2026-12-03 に SPI2(PA12・PB14・PB15)から移した(エンコーダの基板へ行く J5・J6 が、マイコンの前の辺の側にあるため)。バスはIMU(SPI2)と分けたまま(MT6835はIMUと同じモード3だが、読む時間がぶつからないように)
- **エンコーダの校正**: PC15(ENC_CAL)で左右の CAL_EN を一緒に H にする(2026-10-29)。PC15 は電流を流せない(3mAまで、2MHzまで)ピンだが、CAL_EN は入力(中に 250kΩ のプルダウン)なので問題ない。リセット中はハイインピーダンスになり、プルダウンで L に保たれる
- **吸引ファン・ブザー**: ファンは TIM3_CH2(PB5)、ブザーは TIM15_CH1(PA2)(2026-12-03 に TIM16(PB8)・TIM17(PB9)から。PB8・PB9 を I2C にしたため。PB4・PA15 はリセットのあと中で引き上げられるので、ファンの MOSFET には使わない)
- **IMU**: **SPI2(PB13 SCK・PB14 MISO・PB15 MOSI)、CS は PD12、INT1 は PD11(EXTI11)**(2026-12-03 に、IMU のいる左の辺のピンへ。前は SPI1(PA5〜PA7)・CS PB10・INT1 PB11)。INT1 は新しい値ができたら知らせる(データ準備完了)。今は割り込みにせず、ふつうの入力にしている。EXTI の11番を使う入力はほかにない(スイッチ PC14 は14番、nFAULT PC9 は9番)。INT2 はつながない。PB13・PB14 は UCPD1 の CC1・CC2 を兼ねるので、ソフトで dead battery を切っている
- **UART**: USART1(PB6・PB7)。PA9・PA10はモーターのPWMに、PB14・PB15はIMUのSPI2に使うので、USART1の3つ目の組にした
- **LED**: 表示の LED 7 個(モード 3・No. 4)は、2026-12-03 から **I2C の LED ドライバ LP5009(U8)** で点ける(I2C1、SCL PB8・SDA PB9、7 ビットのアドレス 0x14)。LED の + を 3.3V、− を LP5009 の OUT0〜OUT6 へ(LED1〜LED7 の順)。電流は R102 47kΩ で約 1.6mA。前は 7 本ともマイコンから直接だった。前の LED は PA4、状態の LED は PB12(0)・PA3(1)
- **スイッチ**: PC14(OSC32_IN)。入力なので、流せる電流が小さくても問題ない
- **発振子(HSE)**: 10MHz のセラミック発振子(CSTNE10M0G52A000R0。MK3 の CSTNE10M0G52Z000R0 と同じ仕様で、2026-11-26 に在庫のある品に替えた)を PH0・PH1 に付ける(2026-10-29)。PLL で 240MHz にする(例: 10MHz ÷ 1 × 48 ÷ 2。2026-11-26: H562 の上限は 250MHz だが、TIM1 の 80kHz・20kHz がちょうど割り切れる 240MHz にする。H725 のときは 550MHz の予定だった)。2026-10-12 には付けず HSI にしていた

## 気をつけること

- **PA15(JTDI)とPB4(NJTRST)とPB3(JTDO)**は、リセット直後はJTAGの機能になっている(H562 も同じ)。CubeMXでデバッグを「Serial Wire」にすれば、GPIOとして使える
- **BOOT0**(62番。H725 では 63番)は専用ピン。10kΩ程度でGNDに落とす。**テストパッド TP4 を付ける**(2026-11-23。電源の設定ミスなどで応答しなくなったとき、TP4 を 3.3V につないだまま電源を入れると、自分のプログラムが動かず STLINK でつないで消せる)。HY0020 にはつながない(2026-11-23。AN2606: H72x の書き込み用のプログラムの USART1 は PA9・PA10 だけで、この機体の UART(PB6・PB7)では使えない。**H562 も同じ**: USART1 は PA9・PA10、USART2 は PA2・PA3、USART3 は PD8・PD9 だけ(AN2606 Rev 71 の表137)。どれもこの機体では別の用途に使っている)
- **NRST**(7番。H725 では 12番)は専用ピン。SWDの端子にも出す。HY0020 の P0.07 からも動かせる(2026-11-23)
- **電源のピン**: H562 の VFQFPN68 は **LDO だけ**(SMPS はない。VCAP × 2 に 2.2µF ずつ、VDD × 4、VDDA・VSSA、VBAT、VSS は裏の大きいパッドにもつながる)。2026-11-26 までの H725 は SMPS 専用(VSSSMPS・VLXSMPS・VDDSMPS・VFBSMPS、VCAP × 3)だった。部品は仕様書の「MCUの電源」
