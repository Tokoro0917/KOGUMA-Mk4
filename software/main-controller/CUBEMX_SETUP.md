# CubeMX 設定(ステップ0)

STM32CubeMX で `KOGUMA-Mk4` プロジェクトを新しく作るときの `.ioc` の設定値です。ToraNeko.Mk3 の `CUBEMX_SETUP.md` と同じ形にしてあります。コードは CMake 形式で作り、VS Code(STM32Cube for Visual Studio Code 拡張)でビルド・書き込み・デバッグします。

- ピンは [../../docs/pinmap.md](../../docs/pinmap.md) の割り当て表のとおり
- 時刻の作り方(TIM1 を元に 20kHz・1kHz)は [../../docs/software.md](../../docs/software.md) の4章
- RAM・DMA の決まりは [../../docs/firmware_memory.md](../../docs/firmware_memory.md)
- 「ToraNeko」列は参考用に ToraNeko.Mk3(F411、100MHz)の設定を載せています

## 0. Core/ は手で書いた(2026-11-28)

CubeMX を使える環境がなかったので、**`KOGUMA-Mk4/Core/` は Claude が、CubeMX が作るのと同じ形で手で書いた**(ユーザーの決定)。
ファイルの名前・関数の名前(`MX_xxx_Init`、`HAL_xxx_MspInit`)・`USER CODE` 欄の形は CubeMX と同じなので、
あとで CubeMX で `.ioc` を作って生成し直しても、`USER CODE` 欄と `App/` はそのまま残る。中身の設定は、この文書の値のとおり。

作ったときに、次の所をこの文書の前の案から変えた(**DMA を使わない**。H5 の GPDMA の回し続ける設定(linked-list)は難しく、確かめる手段もないため):

| 所 | 前の案 | 今(`Core/`) |
|---|---|---|
| ADC1・ADC2 | 5 本の regular + DMA(GPDMA の linked-list) | **4 本の injected**(結果が JDR1〜4 に別々に入るので DMA が要らない)を TIM1 の TRGO で起動。5 本目(ファンの電流・電池)は regular で、20kHz の処理の中でソフトで起動して次の回に読む。割り込みは ADC2 の JEOS(4 本の終わり) |
| SPI1・SPI2 | DMA、10kHz | DMA なし。4kHz の処理の中で `HAL_SPI_TransmitReceive`(ToraNeko と同じ読み方) |
| USART1 | DMA | 送る・受けるとも割り込み(`HAL_UART_Transmit_IT`・`HAL_UART_Receive_IT`) |
| NVIC | GPDMA1 Ch1 が 20kHz の処理 | **ADC2 の割り込み(優先度 0)が 20kHz の処理**、TIM6(2)が 4kHz の処理、USART1(`Core/` は 5、`App/drv/uart.c` で 1 にする。2026-11-30) |
| IMU_INT(PD11。2026-12-03 に PB11 から) | EXTI11 の割り込み | ふつうの入力(今は使わない。4kHz の処理で読む) |
| UCPD1 の dead battery(PB13・PB14 が CC1・CC2 を兼ねる) | (書いていなかった) | **切る**(`Core/Src/stm32h5xx_hal_msp.c` の `HAL_MspInit` の USER CODE。リセットのあとは入っていて、PB13・PB14(2026-12-03 から IMU の SCK・MISO)が弱く下げられることがある。2026-11-29) |
| リンカの設定 | `.dma_buf`(SRAM2) | **`.sram3`**(SRAM3 にログ 256KB。`App/config/memory_place.h` の `SRAM3_DATA`)。`.dma_buf` は DMA を使うまで作らない |
| プログラムの番地 | 先頭(0x08000000)から | **0x08010000 から**(ブートローダのあと。`CMakeLists.txt` の `VECT_TAB_OFFSET`) |

