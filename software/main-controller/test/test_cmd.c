/*
 * test_cmd.c
 * コマンド(App/sys/cmd.c)と、コマンドで変える値の表・保存(App/sys/params.c)の PC のテスト。MK4 で足したもの(2026-11-28)
 *
 * 受信バッファ(drv/uart.c)の代わりに文字列を渡し、printf で出た返事をファイルに受けて調べる。Flash は配列。
 *   [1] status・知らないコマンド
 *   [2] set・get params・範囲の外・知らない名前
 *   [3] save と読み込み(Flash に書いて、電源を入れ直したことにして読む。壊れた保存は読まない)
 *   [4] run(モードの頼み、名前=値 はその 1 回だけ、走っているときは busy)
 *   [5] log の種類・log div
 *   [6] @link up・down、fw begin(止まっていればブートローダへ、走っていれば busy)
 */
#define _POSIX_C_SOURCE 200809L  /* fileno・dup を使うため(test_output.c と同じ) */

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "drv/boot.h"
#include "drv/buzzer.h"
#include "drv/current.h"
#include "drv/encoder.h"
#include "drv/flash_memory.h"
#include "drv/imu.h"
#include "drv/uart.h"
#include "ctrl/control.h"
#include "ctrl/current_ctrl.h"
#include "ctrl/run.h"
#include "maze/maze_map.h"
#include "sys/cmd.h"
#include "sys/failsafe.h"
#include "sys/goal.h"
#include "sys/log.h"
#include "sys/mode.h"
#include "sys/output.h"
#include "sys/params.h"
#include "sys/scheduler.h"

static int s_fail_count = 0;

static void check(bool ok, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s\n", message);
  }
}

/* ---- 仮の受信バッファ ---- */
static const char *s_input = "";
static int s_input_pos = 0;

bool uart_read_char(uint8_t *ch)
{
  if (s_input[s_input_pos] == '\0') {
    return false;
  }
  *ch = (uint8_t)s_input[s_input_pos];
  s_input_pos = s_input_pos + 1;
  return true;
}

/* ---- 仮の Flash(配列) ---- */
static uint32_t s_flash[3][FLASH_AREA_WORD_COUNT];

bool flash_memory_erase(flash_area_t area)
{
  for (int i = 0; i < FLASH_AREA_WORD_COUNT; i++) {
    s_flash[area][i] = FLASH_ERASED_WORD;
  }
  return true;
}

bool flash_memory_write_word(flash_area_t area, int index, uint32_t value)
{
  if (index < 0 || index >= FLASH_AREA_WORD_COUNT || s_flash[area][index] != FLASH_ERASED_WORD) {
    return false;  /* 消したあとにしか書けない */
  }
  s_flash[area][index] = value;
  return true;
}

uint32_t flash_memory_read_word(flash_area_t area, int index)
{
  return s_flash[area][index];
}

/* ---- そのほかの仮のもの ---- */
static int s_boot_count = 0;
static bool s_mute = false;
static float s_limit_mA = 0.0f;
static int s_log_print_count = 0;
static log_kind_t s_log_kind = LOG_KIND_RUN;
static bool s_failsafe_cleared = false;

