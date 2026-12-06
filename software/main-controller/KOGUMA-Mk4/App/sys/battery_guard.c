/*
 * battery_guard.c
 * 電池が少ないまま置かれたときの守り。MK4 で足したもの(2026-12-03。docs/review_2026-12-03_power.md の 4 の 5)
 *
 * 電池が下限(BATTERY_LOW_V)より低いと走らないようにしているが(app.c・ui.c)、電源を入れたままにすると、
 * 3.3V の部品(マイコン・エンコーダ・アンプなど)が電流を使い続け、電池が空になるまで減っていく(リポが傷む)。
 * そこで、止まっているあいだ(ui_wait_ms)に電池を見て、
 *   1. モーター・ファンが止まっていて、BLE で PC ともつながっていないのに、
 *      電池が下限より低いまま BATTERY_SLEEP_AFTER_MS(60 秒)たったら
 *   2. ブザーを 3 回鳴らして、マイコンを止める(sys/scheduler.c の scheduler_sleep_forever())
 *   3. 約 2 分後にウォッチドッグのリセットで起きる。電池がまだ低ければ、短く 1 回鳴らしてまた止める(app.c)
 * なので、電源を切るまで、約 2 分ごとに 1 回鳴る。
 *
 * 止めているあいだも、エンコーダ・アンプには電流が流れる(回路では切れない)ので、
 * 電池から出る電流は約 0.07A から約 0.03A に減るだけ。ブザーで気づいたら、電源のスイッチ(SW1)を切る。
 * ブザーを鳴らさない設定(set buzzer.mute 1)のときは、鳴らさずに止める。
 */
#include "sys/battery_guard.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "config/robot_params.h"
#include "ctrl/current_ctrl.h"
#include "drv/buzzer.h"
#include "drv/current.h"
#include "drv/fan.h"
#include "drv/timebase.h"
#include "sys/cmd.h"
#include "sys/scheduler.h"

#define BEEP_LOW_BATTERY_HZ 1500  /* 知らせる音の高さ [Hz] */
#define BEEP_LOW_BATTERY_MS 300   /* 1 回の長さ [ms] */
#define BEEP_GAP_MS         200   /* 音と音のあいだ [ms] */
#define SEND_WAIT_MS        50    /* シリアルの文字を送り終えるのを待つ [ms] */

static bool s_is_low = false;         /* 前に見たとき、止まっていて電池が低かったか */
static uint32_t s_low_since_ms = 0;   /* 低くなった時刻 [ms] */

/* モーター・ファンが止まっていて、BLE で PC ともつながっていなければ true。
 * 走っているあいだは電流で電池の電圧が下がるので、止まっているときだけ見る。
 * PC とつながっていれば人がそばにいる(ログを送っている途中かもしれない)ので、止めない */
static bool is_resting(void)
{
  if (current_ctrl_get_mode() != CURRENT_CTRL_OFF) {
    return false;
  }
  if (fan_get_voltage() > 0.0f) {
    return false;
  }
  if (cmd_is_link_up()) {
    return false;
  }
  return true;
}

/* 止まっているあいだ(ui_wait_ms)にくり返し呼ぶ。止まっていて電池が低いまま BATTERY_SLEEP_AFTER_MS たったら、
 * 3 回鳴らしてマイコンを止める(戻らない)。走り出したり、電池の電圧が戻ったりしたら、数え直す */
void battery_guard_update(void)
{
  if (!is_resting() || current_get_battery_v() >= BATTERY_LOW_V) {
    s_is_low = false;
    return;
  }
  if (!s_is_low) {
    s_is_low = true;
    s_low_since_ms = timebase_get_ms();
    return;
  }
  if (timebase_get_ms() - s_low_since_ms >= BATTERY_SLEEP_AFTER_MS) {
    battery_guard_sleep(3);
  }
}

/* モーター・ファンを止め、ブザーを beep_count 回鳴らして、マイコンを止める。戻らない */
void battery_guard_sleep(int beep_count)
{
  printf("Battery low (%.2f V). Sleeping. Turn the power switch off\r\n", current_get_battery_v());
  current_ctrl_stop();
  fan_stop();
  for (int i = 0; i < beep_count; i++) {
    buzzer_beep(BEEP_LOW_BATTERY_HZ, BEEP_LOW_BATTERY_MS);
    timebase_wait_ms(BEEP_LOW_BATTERY_MS + BEEP_GAP_MS);
  }
  timebase_wait_ms(SEND_WAIT_MS);
  scheduler_sleep_forever();
}