**2026-12-03: ピンの割り当てを並べ直した**(`docs/plan_2026-12-03_pins_place.md`、`docs/pinmap.md`)。表示の LED 7 個は I2C の LED ドライバ LP5009(U8)で点けるようにし、**I2C1(PB8・PB9)を足した**(6.1 章)。そのため、エンコーダと IMU の SPI を入れ替え(エンコーダ = SPI1、IMU = SPI2)、吸引ファンを TIM16 → **TIM3** の CH2(PB5)、ブザーを TIM17 → **TIM15** の CH1(PA2)へ移した。ADC のチャンネルも変わった(5 章)。HAL の I2C のファイル(`stm32h5xx_hal_i2c.c`・`_ex.c` と `.h`)は、ST の stm32h5xx-hal-driver の v1.7.0(今の HAL と同じ版)から `Drivers/` に足した

## 0.1 MCU を替えた(2026-11-26)

**STM32H725RGVx から STM32H562RGVx に替えた**(H725 はどこにも在庫がない。`docs/spec.md` の「MCU」)。この文書は H562 の設定に書き直した。数値はデータシート DS14258 Rev 6 で確かめたもの。**H5 の CubeMX は作者も Claude もまだ使ったことがない**ので、「確かめる」と書いた所は、CubeMX の画面を見て決め、決めたらこの文書を直す。

## 1. プロジェクトを作る

| 項目 | 設定 |
|---|---|
| MCU | **STM32H562RGVx**(VFQFPN68) |
| TrustZone | **使わない**(プロジェクトを作るときに「without TrustZone activated」を選ぶ) |
| Project Name | `KOGUMA-Mk4` |
| 作る場所 | `software/main-controller/KOGUMA-Mk4/` |
| Project Manager → Project → **Toolchain / IDE** | **CMake**(STM32CubeIDE は使わない) |
| Project Manager → Project → Do not generate the main() | OFF |
| Project Manager → Code Generator → STM32Cube MCU packages and embedded software packs | **Copy only the necessary library files**(`Drivers/` をプロジェクトの中に置き、コミットする) |
| Project Manager → Code Generator → Generate peripheral initialization as a pair of '.c/.h' files per peripheral | **ON** |
| Project Manager → Code Generator → Keep User Code when re-generating | ON |
| Project Manager → Code Generator → Delete previously generated files when not re-generated | ON |

## 2. System Core

### SYS・DEBUG

| 項目 | 設定 | 備考 |
|---|---|---|
| Debug | **Serial Wire** | これを設定しないと PA15・PB3・PB4(JTAG と兼用のピン)がふつうのピンにならない(2026-12-03 からは 3 本とも使わないピンで、L を出す) |
| Timebase Source | SysTick | |

### RCC・PWR

| 項目 | 設定 | 備考 |
|---|---|---|
| High Speed Clock (HSE) | **Crystal/Ceramic Resonator** | Y1 CSTNE10M0G52A000R0(ToraNeko の CSTNE10M0G52Z000R0 と同じ仕様。負荷容量は中にある) |
| Low Speed Clock (LSE) | Disable | |
| 電源(Supply Source) | **LDO**(初めの値のまま) | H562 の VFQFPN68 は LDO だけ(SMPS はない)。H725 のときの「Direct SMPS にしないと応答しなくなる」は、もう気にしなくてよい |
| Power Regulator Voltage Scale | **Scale 0**(VOS0) | 200MHz を超えるので VOS0(DS14258 の表48: PLL の出力は VOS0 で 250MHz まで、VOS1 で 200MHz まで) |

### ICACHE・MPU

| 項目 | 設定 | 備考 |
|---|---|---|
| ICACHE | **Enabled**(2-way) | Flash の待ち(240MHz で 5 回)を隠す |
| MPU | 使わない | 内蔵の RAM にデータのキャッシュがないので、キャッシュしない所を決める必要がない(`docs/firmware_memory.md`) |

### GPIO(出力・入力)

