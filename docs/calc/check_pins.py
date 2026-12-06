"""MK4のピンの割り当て(docs/pinmap.md)が、STM32H562RG(VFQFPN68)で本当に使えるかを確かめる(2026-11-26 に STM32H725RG から替えた)

STの公開しているピン定義(STM32CubeMXと同じデータ)を使う:
  git clone --depth 1 https://github.com/STMicroelectronics/STM32_open_pin_data
  python3 docs/calc/check_pins.py STM32_open_pin_data/mcu/STM32H562RGVx.xml

確かめること:
  - ピンがこのパッケージにあるか
  - そのピンに、割り当てた機能(信号)があるか
  - 同じピンを2回使っていないか
  - 使っていないIOの一覧
"""
import sys
import xml.etree.ElementTree as ET
from collections import Counter

# (ピン, 信号 / 'GPIO_Output' / 'GPIO_Input' / 'RCC_OSC_IN' など, ネット名, 用途)
# 2026-12-03 にピンを並べ直した(docs/plan_2026-12-03_pins_place.md)。ピンの番号の順(右の辺 → 前 → 左 → 後ろ)
# 表示の LED 7 個は I2C の LED ドライバ LP5009 へ移したので、ここにはない(I2C1 の 2 本だけ)
ASSIGN = [
    ('PC13', 'GPIO_Output', 'ENC_R_CS', '2 番。右エンコーダ チップセレクト。2026-12-03 に PC7 から(右の辺。PC13 は 2MHz・3mA までのピンだが、CS は遅くてよい)'),
    ('PC14-OSC32_IN(OSC32_IN)', 'GPIO_Input', 'SW', '3 番。スイッチ'),
    ('PC15-OSC32_OUT(OSC32_OUT)', 'GPIO_Output', 'ENC_CAL', '4 番。エンコーダの校正(MT6835 の CAL_EN、左右共通)'),
    ('PH0-OSC_IN(PH0)', 'RCC_OSC_IN', 'OSC_IN', '5 番。発振子(HSE、10MHz)'),
    ('PH1-OSC_OUT(PH1)', 'RCC_OSC_OUT', 'OSC_OUT', '6 番。発振子(HSE、10MHz)'),
    ('PC0', 'ADC2_INP10', 'BATT', '8 番。電池の電圧(分圧)。2026-12-03 に PB1 から'),
    ('PC1', 'ADC1_INP11', 'FAN_ISENSE', '9 番。吸引ファンの電流(シャント抵抗の電圧をRCで平均)。2026-12-03 に PB0 から'),
    ('PC2', 'ADC1_INP12', 'WALL_L', '10 番。壁センサ 左。2026-12-03 に PC1 から'),
    ('PC3', 'ADC1_INP13', 'WALL_FR', '11 番。壁センサ 右前。2026-12-03 に PC0 から'),
    ('PA0', 'GPIO_Output', 'WALL_LED_L', '14 番。壁センサの発光 L(NJW4615A U71 の PWM 端子)。2026-12-03 に PB3 から'),
    ('PA1', 'GPIO_Output', 'WALL_LED_FR', '15 番。壁センサの発光 FR(NJW4615A U73 の PWM 端子)。2026-12-03 に PC12 から'),
    ('PA2', 'TIM15_CH1', 'BUZZER', '16 番。ブザー(PWM)。2026-12-03 に PB9(TIM17)から'),
    ('PA3', 'GPIO_Output', 'LED_STATUS1', '17 番。状態の LED 1(D115、前の LED の右)。2026-12-03 に PA1 から'),
    ('PA4', 'GPIO_Output', 'LED_FRONT', '20 番。前の LED(D98。前の円弧の切り欠きの真ん中)。2026-12-03 に PE0 から'),
    ('PA5', 'SPI1_SCK', 'ENC_SCK', '21 番。エンコーダ SPIクロック。2026-12-03 に SPI2(PA12)から SPI1 へ'),
    ('PA6', 'SPI1_MISO', 'ENC_MISO', '22 番。エンコーダ MISO。2026-12-03 に PB14 から'),
    ('PA7', 'SPI1_MOSI', 'ENC_MOSI', '23 番。エンコーダ MOSI。2026-12-03 に PB15 から'),
    ('PC4', 'ADC1_INP4', 'WALL_R', '24 番。壁センサ 右。2026-12-03 に PC2 から'),
    ('PC5', 'ADC1_INP8', 'WALL_FL', '25 番。壁センサ 左前。2026-12-03 に PC3 から'),
    ('PB0', 'ADC2_INP9', 'MOT_R_I', '26 番。右モーターの電流(INA241A3 の出力)。2026-12-03 に PA4 から'),
    ('PB1', 'ADC2_INP5', 'MOT_L_I', '27 番。左モーターの電流(INA241A3 の出力)。2026-12-03 に PC4 から'),
    ('PB10', 'GPIO_Output', 'WALL_LED_R', '29 番。壁センサの発光 R(NJW4615A U72 の PWM 端子)。2026-12-03 に PB4 から'),
    ('PB11', 'GPIO_Output', 'WALL_LED_FL', '30 番。壁センサの発光 FL(NJW4615A U70 の PWM 端子)。2026-12-03 に PB5 から'),
    ('PB12', 'GPIO_Output', 'LED_STATUS0', '34 番。状態の LED 0(D114、前の LED の左)。2026-12-03 に PA2 から'),
    ('PB13', 'SPI2_SCK', 'IMU_SCK', '35 番。IMU SPIクロック。2026-12-03 に SPI1(PA5)から SPI2 へ'),
    ('PB14', 'SPI2_MISO', 'IMU_MISO', '36 番。IMU MISO。2026-12-03 に PA6 から'),
    ('PB15', 'SPI2_MOSI', 'IMU_MOSI', '37 番。IMU MOSI。2026-12-03 に PA7 から'),
    ('PD11', 'GPIO_EXTI11', 'IMU_INT', '38 番。IMU の INT1(データ準備完了。EXTI11)。2026-12-03 に PB11 から。今は割り込みにせず、ふつうの入力'),
    ('PD12', 'GPIO_Output', 'IMU_CS', '39 番。IMU チップセレクト。2026-12-03 に PB10 から'),
    ('PC6', 'GPIO_Output', 'ENC_L_CS', '40 番。左エンコーダ チップセレクト'),
    ('PC9', 'GPIO_Input', 'MOT_nFAULT', '43 番。ドライバ2個のnFAULT(オープンドレインを共通に)'),
    ('PA8', 'TIM1_CH1', 'MOT_L_IN1', '44 番。左モーター IN1(PWM)'),
    ('PA9', 'TIM1_CH2', 'MOT_L_IN2', '45 番。左モーター IN2(PWM)'),
    ('PA10', 'TIM1_CH3', 'MOT_R_IN1', '46 番。右モーター IN1(PWM)'),
    ('PA11', 'TIM1_CH4', 'MOT_R_IN2', '47 番。右モーター IN2(PWM)'),
    ('PA12', 'GPIO_Output', 'MOT_EN', '48 番。ドライバ2個のEN1・EN2(共通。Lでスリープ)。2026-12-03 に PB2 から'),
    ('PA13(JTMS/SWDIO)', 'DEBUG_JTMS-SWDIO', 'SWDIO', '49 番。書き込み・デバッグ'),
    ('PA14(JTCK/SWCLK)', 'DEBUG_JTCK-SWCLK', 'SWCLK', '52 番。書き込み・デバッグ'),
    ('PB5', 'TIM3_CH2', 'FAN_PWM', '59 番。吸引ファン(PWM)。2026-12-03 に PB8(TIM16)から'),
    ('PB6', 'USART1_TX', 'UART_TX', '60 番。PCへ(USBシリアル変換)と BLE モジュール HY0020 の受信(P0.08)'),
    ('PB7', 'USART1_RX', 'UART_RX', '61 番。PCから(TP1、D100)と HY0020 の送信(P0.06、D99)。R101 4.7kΩ で引き上げ、ダイオードで L に引くだけ(ワイヤード AND。`docs/ble.md` の9章)'),
    ('PB8', 'I2C1_SCL', 'I2C_SCL', '63 番。表示の LED のドライバ LP5009(U8)の SCL。R103 4.7kΩ で引き上げ。2026-12-03 に足した'),
    ('PB9', 'I2C1_SDA', 'I2C_SDA', '64 番。LP5009 の SDA。R104 4.7kΩ で引き上げ。2026-12-03 に足した'),
]

