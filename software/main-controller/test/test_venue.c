/*
 * test_venue.c
 * 会場で合わせるもの（sys/venue.c。モード7 No.2〜5）の PC 上でのテスト。実機がなくても動く（2026-12-25）
 *
 * ビルドと実行（このフォルダで）:  make
 *
 * 壁センサ（drv/wall.c）・Flash（sys/flash.c）・LED・時計は、ここで仮に作る。倍率と目標を使う ctrl/wall_ctrl.c は本物。
 *   1. No.2：測った値から倍率を決めて、使い始め、保存する
 *   2. No.3：左右の値を壁制御の目標にする。No.2 で測った値の表示は変わらない
 *   3. No.4：左前・右前の値を、取り違えずに前壁合わせの目標にする。No.2 で測った値の表示は変わらない
 *   4. 壁が読めないときは、目標を変えず、保存もしない
 *   5. 電源を入れ直すと、保存した倍率と 2 つの目標を使う
 *   6. No.5：倍率と 2 つの目標を元に戻して、保存する
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "ctrl/wall_ctrl.h"
#include "drv/led.h"
#include "drv/timebase.h"
#include "drv/wall.h"
#include "sys/flash.h"
#include "sys/output.h"
#include "sys/ui.h"
#include "sys/venue.h"

static int s_fail_count = 0;

/* ok が false なら失敗として数え、message を表示する */
static void check(bool ok, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s\n", message);
  }
}

/* 2 つの値がほぼ同じか */
static bool near_value(float a, float b)
{
  return fabsf(a - b) < 0.01f;
}

/* ---- 仮の壁センサ（左前 = 受光 1、右 = 受光 2、左 = 受光 3、右前 = 受光 4） ---- */
static int32_t s_fake_front_left = 0;
static int32_t s_fake_left = 0;
static int32_t s_fake_right = 0;
static int32_t s_fake_front_right = 0;

int32_t wall_get_lit_minus_dark(int num)
{
  if (num == 1) {
    return s_fake_front_left;
  }
  if (num == 2) {
    return s_fake_right;
  }
  if (num == 3) {
    return s_fake_left;
  }
  if (num == 4) {
    return s_fake_front_right;
  }
  return 0;
}

/* 仮の壁センサの値を決める（左前・左・右・右前の順） */
static void set_sensors(int32_t front_left, int32_t left, int32_t right, int32_t front_right)
{
  s_fake_front_left = front_left;
  s_fake_left = left;
  s_fake_right = right;
  s_fake_front_right = front_right;
}

/* ---- 仮の Flash（覚えておくだけ） ---- */
static sensor_scale_t s_flash_scale = {1.0f, 1.0f, 1.0f, 1.0f};
static wall_reference_t s_flash_wall = {false, 0.0f, 0.0f};
static front_reference_t s_flash_front = {false, 0.0f, 0.0f};
static int s_save_count = 0;

bool flash_save_sensor_scale(sensor_scale_t scale)
{
  s_flash_scale = scale;
  s_save_count = s_save_count + 1;
  return true;
}
sensor_scale_t flash_load_sensor_scale(void)
{
  return s_flash_scale;
}
bool flash_save_wall_reference(wall_reference_t reference)
{
  s_flash_wall = reference;
  s_save_count = s_save_count + 1;
  return true;
}
wall_reference_t flash_load_wall_reference(void)
{
  return s_flash_wall;
}
bool flash_save_front_reference(front_reference_t front_reference)
{
  s_flash_front = front_reference;
  s_save_count = s_save_count + 1;
  return true;
}
front_reference_t flash_load_front_reference(void)
{
  return s_flash_front;
}
bool flash_save_venue_values(sensor_scale_t scale, wall_reference_t reference, front_reference_t front_reference)
{
  s_flash_scale = scale;
  s_flash_wall = reference;
  s_flash_front = front_reference;
  s_save_count = s_save_count + 1;
  return true;
}

/* ---- 仮の LED・時計・操作・出力 ---- */
static int s_ok_count = 0;     /* 「うまくいった」を出した回数 */
static int s_error_count = 0;  /* 「できなかった」を出した回数 */

void led_set(uint8_t num, bool on)
{
  (void)num;  /* 使わない引数。警告が出ないように書いておく */
  (void)on;
}
void timebase_wait_ms(uint32_t ms)
{
  (void)ms;
}
void ui_wait_ms(uint32_t wait_ms)
{
  (void)wait_ms;
}
void ui_all_off(void)
{
}
void ui_signal_ok(void)
{
  s_ok_count = s_ok_count + 1;
}
void ui_signal_error(void)
{
  s_error_count = s_error_count + 1;
}
void output_block_start(void)
{
}
void output_block_end(const char *kind)
{
  printf("#END %s\r\n", kind);
}

/* ---- テスト ---- */

/* venue_print() の出力に、text の行があるか。出力をいったんファイルに書いて調べる */
static bool print_has(const char *text)
{
  fflush(stdout);
  FILE *file = tmpfile();
  FILE *screen = stdout;
  stdout = file;  /* printf の行き先を、しばらくファイルにする */
  venue_print();
  stdout = screen;
  rewind(file);
  char line[200];
  bool found = false;
  while (fgets(line, sizeof(line), file) != NULL) {
    if (strstr(line, text) != NULL) {
      found = true;
    }
  }
  fclose(file);
  return found;
}