| ピン | モード | 初めの出力 | プル | 速さ | User Label | 備考 |
|---|---|---|---|---|---|---|
| PC13 | GPIO_Output | **High** | なし | **Low**(PC13〜15 は 2MHz 以下) | `ENC_R_CS` | エンコーダの CS は High(選ばない)で始める(2026-12-03 に PC7 から) |
| PC6 | GPIO_Output | **High** | なし | High | `ENC_L_CS` | 同上 |
| PD12 | GPIO_Output | **High** | なし | High | `IMU_CS` | 同上(2026-12-03 に PB10 から) |
| PC15 | GPIO_Output | Low | なし | **Low**(PC13〜15 は 2MHz 以下) | `ENC_CAL` | エンコーダの校正(ふだんは L) |
| PB12 | GPIO_Output | Low | なし | Low | `LED_STATUS0` | 状態の LED 0(前の LED の左。2026-12-03 に PA2 から) |
| PA3 | GPIO_Output | Low | なし | Low | `LED_STATUS1` | 状態の LED 1(前の LED の右。2026-12-03 に PA1 から) |
| PA4 | GPIO_Output | Low | なし | Low | `LED_FRONT` | 前の LED(2026-12-03 に PE0 から) |
| PB11 | GPIO_Output | Low | なし | **High** | `WALL_LED_FL` | 壁センサの発光 FL(2026-12-03 に PB5 から) |
| PA0 | GPIO_Output | Low | なし | **High** | `WALL_LED_L` | 壁センサの発光 L(2026-12-03 に PB3 から) |
| PB10 | GPIO_Output | Low | なし | **High** | `WALL_LED_R` | 壁センサの発光 R(2026-12-03 に PB4 から) |
| PA1 | GPIO_Output | Low | なし | **High** | `WALL_LED_FR` | 壁センサの発光 FR(2026-12-03 に PC12 から) |
| PA12 | GPIO_Output | **Low** | なし | Low | `MOT_EN` | モータードライバのスリープ。L で始める(モーターは止まったまま)。2026-12-03 に PB2 から |
| PB2・PC7・PC8・PA15・PC10・PC11・PC12・PB3・PB4・PE0 | GPIO_Output | Low | なし | Low | `SPARE_xxx` | 使わないピン(2026-12-03 に並べ直して空いた。浮かせないように L) |
| PC14 | GPIO_Input | - | なし(外付けの 10k で引き上げ。押すと L) | - | `SW` | スイッチ SW2 |
| PC9 | GPIO_Input | - | なし(外付けの R40 10k で引き上げ) | - | `MOT_nFAULT` | L で異常 |
| PD11 | GPIO_Input | - | なし | - | `IMU_INT` | ふつうの入力(今は割り込みにしない。上の 0 章の表)。LSM6DSR の INT1(データの準備ができた)。2026-12-03 に PB11 から |

- 表示の LED 7 個(モード・No.)は 2026-12-03 から LP5009 で点けるので、GPIO にはない(6.1 章)
- CS は High で始める。Low で始めると、電源を入れた直後に IMU・エンコーダが選ばれた状態になる(ToraNeko と同じ)
- 壁センサの発光と MOT_EN は Low で始める(消灯・モーターは止まったまま)

## 3. クロック(Clock Configuration)

**240MHz** で動かす(H562 の上限は 250MHz。TIM1 の 80kHz・20kHz がちょうど割り切れる 240MHz にした)。数値は DS14258 の表48(PLL の入力 2〜16MHz、VCO 128〜560MHz、VOS0 で出力 250MHz まで)と ADC の特性の表(ADC のクロック 75MHz まで)で確かめた。CubeMX は上限を超えると赤で知らせるので、赤くないことを確かめる。

| 項目 | 値 | ToraNeko |
|---|---|---|
| Input frequency(HSE) | **10 MHz** | 10 MHz |
| PLL1 Source Mux | HSE | HSE |
| PLL1M | **/2**(PLL の入力 5MHz) | /5 |
| PLL1N | **×96**(VCO 480MHz) | ×200 |
| PLL1P | **/2 → 240MHz** | /4 |
| PLL1Q | **/4 → 120MHz**(SPI の元) | - |
| System Clock Mux | PLLCLK | PLLCLK |
| **SYSCLK・HCLK・CPU** | **240 MHz** | 100 MHz |
| APB1・APB2・APB3 Prescaler | **/1 → 240MHz**(タイマーも 240MHz) | APB1 /2・APB2 /1 |
| ADC・DAC Clock Mux | **HCLK(240MHz)** | - |
| ADC の Clock Prescaler(ADC の画面) | **/4 → 60MHz**(上限 75MHz) | - |
| SPI1,2,3 Clock Mux | **PLL1Q(120MHz)**(SPI1 はエンコーダ、SPI2 は IMU。2026-12-03 に入れ替えた) | - |
| USART1 Clock Mux | PCLK2(240MHz) | - |
| I2C1 Clock Mux | **PCLK1(240MHz)**(2026-12-03 に足した) | - |