void boot_enter_bootloader(void) { s_boot_count = s_boot_count + 1; }
void buzzer_set_mute(bool mute) { s_mute = mute; }
void current_ctrl_set_limit_mA(float limit_mA) { s_limit_mA = limit_mA; }
void control_set_use_estimated_speed(bool on) { (void)on; }
static bool s_spin_guard = false;
void control_set_spin_guard(bool on) { s_spin_guard = on; }
static float s_big90_post_mm = 0.0f;
void run_fast_set_turn_extra(run_fast_turn_t turn, float pre_mm, float post_mm)
{
  (void)pre_mm;
  if (turn == RUN_FAST_TURN_BIG90) {
    s_big90_post_mm = post_mm;
  }
}
/* ターンの滑りの係数(ctrl/run.c):受けた値を覚える */
static float s_slip_creep = 0.0f;
static float s_slip_angle = 0.0f;
void run_fast_set_slip(float creep, float slip_rad_per_mm_s2)
{
  s_slip_creep = creep;
  s_slip_angle = slip_rad_per_mm_s2;
}
float current_get_battery_v(void) { return 11.82f; }
static bool s_turn_heading_fix = false;
void run_set_turn_heading_fix(bool on) { s_turn_heading_fix = on; }
static bool s_heading_auto_reset = false;
void run_set_heading_auto_reset(bool on) { s_heading_auto_reset = on; }
static float s_gyro_scale = 0.0f;
void imu_set_gyro_scale(float scale) { s_gyro_scale = scale; }
/* stats のための仮の値 */
void scheduler_take_stats(scheduler_stats_t *stats)
{
  stats->tick_count = 4000;
  stats->busy_max_us = 61;
  stats->period_min_us = 249;
  stats->period_max_us = 251;
  stats->fast_count = 20000;
  stats->fast_busy_max_us = 7;
}
int32_t encoder_get_left_total(void) { return -1234; }
int32_t encoder_get_right_total(void) { return 5678; }
uint32_t encoder_get_left_error_count(void) { return 0; }
uint32_t encoder_get_right_error_count(void) { return 2; }
uint32_t imu_get_error_count(void) { return 0; }
float imu_get_angle_deg(void) { return 1.5f; }
float current_get_left_mA(void) { return 12.0f; }
float current_get_right_mA(void) { return -3.0f; }
uint32_t uart_get_rx_error_count(void) { return 0; }
uint32_t uart_get_rx_dropped_count(void) { return 0; }
uint32_t uart_get_dropped_count(void) { return 0; }
bool maze_map_is_visited(int x, int y) { (void)x; (void)y; return false; }
static bool s_failsafe_stopped = false;
bool failsafe_is_stopped(void) { return s_failsafe_stopped; }
void failsafe_clear(void) { s_failsafe_cleared = true; }
failsafe_reason_t failsafe_get_reason(void) { return FAILSAFE_REASON_NONE; }
const char *failsafe_get_reason_name(failsafe_reason_t reason) { (void)reason; return "none"; }
int goal_get_x(void) { return 7; }
int goal_get_y(void) { return 7; }
int log_get_count(void) { return 0; }
bool log_has_data(void) { return false; }
void log_print(void) { s_log_print_count = s_log_print_count + 1; }
static int s_explore_count = 0;
int log_get_explore_count(void) { return s_explore_count; }
void log_print_explore(void) { s_log_print_count = s_log_print_count + 100; }
bool log_set_kind_by_name(const char *name)
{
  if (strcmp(name, "current") == 0) {
    s_log_kind = LOG_KIND_CURRENT;
    return true;
  }
  if (strcmp(name, "run") == 0) {
    s_log_kind = LOG_KIND_RUN;
    return true;
  }
  return false;
}
int mode_get_mode(void) { return 0; }
int mode_get_number(void) { return 0; }
bool mode_has_action(int mode, int number) { return mode >= 0 && mode <= 7 && number >= 1 && number <= 15; }
void output_maze(int goal_x, int goal_y) { (void)goal_x; (void)goal_y; }

/* ---- 返事を受ける ---- */
#define REPLY_MAX 8192
static char s_reply[REPLY_MAX];

/* input を受けたことにして、cmd_poll() が出した返事を s_reply に入れる */
static void send(const char *input)
{
  s_input = input;
  s_input_pos = 0;
  fflush(stdout);
  FILE *file = tmpfile();
  int saved = dup(fileno(stdout));
  dup2(fileno(file), fileno(stdout));
  cmd_poll();
  fflush(stdout);
  dup2(saved, fileno(stdout));
  close(saved);
  rewind(file);
  size_t length = fread(s_reply, 1, REPLY_MAX - 1, file);
  s_reply[length] = '\0';
  fclose(file);
}