# 使わないピン(回路図では ×。ソフトで出力の L): 28 PB2・41 PC7・42 PC8・53 PA15(JTDI)・54 PC10・55 PC11・56 PC12・57 PB3(JTDO/TRACESWO)・58 PB4(NJTRST)・65 PE0

# タイマのエンコーダモードで読むエンコーダ(A相, B相)の組。磁気式(SPI)にしたので今はない
ENCODERS = []


def main(path):
    ns = {'m': 'http://dummy.com'}
    root = ET.parse(path).getroot()
    pins = {}
    for p in root.findall('m:Pin', ns):
        if p.get('Type') == 'I/O':
            pins[p.get('Name')] = {s.get('Name') for s in p.findall('m:Signal', ns)}
    print(f"{root.get('RefName')} ({root.get('Package')}): I/O {len(pins)}本")

    ok = True
    used = Counter(a[0] for a in ASSIGN)
    for pin, n in used.items():
        if n > 1:
            print(f'NG: {pin} を{n}回使っている')
            ok = False

    for pin, sig, net, _ in ASSIGN:
        if pin not in pins:
            print(f'NG: {pin} はこのパッケージにない ({net})')
            ok = False
            continue
        if sig.startswith('GPIO_'):
            if 'GPIO' not in pins[pin]:
                print(f'NG: {pin} はGPIOにできない ({net})')
                ok = False
        elif sig not in pins[pin]:
            print(f'NG: {pin} に {sig} がない ({net})')
            ok = False

    sig_of = {net: sig for _, sig, net, _ in ASSIGN}
    for a, b in ENCODERS:
        ta, ca = sig_of[a].split('_')
        tb, cb = sig_of[b].split('_')
        if ta != tb or {ca, cb} != {'CH1', 'CH2'}:
            print(f'NG: {a}/{b} が同じタイマのCH1/CH2になっていない ({sig_of[a]}, {sig_of[b]})')
            ok = False

    # 同じタイマのチャンネルを2つの用途で使っていないか
    tch = Counter(s for _, s, _, _ in ASSIGN if s.startswith(('TIM', 'ADC')))
    for s, n in tch.items():
        if n > 1:
            print(f'NG: {s} を{n}か所で使っている')
            ok = False

    spare = [p for p in pins if p not in used]
    print(f'使う: {len(used)}本 / 残り: {len(spare)}本')
    for p in spare:
        extra = sorted(s for s in pins[p] if s.startswith(('ADC', 'TIM')) and 'EXTI' not in s)
        print(f'  残り {p}: {" ".join(extra[:6])}')
    print('結果: OK' if ok else '結果: NGあり')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