**タイマーのクロックは全部 240MHz にそろう**ので、分周の計算が簡単になる(ToraNeko は 100MHz)。Flash の待ちの回数(LATENCY)は CubeMX が決める(240MHz で 5 回)。

## 4. タイマー

| 用途 | タイマー | モード | PSC | ARR(Period) | 周波数 | 備考 |
|---|---|---|---|---|---|---|
| モーターの PWM | **TIM1** CH1〜CH4 | PWM Generation CH1〜CH4、Counter Mode **Center Aligned mode 1** | 0 | **1500** | **80 kHz** | センターアラインドは 0 → 1500 → 0 で 1 周期(2 × 1500 / 240MHz = 12.5µs)。**Repetition Counter = 7**(山と谷で 1 つずつ数えるので、8 つで PWM 4 周期 = 20kHz に 1 回)。**Trigger Event Selection(TRGO)= Update Event**(ADC1・ADC2 を起動)。CH の Pulse は 0 で始める |
| 吸引ファンの PWM | **TIM3** CH2(PB5。2026-12-03 に TIM16・PB8 から) | PWM Generation CH2 | 0 | **3000-1** | **80 kHz** | TIM1 と同じ周期(12.5µs)。TIM1 と同時にスタートさせる(同じクロックなのでずれない)。TIM3 にはブレーキ・デッドタイムの設定はない |
| ブザー | **TIM15** CH1(PA2。2026-12-03 に TIM17・PB9 から) | PWM Generation CH1 | 240-1(1MHz) | 音の高さで変える(例: 2kHz なら 500-1) | | KOGUMA と同じく PWM で鳴らす |
| 4kHz の処理を起こす | **TIM6**(割り込みの番号だけ使う) | Activated | - | - | - | TIM6 自体は動かさない。20kHz の処理から 5 回に 1 回 `NVIC_SetPendingIRQ(TIM6_IRQn)` で 4kHz の処理を起こす(`docs/software.md` の4章)。NVIC で `TIM6_IRQn` を有効にする(H5 の名前は CubeMX で確かめる) |
| 処理時間を測る・µs の待ち | **TIM5** | Activated(内部クロック) | 240-1 | 0xFFFFFFFF | 1 MHz で数える | 32 ビットのフリーラン(ToraNeko と同じ) |

## 5. ADC

> **2026-11-28: 今の `Core/` は DMA を使わない形**(0 章の表)。下の DMA の行は前の案として残す。

どちらの ADC も **TIM1 の TRGO(20kHz)で同時に起動**し、DMA で `DMA_BUF` の配列に入れる。壁センサの発光は、20kHz の処理の中で「次に読む組」に切り替えておく(点けてから読むまで約 50µs あるので、受光のアンプは十分に落ち着く。`docs/software.md` の 4.3)。**H562 の ADC は 12 ビット**(H725 は 16 ビット)。細かさが要る値は、20kHz の処理の中で足し合わせて平均する(ファンの電流など。`docs/spec.md` の「ファンの電流の計測」)。

| 項目 | ADC1(壁センサ・ファンの電流) | ADC2(モーターの電流・電池) |
|---|---|---|
| Clock Prescaler | 非同期 /4(60MHz) | 同じ |
| Resolution | 12 bit | 12 bit |
| Scan Conversion Mode | Enable | Enable |
| Continuous Conversion Mode | Disable | Disable |
| DMA Continuous Requests | Enable | Enable |
| External Trigger Conversion Source | **Timer 1 Trigger Out event** | **Timer 1 Trigger Out event** |
| External Trigger Conversion Edge | Rising edge | Rising edge |
| Overrun behaviour | Overrun data overwritten | Overrun data overwritten |
| Oversampling | Disable(最初) | Disable(最初) |
| Number Of Conversion | 5 | 5 |
| DMA | GPDMA1 Channel 0(ADC1 → メモリ、Half Word) | GPDMA1 Channel 1(ADC2 → メモリ、Half Word) |