/* 1. No.2：倍率。区画の境目で測った値が、家の値の 1.1・0.9・1.2・0.8 倍だったとする */
static void test_scale(void)
{
  printf("[1] No.2 倍率合わせ\n");
  set_sensors(WALL_HOME_EDGE_FRONT_LEFT * 1.1f, WALL_HOME_EDGE_LEFT * 0.9f, WALL_HOME_EDGE_RIGHT * 1.2f,
              WALL_HOME_EDGE_FRONT_RIGHT * 0.8f);
  venue_measure_scale_run();
  sensor_scale_t scale = wall_ctrl_get_sensor_scale();
  check(fabsf(scale.front_left - 1.1f) < 0.01f && fabsf(scale.left - 0.9f) < 0.01f && fabsf(scale.right - 1.2f) < 0.01f
        && fabsf(scale.front_right - 0.8f) < 0.01f, "4 つの倍率が、測った値 ÷ 家の値になる");
  check(near_value(s_flash_scale.front_left, scale.front_left) && near_value(s_flash_scale.front_right, scale.front_right),
        "使い始めた倍率を保存する");
  check(s_ok_count == 1 && s_error_count == 0, "「うまくいった」を出す");
}

/* No.2 で測った値が、表示に残っているか */
static bool scale_measurement_is_kept(void)
{
  char text[40];
  int32_t edge_left = WALL_HOME_EDGE_LEFT * 0.9f;
  snprintf(text, sizeof(text), ",%.1f,%.1f", (float)edge_left, (float)WALL_HOME_EDGE_LEFT);
  return print_has(text);
}

/* 2・3. No.3・4：区画の中心で測って、目標にする */
static void test_references(void)
{
  printf("[2] No.3 壁制御の目標\n");
  check(scale_measurement_is_kept(), "No.2 で測った値を出す");
  set_sensors(0, 1400, 900, 0);
  venue_measure_reference_run();
  wall_reference_t wall = wall_ctrl_get_wall_reference();
  check(wall.is_set && near_value(wall.left, 1400.0f) && near_value(wall.right, 900.0f), "左右の値が目標になる");
  check(s_flash_wall.is_set && near_value(s_flash_wall.left, 1400.0f), "壁制御の目標を保存する");
  check(scale_measurement_is_kept(), "No.3 のあとも、No.2 で測った値はそのまま");

  printf("[3] No.4 前壁合わせの目標\n");
  set_sensors(3100, 1500, 950, 3250);
  venue_measure_front_reference_run();
  front_reference_t front = wall_ctrl_get_front_reference();
  check(front.is_set && near_value(front.front_left, 3100.0f) && near_value(front.front_right, 3250.0f),
        "左前・右前の値が、取り違えずに目標になる");
  check(s_flash_front.is_set && near_value(s_flash_front.front_left, 3100.0f), "前壁合わせの目標を保存する");
  check(scale_measurement_is_kept(), "No.4 のあとも、No.2 で測った値はそのまま");
  check(near_value(wall_ctrl_get_wall_reference().left, 1400.0f), "No.4 は、壁制御の目標を変えない");
  check(fabsf(wall_ctrl_get_front_distance_error()) < 0.1f && fabsf(wall_ctrl_get_front_angle_error()) < 0.1f,
        "測ったところでは、前壁合わせのずれが 0");
  check(s_ok_count == 3 && s_error_count == 0, "どちらも「うまくいった」を出す");
}

/* 4. 壁が読めないときは、何も変えない */
static void test_no_wall(void)
{
  printf("[4] 壁が読めないときは、目標を変えない\n");
  int save_count = s_save_count;
  set_sensors(3000, 100, 950, 3000);  /* 左の壁がない */
  venue_measure_reference_run();
  venue_measure_front_reference_run();
  set_sensors(0, 1500, 950, 0);  /* 前の壁がない */
  venue_measure_front_reference_run();
  set_sensors(0, 0, 0, 0);  /* 何もない。倍率が小さすぎる */
  venue_measure_scale_run();
  check(s_error_count == 4 && s_save_count == save_count, "「できなかった」を出して、保存しない");
  check(near_value(wall_ctrl_get_wall_reference().left, 1400.0f)
        && near_value(wall_ctrl_get_front_reference().front_right, 3250.0f)
        && fabsf(wall_ctrl_get_sensor_scale().left - 0.9f) < 0.01f, "倍率と 2 つの目標は前のまま");
}

/* 5. 電源を入れ直すと、保存したものを使う。6. No.5 で元に戻す */
static void test_power_on_and_reset(void)
{
  printf("[5] 電源を入れ直す\n");
  sensor_scale_t scale = {1.0f, 1.0f, 1.0f, 1.0f};
  wall_reference_t wall = {false, 0.0f, 0.0f};
  front_reference_t front = {false, 0.0f, 0.0f};
  wall_ctrl_set_sensor_scale(scale);
  wall_ctrl_set_wall_reference(wall);
  wall_ctrl_set_front_reference(front);
  venue_init();
  check(fabsf(wall_ctrl_get_sensor_scale().right - 1.2f) < 0.01f, "保存した倍率を使う");
  check(wall_ctrl_get_wall_reference().is_set && near_value(wall_ctrl_get_wall_reference().right, 900.0f),
        "保存した壁制御の目標を使う");
  check(wall_ctrl_get_front_reference().is_set && near_value(wall_ctrl_get_front_reference().front_left, 3100.0f),
        "保存した前壁合わせの目標を使う");

  printf("[6] No.5 元に戻す\n");
  venue_reset_run();
  check(near_value(wall_ctrl_get_sensor_scale().left, 1.0f) && near_value(s_flash_scale.left, 1.0f), "倍率が 1 に戻る");
  check(!wall_ctrl_get_wall_reference().is_set && !s_flash_wall.is_set, "壁制御の目標が家の値に戻る");
  check(!wall_ctrl_get_front_reference().is_set && !s_flash_front.is_set, "前壁合わせの目標が家の値に戻る");
}

int main(void)
{
  test_scale();
  test_references();
  test_no_wall();
  test_power_on_and_reset();

  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗 %d 件\n", s_fail_count);
  return 1;
}
