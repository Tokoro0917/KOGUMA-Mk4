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
ASSIGN = [
    # モーター(MP6551 × 2)。IN1・IN2の両方をPWMにして、止めている側を0にする(減衰はどちらの向きも下側のFET)
    ('PA8',  'TIM1_CH1',  'MOT_L_IN1', '左モーター IN1(PWM)'),
    ('PA9',  'TIM1_CH2',  'MOT_L_IN2', '左モーター IN2(PWM)'),
    ('PA10', 'TIM1_CH3',  'MOT_R_IN1', '右モーター IN1(PWM)'),
    ('PA11', 'TIM1_CH4',  'MOT_R_IN2', '右モーター IN2(PWM)'),
    ('PB2',  'GPIO_Output', 'MOT_EN', 'ドライバ2個のEN1・EN2(共通。Lでスリープ)'),
    ('PC9',  'GPIO_Input',  'MOT_nFAULT', 'ドライバ2個のnFAULT(オープンドレインを共通に)'),
    ('PC4',  'ADC2_INP4',  'MOT_L_I', '左モーターの電流(INA241A3 の出力、2026-11-23)'),
    ('PA4',  'ADC2_INP18', 'MOT_R_I', '右モーターの電流(INA241A3 の出力、2026-11-23)'),
    ('PC5',  'ADC2_INP8',  'MOT_L_CMS', '左の MP6551 の CM1 + CM2(電池から出る電流の目安、2026-11-23)'),
    ('PA3',  'ADC2_INP15', 'MOT_R_CMS', '右の MP6551 の CM1 + CM2(電池から出る電流の目安、2026-11-23。2026-11-27 に PA5 から。PA5 を IMU の SPI1 にしたため)'),
    # エンコーダ(AS5047P × 2、SPI2。IMUのSPI3とはSPIのモードが違うのでバスを分ける)(2026-10-17)
    ('PA12', 'SPI2_SCK',  'ENC_SCK',   'エンコーダ SPIクロック'),
    ('PB14', 'SPI2_MISO', 'ENC_MISO',  'エンコーダ MISO'),
    ('PB15', 'SPI2_MOSI', 'ENC_MOSI',  'エンコーダ MOSI'),
    ('PC6',  'GPIO_Output', 'ENC_L_CS', '左エンコーダ チップセレクト'),
    ('PC7',  'GPIO_Output', 'ENC_R_CS', '右エンコーダ チップセレクト'),
    ('PC15-OSC32_OUT(OSC32_OUT)', 'GPIO_Output', 'ENC_CAL', 'エンコーダの校正(MT6835 の CAL_EN、左右共通。2026-10-29)'),
    # 壁センサ(MK3と同じ回路)
    ('PC0',  'ADC1_INP10', 'WALL_FL',  '壁センサ 左前'),
    ('PC1',  'ADC1_INP11', 'WALL_L',   '壁センサ 左'),
    ('PC2',  'ADC1_INP12', 'WALL_R',   '壁センサ 右(2026-11-27 に PA6 から。前を向いた辺のピン)'),
    ('PC3',  'ADC1_INP13', 'WALL_FR',  '壁センサ 右前(2026-11-27 に PA7 から。前を向いた辺のピン)'),
    ('PB3',  'GPIO_Output', 'WALL_LED_L', '壁センサの発光 L(2026-11-30 から 1 個ずつ)'),
    ('PB4(NJTRST)', 'GPIO_Output', 'WALL_LED_R', '壁センサの発光 R'),
    ('PB5',  'GPIO_Output', 'WALL_LED_FL', '壁センサの発光 FL'),
    # 電源・吸引・ブザー
    ('PB1',  'ADC2_INP5', 'BATT',      '電池の電圧(分圧)'),
    ('PB8',  'TIM16_CH1', 'FAN_PWM',   '吸引ファン(PWM)'),
    ('PB0',  'ADC1_INP9', 'FAN_ISENSE', '吸引ファンの電流(シャント抵抗の電圧をRCで平均)'),
    ('PB9',  'TIM17_CH1', 'BUZZER',    'ブザー(PWM)'),
    # IMU(SPI3)
    ('PA5',  'SPI1_SCK',  'IMU_SCK',   'IMU SPIクロック(2026-11-27 に SPI3 の PC10 から SPI1 へ。IMU のほうを向いた辺のピンにして、線が MCU を回り込まないように)'),
    ('PA6',  'SPI1_MISO', 'IMU_MISO',  'IMU MISO(2026-11-27 に PC11 から)'),
    ('PA7',  'SPI1_MOSI', 'IMU_MOSI',  'IMU MOSI(2026-11-27 に PC12 から)'),
    ('PB10', 'GPIO_Output', 'IMU_CS',  'IMU チップセレクト(2026-11-27 に PA15 から)'),
    ('PB11', 'GPIO_EXTI11', 'IMU_INT', 'IMU の INT1(データ準備完了の割り込み、EXTI11。2026-11-26 に PD2 から PB3、2026-11-27 に SPI1 の近くの PB11 へ)'),
    # 通信・デバッグ
    ('PB6',  'USART1_TX', 'UART_TX',   'PCへ(USBシリアル変換)'),
    ('PB7',  'USART1_RX', 'UART_RX',   'PCから'),
    ('PA13(JTMS/SWDIO)', 'DEBUG_JTMS-SWDIO', 'SWDIO', '書き込み・デバッグ'),
    ('PA14(JTCK/SWCLK)', 'DEBUG_JTCK-SWCLK', 'SWCLK', '書き込み・デバッグ'),
    # 表示・入力
    ('PE0',  'GPIO_Output', 'LED_FRONT', '前の LED(D98。2026-10-31。2026-11-26 に PB3 から PE0 へ。PB3 を IMU_INT にしたため)'),
    ('PC8',  'GPIO_Output', 'LED_MODE0', 'モード ビット0(2026-11-27 に PA0 から。LED のある後ろを向いた辺)'),
    ('PA15(JTDI)', 'GPIO_Output', 'LED_MODE1', 'モード ビット1(2026-11-27 に PA1 から)'),
    ('PC10', 'GPIO_Output', 'LED_MODE2', 'モード ビット2(2026-11-27 に PA2 から)'),
    # 壁の表示 LED と状態の LED(2026-11-27、ユーザー: あまったピンを LED に)。壁の表示は前を向いた辺のピン
    ('PA0',  'GPIO_Output', 'SPARE_PA0', '使わない(2026-11-30 に壁の表示 LED をやめた)'),
    ('PA1',  'GPIO_Output', 'LED_STATUS1', '状態の LED 1(D115。2026-11-30 に PC12 から)'),
    ('PA2',  'GPIO_Output', 'LED_WALL_R',  '壁の表示 R(D112)'),
    ('PC13', 'GPIO_Output', 'SPARE_PC13', '使わない(2026-11-30 に壁の表示 LED をやめた)'),
    ('PC11', 'GPIO_Output', 'LED_STATUS0', '状態の LED 0(D114、前の LED の左)'),
    ('PC12', 'GPIO_Output', 'WALL_LED_FR', '壁センサの発光 FR(2026-11-30 に状態の LED 1 から)'),
    ('PD12', 'GPIO_Output', 'LED_NUM0',  'ナンバー ビット0(2026-11-27 に PA3 から。LED のある後ろを向いた辺のピン)'),
    ('PD11', 'GPIO_Output', 'LED_NUM1',  'ナンバー ビット1(2026-11-27 に PB10 から)'),
    ('PB12', 'GPIO_Output', 'LED_NUM2',  'ナンバー ビット2'),
    ('PB13', 'GPIO_Output', 'LED_NUM3',  'ナンバー ビット3'),
    ('PC14-OSC32_IN(OSC32_IN)', 'GPIO_Input', 'SW', 'スイッチ'),
    # 発振子(HSE)10MHz、CSTNE10M0G52A000R0(2026-10-29。MK3 と同じ仕様。2026-11-26 に Z から A へ。それまでは付けず HSI)
    ('PH0-OSC_IN(PH0)', 'RCC_OSC_IN',  'OSC_IN',  '発振子(HSE)'),
    ('PH1-OSC_OUT(PH1)', 'RCC_OSC_OUT', 'OSC_OUT', '発振子(HSE)'),
]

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