| ADC | Rank | チャンネル | ピン | 信号 | Sampling Time |
|---|---|---|---|---|---|
| ADC1 | 1 | IN8 | PC5 | WALL_FL | 12.5 cycles |
| ADC1 | 2 | IN12 | PC2 | WALL_L | 12.5 cycles |
| ADC1 | 3 | IN4 | PC4 | WALL_R | 12.5 cycles |
| ADC1 | 4 | IN13 | PC3 | WALL_FR | 12.5 cycles |
| ADC1 | 5 | IN11 | PC1 | FAN_ISENSE | 12.5 cycles |
| ADC2 | 1 | IN5 | PB1 | MOT_L_I | 12.5 cycles |
| ADC2 | 2 | IN9 | PB0 | MOT_R_I | 12.5 cycles |
| ADC2 | 3 | IN5 | PB1 | MOT_L_I(もう 1 回。ADC1 と同じときに終わらせるため。使わない) | 12.5 cycles |
| ADC2 | 4 | IN9 | PB0 | MOT_R_I(もう 1 回。同じわけ。使わない) | 12.5 cycles |
| ADC2 | 5 | IN10 | PC0 | BATT | **47.5 cycles**(分圧の 47k・10k を C9 10nF で受けているので長めに) |

- チャンネルは 2026-12-03 にピンを並べ直して変わった(ST のピンのデータ STM32_open_pin_data で確かめた。どのピンも ADC1・ADC2 の両方につながっている)

- 1 本の変換は 12.5 + 12.5 = 25 クロック(60MHz で約 0.4µs)。5 本で約 2〜3µs
- **DMA を回し続ける**: H5 の GPDMA には H7 の「Circular」の設定がなく、**linked-list の 1 つのノードを自分に戻す**形で回し続ける(CubeMX の GPDMA1 の画面で Channel 0・1 を Linked-List にする。**作るときに確かめる**)。または、20kHz の処理の最後に次の DMA を自分で始める
- ADC2 の DMA の終わり(GPDMA1 Channel 1 の割り込み)が **20kHz の処理**になる。この割り込みは HAL を通さず、レジスタを直接読んで書く(`docs/calc/cpu_est/README.md`)
- 起動したら、使う前に一度だけ校正する(`HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED)`、ADC2 も。H5 にはリニアリティの校正はない(DS14258 の表5))

## 6. SPI

> **2026-11-28: 今の `Core/` は DMA を使わない形**(0 章の表)。下の DMA の行は前の案として残す。

| 項目 | **SPI1**(エンコーダ AS5147U × 2。2026-12-03 に SPI2 から。2026-12-12 に MT6835 から替えた) | **SPI2**(IMU LSM6DSR。2026-12-03 に SPI1 から) | ToraNeko |
|---|---|---|---|
| ピン | PA5 SCK / PA6 MISO / PA7 MOSI | PB13 SCK / PB14 MISO / PB15 MOSI | |
| Mode | Full-Duplex Master | Full-Duplex Master | 同じ |
| Hardware NSS | Disable(CS は GPIO) | Disable | 同じ |
| Data Size | 8 bit | 8 bit | 同じ |
| First Bit | MSB | MSB | 同じ |
| CPOL / CPHA | CubeMX では **High / 2 Edge(モード3)** のまま。**`drv/encoder.c` が起動のときに Low / 2 Edge(モード1)に直す**(AS5147U のデータシートの SPI の章。2026-12-12) | High / 2 Edge(モード3) | IMU は同じ。エンコーダは AS5047P でモード1 だった |
| Prescaler | CubeMX では /8 のまま。**`drv/encoder.c` が /16 → 7.5 MHz に直す**(AS5147U は 10MHz まで) | **/16 → 7.5 MHz**(LSM6DSR は 10MHz まで) | 6.25MHz |
| DMA | RX GPDMA1 Channel 2、TX Channel 3(Byte) | RX GPDMA1 Channel 4、TX Channel 5(Byte) | なし |

