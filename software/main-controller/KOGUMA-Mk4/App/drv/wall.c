/*
 * wall.c
 * 壁センサの AD 値の読み取り(ADC1 の injected の 4 本)と、発光の順番。
 * ToraNeko.Mk3 の App/drv/wall.c から(2026-11-28)。ToraNeko は TIM3 と DMA の連鎖で 4 回測っていたが、
 * MK4 は TIM1(モーターの PWM)の 20kHz で ADC1 を起動し、20kHz の処理で順番を進める(docs/software.md の 4.3)
 *
 * ■ 流れ(20kHz ごと)
 *   1. TIM1 の TRGO で、ADC1(壁センサ)と ADC2(電流)が同時に変換を始める
 *   2. ADC2 の割り込みで sys/scheduler.c が wall_read_adc() を呼ぶ。ADC1 も同じ時間で終わっているので、
 *      今の順番(s_phase)の値を読んで残す。順番 0 は 4 つとも「消灯」、順番 1〜4 は点けた発光の受光 1 つだけ
 *   3. 順番を 1 つ進めて、次の順番の発光を点ける(ほかは消す)。次の変換(50µs あと)まで点いているので、
 *      受光のアンプとフォトダイオード(帰還 2.2pF で約 15〜20µs で落ち着く)は間に合う
 * 1 つの発光が点いているのは 5 回に 1 回(50µs)なので、発光の平均の電流は小さい。
 * 2026-11-30 から発光を 1 個ずつ点ける(それまでは対角の 2 個ずつ)。順番の数は同じ 5 つなので、4kHz のまま。
 *
 * ■ ピン
 *   発光: FL = PB5、R = PB4、L = PB3、FR = PC12(NJW4615A の PWM の端子。H で点く)
 *   受光: FL = PC3(IN13)、L = PC1(IN11)、R = PC2(IN12)、FR = PC0(IN10)。ADC1 の injected の順番 1〜4(FL と FR のピンは 2026-11-30 に入れかえた。基板の線が交差しないように)
 */
#include "drv/wall.h"

#include "adc.h"
#include "drv/current.h"
#include "main.h"

#define PHASE_COUNT 5  /* 順番の数(20kHz の 5 回 = 4kHz で 1 巡) */

/* 受光の値(添字 0〜3 = 受光の番号 1〜4: FL・R・L・FR)。割り込みの中で書き換えるので volatile */
static volatile uint16_t s_dark[WALL_SENSOR_COUNT];
static volatile uint16_t s_lit[WALL_SENSOR_COUNT];
static volatile int s_phase = 0;              /* 今終わった変換の順番(0〜4) */
static volatile uint32_t s_cycle_count = 0;   /* 1 巡した回数 */

/* 発光を 1 つ点ける・消す。num は受光と同じ番号(1 = FL、2 = R、3 = L、4 = FR)。0 なら全部消す */
static void set_led(int num)
{
  if (num == 1) {
    HAL_GPIO_WritePin(WALL_LED_FL_GPIO_Port, WALL_LED_FL_Pin, GPIO_PIN_SET);
  } else {
    HAL_GPIO_WritePin(WALL_LED_FL_GPIO_Port, WALL_LED_FL_Pin, GPIO_PIN_RESET);
  }
  if (num == 2) {
    HAL_GPIO_WritePin(WALL_LED_R_GPIO_Port, WALL_LED_R_Pin, GPIO_PIN_SET);
  } else {
    HAL_GPIO_WritePin(WALL_LED_R_GPIO_Port, WALL_LED_R_Pin, GPIO_PIN_RESET);
  }
  if (num == 3) {
    HAL_GPIO_WritePin(WALL_LED_L_GPIO_Port, WALL_LED_L_Pin, GPIO_PIN_SET);
  } else {
    HAL_GPIO_WritePin(WALL_LED_L_GPIO_Port, WALL_LED_L_Pin, GPIO_PIN_RESET);
  }
  if (num == 4) {
    HAL_GPIO_WritePin(WALL_LED_FR_GPIO_Port, WALL_LED_FR_Pin, GPIO_PIN_SET);
  } else {
    HAL_GPIO_WritePin(WALL_LED_FR_GPIO_Port, WALL_LED_FR_Pin, GPIO_PIN_RESET);
  }
}