/* 返事に text が入っていれば true */
static bool reply_has(const char *text)
{
  return strstr(s_reply, text) != NULL;
}

static void test_status(void)
{
  printf("[1] status・知らないコマンド\n");
  send("status\n");
  check(reply_has("#STATUS state=idle batt=11.82 maze=16x16"), "status に #STATUS state=idle batt=11.82 maze=16x16 … を返す");
  send("hello\r\n");
  check(reply_has("#ERR unknown command: hello"), "知らないコマンドには #ERR unknown command");
  send("sta");
  check(s_reply[0] == '\0', "改行が来るまでは返事をしない");
  send("tus\n");
  check(reply_has("#STATUS"), "途中で切れて届いても、1 行にまとめて読む");
  send("a b c d e f g h i j k l m\n");
  check(reply_has("#ERR too many words"), "言葉が多すぎる行は、後ろを捨てずに断る");
  char long_line[400];
  for (int i = 0; i < 350; i++) {
    long_line[i] = 'x';
  }
  long_line[350] = '\n';
  long_line[351] = '\0';
  send(long_line);
  check(reply_has("#ERR line too long"), "長すぎる行は、切って使わずに断る");
  send("status\n");
  check(reply_has("#STATUS"), "そのあとの行はふつうに読む");
  send("stats\n");
  check(reply_has("#STATS n20k=20000 n4k=4000 busy20k_us=7 busy4k_us=61 period4k_us=249..251")
        && reply_has("encL=-1234 encR=5678 encErrL=0 encErrR=2 imuErr=0 gyro_deg=1.50")
        && reply_has("iL_mA=12 iR_mA=-3 batt=11.82 rxErr=0 rxDrop=0 txDrop=0"), "stats に、処理の回数・時間、エンコーダ、IMU、電流、電池、UART を 1 行で返す");
}

static void test_set(void)
{
  printf("[2] set・get params\n");
  params_init();
  send("set current.limit_mA 2500\n");
  check(reply_has("#OK set current.limit_mA"), "set に #OK set 名前");
  check(params_get(PARAM_CURRENT_LIMIT_MA) == 2500.0f && s_limit_mA == 2500.0f, "値が変わり、電流の制御に渡る");
  send("set current.limit_mA 9000\n");
  check(reply_has("#ERR range current.limit_mA") && params_get(PARAM_CURRENT_LIMIT_MA) == 2500.0f, "範囲の外は断り、値は変えない");
  send("set current.limit_mA nan\n");
  check(reply_has("#ERR range current.limit_mA") && params_get(PARAM_CURRENT_LIMIT_MA) == 2500.0f, "nan は断る");
  send("set current.limit_mA abc\n");
  check(reply_has("#ERR range current.limit_mA") && params_get(PARAM_CURRENT_LIMIT_MA) == 2500.0f, "数でないものは断る");
  send("set current.limit_mA 2000x\n");
  check(reply_has("#ERR range current.limit_mA") && params_get(PARAM_CURRENT_LIMIT_MA) == 2500.0f, "後ろに余計な文字があれば断る");
  send("set nothing 1\n");
  check(reply_has("#ERR unknown name: nothing"), "知らない名前は断る");
  send("set buzzer.mute 1\n");
  check(s_mute, "buzzer.mute 1 でブザーを鳴らさない");
  check(s_turn_heading_fix && s_gyro_scale == 1.0f, "初めは turn.fix_heading 1(直す)、imu.gyro_scale 1.0");
  send("set turn.fix_heading 0\n");
  check(!s_turn_heading_fix, "turn.fix_heading 0 で、ターンの向きを直さない(ctrl/run.c に渡る)");
  check(s_heading_auto_reset, "初めは ctrl.heading_reset 1(両側の壁で基準の向きをリセットする)");
  send("set ctrl.heading_reset 0\n");
  check(!s_heading_auto_reset, "ctrl.heading_reset 0 で、リセットしない(ctrl/run.c に渡る)");
  check(!s_spin_guard, "初めは ctrl.spin_guard 0(空転の抑えは切)");
  send("set ctrl.spin_guard 1\n");
  check(s_spin_guard, "ctrl.spin_guard 1 で、空転の抑えを入れる(ctrl/control.c に渡る)");
  send("set imu.gyro_scale 1.012\n");
  check(fabsf(s_gyro_scale - 1.012f) < 1e-6f, "imu.gyro_scale がジャイロに渡る");
  send("set imu.gyro_scale 1.2\n");
  check(reply_has("#ERR range"), "imu.gyro_scale は 0.95〜1.05 まで");
  send("get params\n");
  check(reply_has("current.limit_mA=2500") && reply_has("#OK get params"), "get params で 名前=値 と #OK get params");
  send("set slip.creep 1.5e-05\n");
  check(reply_has("#OK set slip.creep") && fabsf(s_slip_creep - 0.000015f) < 1e-9f, "小さい値(ターンの滑りの係数)を指数で書いても受け、ctrl/run.c に渡る");
  send("set slip.angle -4e-06\n");
  check(reply_has("#OK set slip.angle") && fabsf(s_slip_angle + 0.000004f) < 1e-9f, "負の係数も受ける");
  send("set slip.angle 0.01\n");
  check(reply_has("#ERR range slip.angle"), "大きすぎる係数は断る");
  send("get params\n");
  check(reply_has("slip.creep=1.5e-05"), "get params で 1.5e-05 と出る(tools/tune.py が読める形)");
}