- **2026-12-12: エンコーダを MT6835 から AS5147U に替えた**。CubeMX の設定(`Core/Src/spi.c`)は MT6835 のときのまま残し、`drv/encoder.c` の `setup_spi()` が起動のときに SPI1 を作り直す(モード1、7.5MHz)。CubeMX で SPI1 を直すなら、CPOL Low / CPHA 2 Edge、Prescaler /16 にする
- AS5147U は 24 ビット(3 バイト)のフレームで、CS を下げてから最初のクロックまで 350ns 以上あける(データシートの tL)。答えは次のフレームで返ってくる(角度の番地 0x3FFF を送り、次のフレームで角度を受け取る)。最後の 8 ビットは CRC
- (前の MT6835 のメモ)CS を下げてから最初のクロックまで 100ns 以上。角度は「バースト読み出し」(命令 1010、番地 0x003 から 0x006)
- エンコーダ・IMU の DMA の割り込みも、HAL を通さずレジスタを直接書く(CPU を軽くするため)

## 6.1 I2C1(表示の LED のドライバ LP5009。2026-12-03 に足した)

| 項目 | 設定 | 備考 |
|---|---|---|
| Mode | **I2C** | |
| ピン | **PB8 SCL / PB9 SDA**(AF4。CubeMX の初めのピンのまま) | オープンドレイン。引き上げは基板の R103・R104 4.7kΩ(中のプルアップは使わない) |
| I2C Speed Mode | **Fast Mode(400kHz)** | LP5009 は 400kHz まで(データシート SLVSEH2B) |
| Timing | **0x50FA2337**(I2C の時計 240MHz、立ち上がり 300ns で計算) | `Core/Src/i2c.c` にそれぞれの数の意味を書いた。CubeMX で作るときは、CubeMX の出す値に置き換えてよい |
| Analog Filter | Enable | CubeMX の初めの値 |
| Digital Filter | 0 | 同じ |
| DMA・割り込み | 使わない | `HAL_I2C_Mem_Write` で書き終わるまで待つ(1 回 約 0.1ms)。メインの処理からだけ呼ぶ(`App/drv/led.c`) |

- LP5009 の 7 ビットのアドレスは 0x14(ADDR0・ADDR1 とも GND)。HAL には 2 倍した 0x28 を渡す
- 電源を入れたときの LP5009 は止まっている(Chip_EN = 0、LED は全部消えている)。`led_init()` で DEVICE_CONFIG0(0x00)に 0x40 を書いて動かす

## 7. USART1(PC・BLE との通信)

> **2026-11-28: 今の `Core/` は DMA を使わない形**(0 章の表)。下の DMA の行は前の案として残す。

| 項目 | 設定 | ToraNeko |
|---|---|---|
| Mode | **Asynchronous** | Single Wire(送るだけ) |
| Baud Rate | 115200 bps(`Core/` はこのまま。下の注) | 115200 bps |
| Word Length / Parity / Stop | 8 bit / None / 1 | 同じ |
| Data Direction | **Receive and Transmit** | Transmit Only |
| ピン | PB6 TX / PB7 RX(CubeMX の初めのピンから付け替える) | PA9 |
| Fifo Mode | **Enable**(Tx・Rx の FIFO Threshold は 1 eighth full。2026-11-29。割り込みが遅れても、受けた文字を取りこぼさない) | - |
| DMA | USART1_RX → GPDMA2 Channel 0(回し続ける。ADC と同じく linked-list)、USART1_TX → GPDMA2 Channel 1(Byte) | TX だけ |
| 割り込み | USART1 global interrupt を有効(受けの途切れ(IDLE)を知るため) | |

- PB7(UART_RX)は基板の R101 4.7kΩ で引き上げてあるので、中のプルアップは要らない
- **2026-11-30: 速さは 1Mbaud にした**(ユーザーの決定)。`Core/` の生成コードは書き換えず、`App/drv/uart.c` の `uart_init()` が起動のときに
  **1Mbaud・FIFO を使う(送る・受けるとも 8 文字、しきい値 1/8)・割り込みの優先度 1** に設定し直す(なぜそうするかは `uart.c` の先頭の「速さ」)。
  CubeMX で `.ioc` を作るときは、ここを 1000000 bps・FIFO あり・優先度 1 にしてもよい(`uart_init()` が同じ値を入れ直すだけ)
