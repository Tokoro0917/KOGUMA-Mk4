/*
 * test_battery_guard.c
 * 電池が少ないまま置かれたときの守り(sys/battery_guard.c)の PC 上でのテスト。実機がなくても動く(2026-12-03)
 *
 * ビルドと実行(このフォルダで):  make
 *
 * ■ しくみ
 * battery_guard.c が使う関数(時計・電池の電圧・電流の制御・ファン・コマンド・ブザー・マイコンを止める)を、ここで仮に作る。
 *   - 時計は s_now_ms。timebase_wait_ms() は、その時間だけ進める
 *   - マイコンを止める scheduler_sleep_forever() は、呼ばれた回数を数えるだけ(本物は戻らない)
 *
 * ■ テストの内容
 *   1. 止まっていて電池が低くても、60 秒たつまでは止めない。60 秒たったら、3 回鳴らして止める
 *   2. 電池の電圧が途中で戻ったら、数え直す
 *   3. モーターが動いている・ファンが回っている・BLE で PC とつながっているあいだは、止めない
 *   4. 電池が下限ちょうど(BATTERY_LOW_V)なら止めない
 *   5. battery_guard_sleep(1) は 1 回だけ鳴らして止める(ウォッチドッグで起きたとき。app.c)
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "config/robot_params.h"
#include "ctrl/current_ctrl.h"
#include "sys/battery_guard.h"

/* ---------------------------------------------------------------------------
 * テスト結果の数え方
 * ------------------------------------------------------------------------- */

static int s_fail_count = 0;

/* ok が false なら失敗として数え、message を表示する */
static void check(bool ok, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s\n", message);
  }
}

/* ---------------------------------------------------------------------------
 * battery_guard.c が使う関数の仮のもの
 * ------------------------------------------------------------------------- */

static uint32_t s_now_ms = 0;
static float s_battery_v = 12.0f;
static current_ctrl_mode_t s_motor_mode = CURRENT_CTRL_OFF;
static float s_fan_v = 0.0f;
static bool s_link_up = false;
static int s_beep_count = 0;
static int s_sleep_count = 0;

uint32_t timebase_get_ms(void)
{
  return s_now_ms;
}
void timebase_wait_ms(uint32_t wait_ms)
{
  s_now_ms = s_now_ms + wait_ms;
}
float current_get_battery_v(void)
{
  return s_battery_v;
}
current_ctrl_mode_t current_ctrl_get_mode(void)
{
  return s_motor_mode;
}
void current_ctrl_stop(void)
{
  s_motor_mode = CURRENT_CTRL_OFF;
}
float fan_get_voltage(void)
{
  return s_fan_v;
}
void fan_stop(void)
{
  s_fan_v = 0.0f;
}
bool cmd_is_link_up(void)
{
  return s_link_up;
}
void buzzer_beep(uint32_t frequency_hz, uint32_t length_ms)
{
  (void)frequency_hz;
  (void)length_ms;
  s_beep_count = s_beep_count + 1;
}
void scheduler_sleep_forever(void)
{
  s_sleep_count = s_sleep_count + 1;
}

/* ---------------------------------------------------------------------------
 * テスト
 * ------------------------------------------------------------------------- */

/* 仮の状態を「止まっていて、電池はふつう」に戻す。前のテストの「低くなった時刻」も消すため、電池をふつうにして 1 回呼ぶ */
static void reset_state(void)
{
  s_battery_v = 12.0f;
  s_motor_mode = CURRENT_CTRL_OFF;
  s_fan_v = 0.0f;
  s_link_up = false;
  battery_guard_update();
  s_beep_count = 0;
  s_sleep_count = 0;
}

/* elapsed_ms のあいだ、10ms ごとに battery_guard_update() を呼ぶ(ui_wait_ms の代わり) */
static void run_for_ms(uint32_t elapsed_ms)
{
  uint32_t end_ms = s_now_ms + elapsed_ms;
  while (s_now_ms < end_ms) {
    battery_guard_update();
    s_now_ms = s_now_ms + 10;
  }
}

/* 1. 60 秒たつまでは止めない。たったら 3 回鳴らして止める */
static void test_sleep_after_time(void)
{
  printf("1. 電池が低いまま 60 秒で止める\n");
  reset_state();
  s_battery_v = 10.9f;
  run_for_ms(BATTERY_SLEEP_AFTER_MS - 100);
  check(s_sleep_count == 0, "60 秒たつ前に止めた");
  run_for_ms(200);
  check(s_sleep_count == 1, "60 秒たっても止めなかった");
  check(s_beep_count == 3, "3 回鳴らさなかった");
}

/* 2. 電圧が途中で戻ったら数え直す */
static void test_restart_when_recovered(void)
{
  printf("2. 電圧が戻ったら数え直す\n");
  reset_state();
  s_battery_v = 10.9f;
  run_for_ms(BATTERY_SLEEP_AFTER_MS / 2);
  s_battery_v = 11.5f;
  run_for_ms(100);
  s_battery_v = 10.9f;
  run_for_ms(BATTERY_SLEEP_AFTER_MS - 100);
  check(s_sleep_count == 0, "戻ったのに数え直さなかった");
  run_for_ms(200);
  check(s_sleep_count == 1, "数え直したあと 60 秒で止めなかった");
}

/* 3. モーター・ファン・BLE のどれかが動いているあいだは止めない */
static void test_not_while_busy(void)
{
  printf("3. モーター・ファン・BLE が動いているあいだは止めない\n");
  reset_state();
  s_battery_v = 10.9f;
  s_motor_mode = CURRENT_CTRL_CURRENT;
  run_for_ms(BATTERY_SLEEP_AFTER_MS * 2);
  check(s_sleep_count == 0, "モーターが動いているのに止めた");

  reset_state();
  s_battery_v = 10.9f;
  s_fan_v = 6.0f;
  run_for_ms(BATTERY_SLEEP_AFTER_MS * 2);
  check(s_sleep_count == 0, "ファンが回っているのに止めた");

  reset_state();
  s_battery_v = 10.9f;
  s_link_up = true;
  run_for_ms(BATTERY_SLEEP_AFTER_MS * 2);
  check(s_sleep_count == 0, "BLE でつながっているのに止めた");
  s_link_up = false;
  run_for_ms(BATTERY_SLEEP_AFTER_MS + 100);
  check(s_sleep_count == 1, "BLE が切れてから 60 秒で止めなかった");
}

/* 4. 下限ちょうどなら止めない */
static void test_not_at_limit(void)
{
  printf("4. 下限ちょうどなら止めない\n");
  reset_state();
  s_battery_v = BATTERY_LOW_V;
  run_for_ms(BATTERY_SLEEP_AFTER_MS * 2);
  check(s_sleep_count == 0, "下限ちょうどで止めた");
}

/* 5. ウォッチドッグで起きたときは 1 回だけ鳴らして止める */
static void test_sleep_again(void)
{
  printf("5. battery_guard_sleep(1) は 1 回鳴らして止める\n");
  reset_state();
  battery_guard_sleep(1);
  check(s_beep_count == 1, "1 回鳴らさなかった");
  check(s_sleep_count == 1, "止めなかった");
}

int main(void)
{
  test_sleep_after_time();
  test_restart_when_recovered();
  test_not_while_busy();
  test_not_at_limit();
  test_sleep_again();
  if (s_fail_count > 0) {
    printf("test_battery_guard: 失敗 %d\n", s_fail_count);
    return 1;
  }
  printf("test_battery_guard: すべて成功\n");
  return 0;
}
