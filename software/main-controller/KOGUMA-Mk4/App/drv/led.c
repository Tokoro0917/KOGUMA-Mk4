/*
 * led.c
 * LED の点灯・消灯(ToraNeko.Mk3 の App/drv/led.c から。MK4 のピンにして、状態・前の LED を足した)
 *
 * ■ 表示の LED 7 個(2026-12-03 から)
 * LED ドライバ LP5009(U8。TI、データシート SLVSEH2B)に I2C1 で書いて点ける。
 * LP5009 の OUT0〜OUT6 に LED1〜LED7 がこの順でつながっている(LED の + は 3.3V、− が OUTx。OUTx が電流を吸うと点く)。
 * 電流は基板の R102 47kΩ で決まる(105 × 0.7V ÷ 47kΩ ≒ 1.6mA。どの LED も同じ)。
 * 1 個を点ける・消すのは、その LED の明るさのレジスタ(OUTx_COLOR)に 255 か 0 を書くだけ。
 *
 * I2C で 1 回書くのに約 0.1ms かかり、書き終わるまで待つ。そのため、
 * - led_set() はメインの処理からだけ呼ぶ(20kHz・4kHz の割り込みの中からは呼ばない。今もどこからも呼んでいない)
 * - 前に書いた点灯・消灯を覚えておき、変わったときだけ書く(ui.c などは同じ値を何度も書くため)
 *
 * ■ 状態の LED・前の LED は、今までどおりマイコンのピンで点ける(ピン名は Core/Inc/main.h)
 */
#include "drv/led.h"

#include "i2c.h"
#include "main.h"

/* LP5009 の I2C のアドレス。ADDR0・ADDR1 をどちらも GND にしているので、7 ビットのアドレスは 0x14(データシートの表 8-2)。
 * HAL には、これを 2 倍した値(0x28)を渡す決まり(I2C で送るときは、アドレスのうしろに読み書きの 1 ビットが付くため) */
#define LP5009_I2C_ADDRESS   0x28

/* LP5009 のレジスタの番号(データシートの 8.6 章) */
#define REG_DEVICE_CONFIG0   0x00   /* Chip_EN(動かす・止める) */
#define REG_OUT0_COLOR       0x0B   /* OUT0 の明るさ。OUT1 は 0x0C、OUT2 は 0x0D … と 1 つずつ続く */

/* DEVICE_CONFIG0 に書く値。0x40 = Chip_EN(下から 7 番目の桁)だけを 1 にした値 = LP5009 を動かす。
 * 電源を入れたときは 0(止まっている。LED は全部消えている) */
#define CHIP_ENABLE_VALUE    0x40

#define LED_BRIGHT_ON        255    /* 点けるときの明るさ(いちばん明るい) */
#define LED_BRIGHT_OFF       0      /* 消すときの明るさ */
#define I2C_TIMEOUT_MS       2      /* I2C で 1 回書くのを待つ長さの上限 [ms](ふつうは約 0.1ms で終わる) */
#define LP5009_START_WAIT_MS 1      /* 電源が入ってから、I2C で話しかけてよくなるまでの待ち [ms](データシートは 0.5ms) */

/* 表示の LED の今の点灯(true なら点いている)。添字は LED の番号 1〜7(0 は使わない) */
static bool s_led_on[LED_COUNT + 1];

/* LP5009 が I2C に応えたか(起動のときに確かめる) */
static bool s_driver_ok = false;

/* LP5009 のレジスタ reg に 1 バイト value を書く。書けたら true */
static bool lp5009_write(uint8_t reg, uint8_t value)
{
  HAL_StatusTypeDef result = HAL_I2C_Mem_Write(&hi2c1, LP5009_I2C_ADDRESS, reg, I2C_MEMADD_SIZE_8BIT,
                                               &value, 1, I2C_TIMEOUT_MS);
  if (result == HAL_OK) {
    return true;
  }
  return false;
}

/* 表示の LED 1 個の明るさを LP5009 に書く。num は 1〜7。LED1 は OUT0、LED2 は OUT1 … と 1 つずれてつながっている */
static void write_led(uint8_t num, bool on)
{
  uint8_t reg = REG_OUT0_COLOR + (num - 1);
  uint8_t value = LED_BRIGHT_OFF;
  if (on) {
    value = LED_BRIGHT_ON;
  }
  lp5009_write(reg, value);
  s_led_on[num] = on;
}

/* true なら点ける(H)、false なら消す(L)の、ピンに書く値にする */
static GPIO_PinState pin_state(bool on)
{
  if (on) {
    return GPIO_PIN_SET;
  }
  return GPIO_PIN_RESET;
}

/* 起動時に呼ぶ。LP5009 を動かし、LED を全部消しておく */
void led_init(void)
{
  HAL_Delay(LP5009_START_WAIT_MS);
  s_driver_ok = lp5009_write(REG_DEVICE_CONFIG0, CHIP_ENABLE_VALUE);
  /* 覚えている値に関係なく、7 個とも消す(書く) */
  for (uint8_t num = 1; num <= LED_COUNT; num++) {
    write_led(num, false);
  }
  led_set_status0(false);
  led_set_status1(false);
  led_set_front(false);
}

/* LP5009 が起動のときに I2C に応えたら true(app.c が起動のときに表示する) */
bool led_driver_is_ok(void)
{
  return s_driver_ok;
}

/* 表示 LED を 1 個点ける／消す。num は 1〜7(drv/led.h の先頭の並び)。on が true なら点灯 */
void led_set(uint8_t num, bool on)
{
  if (num < 1 || num > LED_COUNT) {
    return;  /* 1〜7 以外は何もしない */
  }
  if (s_led_on[num] == on) {
    return;  /* 今と同じなので書かない */
  }
  write_led(num, on);
}

/* 表示 LED を全部消す */
void led_all_off(void)
{
  for (uint8_t num = 1; num <= LED_COUNT; num++) {
    led_set(num, false);
  }
}

/* 状態の LED 0(D114、前の LED の左。PB12。2026-12-03 に PA2 から) */
void led_set_status0(bool on)
{
  HAL_GPIO_WritePin(LED_STATUS0_GPIO_Port, LED_STATUS0_Pin, pin_state(on));
}

/* 状態の LED 1(D115、前の LED の右。PA3。2026-12-03 に PA1 から) */
void led_set_status1(bool on)
{
  HAL_GPIO_WritePin(LED_STATUS1_GPIO_Port, LED_STATUS1_Pin, pin_state(on));
}

/* 前の LED(D98。PA4。2026-12-03 に PE0 から)。今は使っていない(起動のときに消すだけ) */
void led_set_front(bool on)
{
  HAL_GPIO_WritePin(LED_FRONT_GPIO_Port, LED_FRONT_Pin, pin_state(on));
}