/* 起動時に 1 回だけ呼ぶ。ADC1 を校正して、injected の変換(TIM1 の TRGO で始まる)を待つようにする。
 * TIM1 を動かす前(motor_init() の前)に呼ぶ。ADC1 の割り込みは使わない(ADC2 の割り込みの中で読む) */
void wall_init(void)
{
  set_led(0);
  s_phase = 0;
  HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED);
  HAL_ADCEx_InjectedStart(&hadc1);
}

/* 発光を全部消す。マイコンを止める前(sys/scheduler.c の scheduler_sleep_forever())に、20kHz の処理を止めてから呼ぶ
 * (止めたあとはピンがそのまま残るので、点いたままにならないように) */
void wall_all_leds_off(void)
{
  set_led(0);
}

/* 受光 num(1〜4)の、今の変換の値を読む。
 * ADC1 の順番 1〜4 は FL・L・R・FR なので、受光の番号(FL・R・L・FR)から順番を選ぶ */
static uint16_t read_sensor(int num)
{
  if (num == 1) {
    return LL_ADC_INJ_ReadConversionData12(ADC1, LL_ADC_INJ_RANK_1);  /* 1: FL */
  } else if (num == 2) {
    return LL_ADC_INJ_ReadConversionData12(ADC1, LL_ADC_INJ_RANK_3);  /* 2: R */
  } else if (num == 3) {
    return LL_ADC_INJ_ReadConversionData12(ADC1, LL_ADC_INJ_RANK_2);  /* 3: L */
  }
  return LL_ADC_INJ_ReadConversionData12(ADC1, LL_ADC_INJ_RANK_4);    /* 4: FR */
}

/* 20kHz の処理から呼ぶ(割り込みの中)。今の順番の値を読み、順番を進めて次の発光にする。
 * 順番 4(最後の発光)を読み終えたとき true を返す(sys/scheduler.c がそこで 4kHz の処理を起こす) */
bool wall_read_adc(void)
{
  bool cycle_done = false;
  LL_ADC_ClearFlag_JEOS(ADC1);

  if (s_phase == 0) {
    /* 全部消していたとき: 4 つとも「消灯」の値 */
    for (int i = 0; i < WALL_SENSOR_COUNT; i++) {
      s_dark[i] = read_sensor(i + 1);
    }
  } else {
    /* 順番 1〜4: 点けていた発光と同じ番号の受光だけを「点灯」の値にする */
    s_lit[s_phase - 1] = read_sensor(s_phase);
    if (s_phase == PHASE_COUNT - 1) {
      cycle_done = true;
      s_cycle_count = s_cycle_count + 1;
    }
  }

  /* 次の順番へ。次の変換のあいだの発光にする(順番 1〜4 は同じ番号の発光、順番 0 は全部消す) */
  int next_phase = s_phase + 1;
  if (next_phase >= PHASE_COUNT) {
    next_phase = 0;
  }
  set_led(next_phase);
  s_phase = next_phase;
  return cycle_done;
}

/* num(1〜4)が範囲の中なら、配列の添字(0〜3)にする。範囲の外なら -1 */
static int to_index(int num)
{
  if (num < 1 || num > WALL_SENSOR_COUNT) {
    return -1;
  }
  return num - 1;
}

/* 受光 num の、自分の発光を点けたときの値 */
uint16_t wall_get_lit(int num)
{
  int index = to_index(num);
  if (index < 0) {
    return 0;
  }
  return s_lit[index];
}

/* 受光 num の、全部消したときの値 */
uint16_t wall_get_dark(int num)
{
  int index = to_index(num);
  if (index < 0) {
    return 0;
  }
  return s_dark[index];
}

/* 受光 num の、点けたときの値 − 消したときの値 */
int32_t wall_get_lit_minus_dark(int num)
{
  int32_t lit = wall_get_lit(num);
  int32_t dark = wall_get_dark(num);
  return lit - dark;
}

/* 電池の電圧 [V](ToraNeko の名前を残した) */
float wall_get_battery_v(void)
{
  return current_get_battery_v();
}

/* 1 巡した回数 */
uint32_t wall_get_cycle_count(void)
{
  return s_cycle_count;
}