static void test_save(void)
{
  printf("[3] save と読み込み\n");
  flash_memory_erase(FLASH_AREA_PARAMS);
  params_init();
  check(!params_load(), "保存したことがなければ読まない");
  send("set current.limit_mA 1234\nsave\n");
  check(reply_has("#OK save"), "save に #OK save");
  params_init();  /* 電源を入れ直したことにする */
  check(params_get(PARAM_CURRENT_LIMIT_MA) == 3000.0f, "(確かめ)入れ直すと初めの値");
  check(params_load() && params_get(PARAM_CURRENT_LIMIT_MA) == 1234.0f, "Flash から 1234 が読める");
  s_flash[FLASH_AREA_PARAMS][3] = s_flash[FLASH_AREA_PARAMS][3] + 1;  /* 1 つ目の値を壊す */
  params_init();
  check(!params_load() && params_get(PARAM_CURRENT_LIMIT_MA) == 3000.0f, "壊れた保存は読まない(初めの値のまま)");
}

static void test_run(void)
{
  printf("[4] run\n");
  params_init();
  int mode = -1;
  int number = -1;
  send("run 3 2 current.limit_mA=4000\n");
  check(reply_has("#OK run 3 2"), "run 3 2 に #OK run 3 2");
  check(cmd_take_run_request(&mode, &number) && mode == 3 && number == 2, "モード3 No.2 を頼む");
  check(!cmd_take_run_request(&mode, &number), "頼みは 1 回で消える");
  check(params_get(PARAM_CURRENT_LIMIT_MA) == 4000.0f, "名前=値 が入る");
  send("run 3 2 current.limit_mA=4500\n");
  check(reply_has("#ERR busy") && params_get(PARAM_CURRENT_LIMIT_MA) == 4000.0f,
        "前の run が終わるまでは、次の run を断る(元の値をなくさないため)");
  send("set current.limit_mA 2000\n");
  check(reply_has("#ERR busy") && params_get(PARAM_CURRENT_LIMIT_MA) == 4000.0f, "そのあいだは set も断る");
  send("save\n");
  check(reply_has("#ERR busy"), "save も断る(その 1 回だけの値を Flash に書かないため)");
  send("status\n");
  check(reply_has("#STATUS"), "status は受ける");
  params_restore();
  cmd_end_run_request();  /* sys/mode.c がすること */
  check(params_get(PARAM_CURRENT_LIMIT_MA) == 3000.0f, "走り終わったら(params_restore)元の値に戻る");
  send("run turn_test 1 turn.big90.post_mm=2.5\n");
  check(cmd_take_run_request(&mode, &number) && mode == 3 && number == 1 && s_big90_post_mm == 2.5f,
        "run turn_test 1 turn.big90.post_mm=2.5 で、大回り 90° の後距離に 2.5mm 足して走る(ctrl/run.c に渡る)");
  params_restore();
  cmd_end_run_request();
  check(s_big90_post_mm == 0.0f, "走り終わったら 0 に戻る");
  send("run turn_test 5\n");
  check(cmd_take_run_request(&mode, &number) && mode == 3 && number == 5, "run turn_test 5 はモード3 No.5");
  cmd_end_run_request();
  send("run explore\n");
  check(cmd_take_run_request(&mode, &number) && mode == 0 && number == 1, "run explore はモード0 No.1");
  cmd_end_run_request();
  send("run 3 2 nothing=1\n");
  check(reply_has("#ERR bad value: nothing") && !cmd_take_run_request(&mode, &number), "知らない名前=値 なら走らない");
  send("run 9 9\n");
  check(reply_has("#ERR unknown run"), "ないモードは断る");
  cmd_set_running(true);
  send("run 3 2\n");
  check(reply_has("#ERR busy"), "走っているあいだは busy");
  cmd_set_running(false);
}