- 有線(TP1)と BLE(HY0020)はどちらもこの 1 本に入る(ダイオードのワイヤード AND、`docs/ble.md` の9章)

## 8. NVIC(割り込みの優先度)

> **2026-11-28: 今の `Core/` は DMA を使わない形**(0 章の表)。下の DMA の行は前の案として残す。

| 割り込み | 優先度 | 用途 |
|---|---|---|
| GPDMA1 Channel 1(ADC2) | **0** | 20kHz の処理(電流の制御、壁センサの組の切り替え) |
| GPDMA1 Channel 2(SPI1 RX)、Channel 4(SPI2 RX)、EXTI11(IMU_INT) | 1 | エンコーダ・IMU の読み取り |
| TIM6 | 2 | 4kHz の処理 |
| GPDMA2 Channel 0・1(USART1)、USART1 | 5(**2026-11-30: `App/drv/uart.c` で 1 にする**。1Mbaud で受け損なわないように、4kHz の処理より上) | 通信 |
| SysTick | CubeMX の初めの値 | `HAL_Delay` 用。割り込みの中では `HAL_Delay` を使わない |
| GPDMA1 Channel 0(ADC1)、Channel 3・5(SPI の TX) | 割り込みは使わない(無効) | ADC1 は ADC2 と同時に終わるので、20kHz の処理で読む |

## 9. 作ったあとにやること

1. `Core/Src/main.c` の USER CODE 欄に `app_init();` と `app_loop();` の呼び出しだけを書く
2. リンカの設定(CubeMX が作る `*_FLASH.ld`)に、`DMA_BUF` の置き場所(`.dma_buf`)を足す(`docs/firmware_memory.md` の 4.1)
3. `App/` をビルドに加える(下の「CMake のビルド設定」)
4. `cmake --preset Debug && cmake --build --preset Debug` でビルドが通ること、STLINK-V3MODS で書き込めることを確かめる
5. `software/main-controller/KOGUMA-Mk4/` を `Drivers/` も含めてコミットする(`build/` は `.gitignore` で除外)

- ブートローダ(ステップ13)を入れるまでは、プログラムは Flash の先頭(0x08000000)から。入れるときに 0x08010000(ブートローダ 64KB のあと)に変える(`docs/spec.md` の「内蔵Flashの使い方」)

## 10. CMake のビルド設定

ToraNeko の `CUBEMX_SETUP.md` の10と同じです。プロジェクトの一番上の `CMakeLists.txt` に `App/` を足します。

```cmake
# User sources (App/). Add one file per line as each step is implemented
set(APP_SOURCES
    App/app.c
    # App/drv/*.c などはステップごとに足す
)

target_sources(${CMAKE_PROJECT_NAME} PRIVATE
    ${APP_SOURCES}
)

target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE
    App
)

# Warnings for user code only (App/); generated HAL code is left as is
set_source_files_properties(${APP_SOURCES} PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-Wdouble-promotion")
# 制御・電流・エンコーダは Debug でも -O2(CPU を軽くするため。docs/calc/cpu_est/README.md)。ToraNeko の APP_FAST_SOURCES と同じ考え
```

- ソースは `file(GLOB ...)` を使わず 1 ファイルずつ書く
- インクルードは `App/` を起点に書く(例: `#include "drv/encoder.h"`)
- 警告は `APP_SOURCES` のファイルだけに付ける。MK4 は `-Wdouble-promotion` も付ける(float の計算が double にならないように)

## 11. VS Code の設定

PC に入れるもの全体(ビルドの道具・STM32CubeProgrammer・Python・ビューア・BLE の道具)の入れ方は [SETUP_PC.md](SETUP_PC.md)。

ToraNeko の `CUBEMX_SETUP.md` の11と同じです(STM32Cube for Visual Studio Code、arm-none-eabi-gcc 11 以降、CMake、Ninja、STM32CubeProgrammer、Serial Monitor)。

- プロジェクトを開く: `software/main-controller/KOGUMA-Mk4/` を VS Code で開き、CMake のプリセット `Debug` を選ぶ
- ST-LINK は機体に電気を送らないので、書き込むときも機体の電源を入れる