static void test_log(void)
{
  printf("[5] log\n");
  params_init();
  send("log current\n");
  check(reply_has("#OK log current") && s_log_kind == LOG_KIND_CURRENT, "log current で、次に取るログを電流のログにする");
  send("log xyz\n");
  check(reply_has("#ERR usage"), "知らない種類は断る");
  send("log div 4\n");
  check(reply_has("#OK log div") && params_get(PARAM_LOG_DIV_MS) == 4.0f, "log div 4 で、走行ログを 4ms ごとにする");
  send("get log\n");
  check(reply_has("#ERR no log") && s_log_print_count == 0, "ログがなければ #ERR no log");
  send("get explore\n");
  check(reply_has("#ERR no explore log"), "探索の判断のログがなければ #ERR no explore log");
  s_explore_count = 3;
  send("get explore\n");
  check(s_log_print_count == 100, "あれば探索の判断のログを出す");
}

static void test_link_and_fw(void)
{
  printf("[6] @link・fw begin・stop・clear\n");
  send("@link up\n");
  check(cmd_is_link_up() && s_reply[0] == '\0', "@link up でつながったことにする(返事はしない)");
  send("@link down\n");
  check(!cmd_is_link_up(), "@link down で切れたことにする");
  cmd_set_running(true);
  send("fw begin 1000 1234abcd\n");
  check(reply_has("#ERR busy") && s_boot_count == 0, "走っているあいだは、ブートローダへ移らない");
  cmd_set_running(false);
  send("fw begin 1000 1234abcd\n");
  check(reply_has("#REBOOT bootloader") && s_boot_count == 1, "止まっていれば #REBOOT bootloader を返して、ブートローダへ移る");
  send("stop\n");
  check(reply_has("#OK stop"), "stop に #OK stop(止めるのは drv/uart.c と sys/scheduler.c)");
  send("clear\n");
  check(reply_has("#OK clear") && s_failsafe_cleared, "clear でフェイルセーフを解く");
  s_failsafe_cleared = false;
  cmd_set_running(true);
  send("clear\n");
  check(reply_has("#ERR busy") && !s_failsafe_cleared, "走っているあいだは clear を断る");
  s_failsafe_stopped = true;
  send("clear\n");
  check(reply_has("#OK clear") && s_failsafe_cleared, "フェイルセーフで止まって待っているときは、走っている途中でも clear を受ける");
  s_failsafe_stopped = false;
  cmd_set_running(false);
}

int main(void)
{
  test_status();
  test_set();
  test_save();
  test_run();
  test_log();
  test_link_and_fw();
  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗 %d 件\n", s_fail_count);
  return 1;
}
