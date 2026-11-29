/*
 * cmd.c
 * PC・BLE から届いた行(コマンド)を読んで処理する。MK4 で足したもの(2026-11-28)
 * 行の決まりは docs/ble.md の 4 章(PC → 機体、nRF52832 の @ の行)と docs/log.md の 6 章。
 *
 * ■ 読み方
 * drv/uart.c の受信バッファから 1 文字ずつ取り出し、改行(\n か \r)が来たら 1 行として処理する。
 * 返事は # で始まる 1 行(#OK …・#ERR …・#STATUS …)。PC の道具(tools/mouse.py・fw.py、ビューア)はこれを待つ。
 *
 * ■ コマンド
 *   status                    #STATUS を返す
 *   get maze                  迷路を送る(sys/output.c)
 *   get log                   ログを送る(sys/log.c。RAM にある最後の 1 つ)
 *   get explore               探索の判断のログを送る
 *   get params                値を全部送る(sys/params.c)
 *   set <名前> <値>           値を変える(RAM。save までは Flash に書かない)
 *   save                      値を Flash に書く
 *   log <種類>                次に取るログ(run・tune・current・sensor)
 *   log div <ms>              走行ログの間隔 [ms](0 で、走り方ごとの間隔に戻す)
 *   run <モード> <No.> [名前=値 …]   モードを走らせる(手をかざして離すと始まる)。名前=値 はその 1 回だけ
 *   run explore / run fast <No.> / run turn_test <No.>   モード 0 No.1・モード 1・モード 3 の別の書き方
 *   stop                      すぐ止まる(走っているあいだも。止めるのは drv/uart.c と sys/scheduler.c)
 *   clear                     フェイルセーフを解く(スイッチを押すのと同じ。機体に手が届かないとき)
 *   fw begin <長さ> <crc>     プログラムの書き込み: ブートローダへ移る(止まっているときだけ)
 * nRF52832 から来る行: @link up・@link down(PC とつながった・切れた。状態の LED 0 に出す)
 */
#include "sys/cmd.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "drv/boot.h"
#include "drv/current.h"
#include "drv/encoder.h"
#include "drv/imu.h"
#include "drv/uart.h"
#include "maze/maze_map.h"
#include "sys/failsafe.h"
#include "sys/goal.h"
#include "sys/log.h"
#include "sys/mode.h"
#include "sys/output.h"
#include "sys/params.h"
#include "sys/scheduler.h"

#define LINE_MAX 300   /* 1 行の長さの上限 [文字](これより長い行は #ERR にする) */
#define WORD_MAX 12    /* 1 行の言葉の数の上限 */

static char s_line[LINE_MAX + 1];  /* 受けている途中の行(最後に '\0' を置くので 1 つ多い) */
static int s_line_length = 0;
static bool s_link_up = false;      /* PC と BLE でつながっているか(@link up から @link down まで) */
static volatile bool s_running = false;  /* 走っているか(sys/mode.c が知らせる。4kHz の処理からも読むので volatile) */
static bool s_run_requested = false;
static bool s_run_active = false;   /* run を受けてから、そのモードが終わって値を戻すまで true(cmd_end_run_request()) */
static bool s_line_too_long = false; /* 今の行が LINE_MAX を超えた */
static int s_run_mode = 0;
static int s_run_number = 0;

/* 起動時に 1 回呼ぶ。nRF52832 に、今 PC とつながっているかを聞く(STM32 が再起動したときのため。docs/ble.md の 4.3) */
void cmd_init(void)
{
  s_line_length = 0;
  printf("@link?\r\n");
}

/* 行 line を、空白で区切った言葉に分ける。words[] にそれぞれの先頭を入れ、言葉の数を返す。
 * 言葉が WORD_MAX より多いときは -1(後ろを黙って捨てないため)。
 * 区切りの空白は '\0' に書き換える(line の中身が変わる) */
static int split_words(char line[], char *words[])
{
  int count = 0;
  int i = 0;
  while (line[i] != '\0' && count < WORD_MAX) {
    while (line[i] == ' ') {
      i = i + 1;
    }
    if (line[i] == '\0') {
      break;
    }
    words[count] = &line[i];
    count = count + 1;
    while (line[i] != ' ' && line[i] != '\0') {
      i = i + 1;
    }
    if (line[i] == ' ') {
      line[i] = '\0';
      i = i + 1;
    }
  }
  while (line[i] == ' ') {
    i = i + 1;
  }
  if (line[i] != '\0') {
    return -1;  /* まだ言葉が残っている = WORD_MAX より多い */
  }
  return count;
}

/* 文字 text を数にして *value に入れる。数として読めない(空、後ろに余計な文字がある)なら false。
 * strtof は、読み終わった所を end に入れる。text のままなら 1 文字も読めていない、'\0' でなければ後ろに何か残っている */
static bool parse_number(const char *text, float *value)
{
  char *end = NULL;
  float number = strtof(text, &end);
  if (end == text || *end != '\0') {
    return false;
  }
  *value = number;
  return true;
}

/* 走っている・PC の run で頼まれたモードが終わっていないとき true(このあいだは stop と status だけ受ける) */
static bool is_busy(void)
{
  if (s_running || s_run_active) {
    return true;
  }
  return false;
}

/* #STATUS の行を出す(状態・電池・迷路・ログ・止めたわけ・つながり) */
void cmd_print_status(void)
{
  const char *state = "idle";
  if (failsafe_is_stopped()) {
    state = "failsafe";
  } else if (s_running) {
    state = "running";
  }
  int explored = 0;
  if (maze_map_is_visited(0, 1) || maze_map_is_visited(1, 0)) {
    explored = 1;  /* スタートのとなりに入ったことがあれば、探索したことがある */
  }
  int link = 0;
  if (s_link_up) {
    link = 1;
  }
  printf("#STATUS state=%s batt=%.2f maze=%dx%d explored=%d log=%d fs=%s mode=%d.%d link=%d\r\n",
         state, current_get_battery_v(), MAZE_SIZE, MAZE_SIZE, explored, log_get_count(),
         failsafe_get_reason_name(failsafe_get_reason()), mode_get_mode(), mode_get_number(), link);
}

/* stats: 立ち上げのときに見るものを 1 行で出す(BRINGUP.md)。
 * 20kHz・4kHz の処理の回数と時間(前に stats を送ってからの分。1 秒あけて送れば、20000 と 4000 くらいになる)、
 * エンコーダの数と読み取りのエラーの数、IMU のエラーの数とジャイロの角度、電流、電池、UART のエラー・捨てた文字の数 */
static void command_stats(void)
{
  scheduler_stats_t stats;
  scheduler_take_stats(&stats);
  /* PC のテストでも %lu・%ld で出せるように、unsigned long・long の変数に入れる */
  unsigned long fast_count = stats.fast_count;
  unsigned long tick_count = stats.tick_count;
  unsigned long fast_busy_us = stats.fast_busy_max_us;
  unsigned long tick_busy_us = stats.busy_max_us;
  unsigned long period_min_us = stats.period_min_us;
  unsigned long period_max_us = stats.period_max_us;
  long encoder_left = encoder_get_left_total();
  long encoder_right = encoder_get_right_total();
  unsigned long encoder_left_errors = encoder_get_left_error_count();
  unsigned long encoder_right_errors = encoder_get_right_error_count();
  unsigned long imu_errors = imu_get_error_count();
  unsigned long uart_rx_errors = uart_get_rx_error_count();
  unsigned long uart_rx_dropped = uart_get_rx_dropped_count();
  unsigned long uart_tx_dropped = uart_get_dropped_count();
  printf("#STATS n20k=%lu n4k=%lu busy20k_us=%lu busy4k_us=%lu period4k_us=%lu..%lu", fast_count, tick_count,
         fast_busy_us, tick_busy_us, period_min_us, period_max_us);
  printf(" encL=%ld encR=%ld encErrL=%lu encErrR=%lu imuErr=%lu gyro_deg=%.2f", encoder_left, encoder_right,
         encoder_left_errors, encoder_right_errors, imu_errors, imu_get_angle_deg());
  printf(" iL_mA=%.0f iR_mA=%.0f batt=%.2f rxErr=%lu rxDrop=%lu txDrop=%lu\r\n", current_get_left_mA(),
         current_get_right_mA(), current_get_battery_v(), uart_rx_errors, uart_rx_dropped, uart_tx_dropped);
}

/* set <名前> <値> */
static void command_set(char *words[], int count)
{
  if (count < 3) {
    printf("#ERR usage: set <name> <value>\r\n");
    return;
  }
  int index = params_find(words[1]);
  if (index < 0) {
    printf("#ERR unknown name: %s\r\n", words[1]);
    return;
  }
  float value = 0.0f;
  if (!parse_number(words[2], &value) || !params_set_by_index(index, value)) {
    printf("#ERR range %s\r\n", words[1]);
    return;
  }
  params_apply();
  printf("#OK set %s\r\n", words[1]);
}

/* 言葉 word の中の '=' が何文字目か(0 から数える)。なければ -1 */
static int find_equal(const char *word)
{
  for (int i = 0; word[i] != '\0'; i++) {
    if (word[i] == '=') {
      return i;
    }
  }
  return -1;
}

/* 名前=値 の言葉を、その 1 回だけの値として入れる。うまくいかなければ false(#ERR を出す) */
static bool apply_temporary_values(char *words[], int first, int count)
{
  for (int i = first; i < count; i++) {
    char *word = words[i];
    int equal = find_equal(word);  /* '=' が何文字目か(なければ -1) */
    if (equal < 0) {
      printf("#ERR not name=value: %s\r\n", word);
      return false;
    }
    word[equal] = '\0';  /* '=' を '\0' にして、名前と値を分ける(名前は word、値は word[equal + 1] から) */
    int index = params_find(word);
    float value = 0.0f;
    bool good = index >= 0 && parse_number(&word[equal + 1], &value) && params_set_by_index(index, value);
    if (!good) {
      printf("#ERR bad value: %s\r\n", words[i]);
      return false;
    }
  }
  params_apply();
  return true;
}

/* run の種類の名前・数から、モードと No. を決める。何番目の言葉から 名前=値 か(first_value)も返す。わからなければ false */
static bool parse_run_target(char *words[], int count, int *mode, int *number, int *first_value)
{
  if (count >= 2 && strcmp(words[1], "explore") == 0) {
    *mode = 0;
    *number = 1;
    *first_value = 2;
    return true;
  }
  if (count >= 3 && strcmp(words[1], "fast") == 0) {
    *mode = 1;
    *number = atoi(words[2]);
    *first_value = 3;
    return true;
  }
  if (count >= 3 && strcmp(words[1], "turn_test") == 0) {
    *mode = 3;
    *number = atoi(words[2]);
    *first_value = 3;
    return true;
  }
  if (count >= 3 && words[1][0] >= '0' && words[1][0] <= '9') {
    *mode = atoi(words[1]);
    *number = atoi(words[2]);
    *first_value = 3;
    return true;
  }
  return false;
}

/* run … */
static void command_run(char *words[], int count)
{
  int mode = 0;
  int number = 0;
  int first_value = 0;
  if (is_busy()) {
    printf("#ERR busy\r\n");  /* 前の run がまだ終わっていない(2 回目の params_backup() で、元の値をなくさないため) */
    return;
  }
  if (!parse_run_target(words, count, &mode, &number, &first_value) || !mode_has_action(mode, number)) {
    printf("#ERR unknown run\r\n");
    return;
  }
  params_backup();
  if (!apply_temporary_values(words, first_value, count)) {
    params_restore();
    return;
  }
  s_run_mode = mode;
  s_run_number = number;
  s_run_requested = true;
  s_run_active = true;
  printf("#OK run %d %d\r\n", mode, number);
}

/* log <種類>・log div <ms> */
static void command_log(char *words[], int count)
{
  if (count >= 3 && strcmp(words[1], "div") == 0) {
    int index = params_find("log.div_ms");
    float value = 0.0f;
    if (!parse_number(words[2], &value) || !params_set_by_index(index, value)) {
      printf("#ERR range log div\r\n");
      return;
    }
    printf("#OK log div\r\n");
    return;
  }
  if (count >= 2 && log_set_kind_by_name(words[1])) {
    printf("#OK log %s\r\n", words[1]);
    return;
  }
  printf("#ERR usage: log run|tune|current|sensor, log div <ms>\r\n");
}

/* get … */
static void command_get(char *words[], int count)
{
  if (count >= 2 && strcmp(words[1], "maze") == 0) {
    output_maze(goal_get_x(), goal_get_y());
  } else if (count >= 2 && strcmp(words[1], "log") == 0) {
    if (log_has_data()) {
      log_print();
    } else {
      printf("#ERR no log\r\n");
    }
  } else if (count >= 2 && strcmp(words[1], "explore") == 0) {
    if (log_get_explore_count() > 0) {
      log_print_explore();
    } else {
      printf("#ERR no explore log\r\n");
    }
  } else if (count >= 2 && strcmp(words[1], "params") == 0) {
    params_print_all();
    printf("#OK get params\r\n");
  } else {
    printf("#ERR usage: get maze|log|explore|params\r\n");
  }
}

/* fw begin <長さ> <crc>: 止まっていれば、ブートローダへ移る(戻らない)。
 * PC の道具(tools/fw.py)は # で始まる返事を待ち、#OK fw begin でも #ERR でもなければ #BOOT ready を待つ */
static void command_fw(char *words[], int count)
{
  if (count < 2 || strcmp(words[1], "begin") != 0) {
    return;  /* ブートローダ向けのほかの行(fw <位置> …、fw end)は、走るプログラムでは使わない */
  }
  if (is_busy()) {
    printf("#ERR busy\r\n");
    return;
  }
  printf("#REBOOT bootloader\r\n");
  boot_enter_bootloader();
}

/* nRF52832 から来た @ の行 */
static void handle_bridge_line(const char *line)
{
  if (strcmp(line, "@link up") == 0) {
    s_link_up = true;
  } else if (strcmp(line, "@link down") == 0) {
    s_link_up = false;
  }
}

/* 1 行を処理する */
static void handle_line(char line[])
{
  if (line[0] == '@') {
    handle_bridge_line(line);
    return;
  }
  char *words[WORD_MAX];
  int count = split_words(line, words);
  if (count < 0) {
    printf("#ERR too many words (max %d)\r\n", WORD_MAX);
    return;
  }
  if (count == 0) {
    return;
  }
  bool always_ok = strcmp(words[0], "status") == 0 || strcmp(words[0], "stop") == 0 || strcmp(words[0], "stats") == 0;
  if (strcmp(words[0], "clear") == 0 && failsafe_is_stopped()) {
    always_ok = true;  /* フェイルセーフで止まって、スイッチを待っているとき(sys/ui.c の ui_wait_failsafe_reset())の clear */
  }
  if (is_busy() && !always_ok) {
    /* 走っているあいだ(PC の run で頼まれて、手をかざすのを待っているあいだも)は、stop と status だけ受ける
     * (docs/ble.md の 3 章。stats も見るだけなので受ける)。ログを出す・Flash に書く・値を変える、は走っているモードとぶつかるため。
     * フェイルセーフで止まっているときは clear も受ける */
    printf("#ERR busy\r\n");
    return;
  }
  if (strcmp(words[0], "status") == 0) {
    cmd_print_status();
  } else if (strcmp(words[0], "stats") == 0) {
    command_stats();
  } else if (strcmp(words[0], "get") == 0) {
    command_get(words, count);
  } else if (strcmp(words[0], "set") == 0) {
    command_set(words, count);
  } else if (strcmp(words[0], "save") == 0) {
    if (params_save()) {
      printf("#OK save\r\n");
    } else {
      printf("#ERR save\r\n");
    }
  } else if (strcmp(words[0], "log") == 0) {
    command_log(words, count);
  } else if (strcmp(words[0], "run") == 0) {
    command_run(words, count);
  } else if (strcmp(words[0], "stop") == 0) {
    printf("#OK stop\r\n");
  } else if (strcmp(words[0], "clear") == 0) {
    failsafe_clear();
    printf("#OK clear\r\n");
  } else if (strcmp(words[0], "fw") == 0) {
    command_fw(words, count);
  } else {
    printf("#ERR unknown command: %s\r\n", words[0]);
  }
}

/* 受信バッファにたまった文字を読み、1 行そろったら処理する。待っているあいだにくり返し呼ぶ */
void cmd_poll(void)
{
  uint8_t ch = 0;
  while (uart_read_char(&ch)) {
    if (ch == '\n' || ch == '\r') {
      s_line[s_line_length] = '\0';
      if (s_line_too_long) {
        printf("#ERR line too long (max %d)\r\n", LINE_MAX);  /* 後ろが切れた行は、値が変わるので使わない */
      } else if (s_line_length > 0) {
        handle_line(s_line);
      }
      s_line_length = 0;
      s_line_too_long = false;
    } else if (s_line_length < LINE_MAX) {
      s_line[s_line_length] = (char)ch;
      s_line_length = s_line_length + 1;
    } else {
      s_line_too_long = true;
    }
  }
}

/* run で頼まれたモードがあれば、mode・number に入れて true(頼みは消す) */
bool cmd_take_run_request(int *mode, int *number)
{
  if (!s_run_requested) {
    return false;
  }
  s_run_requested = false;
  *mode = s_run_mode;
  *number = s_run_number;
  return true;
}

/* PC と BLE でつながっているか */
bool cmd_is_link_up(void)
{
  return s_link_up;
}

/* 走っている(true)・止まっている(false)を知らせる(sys/mode.c から) */
void cmd_set_running(bool running)
{
  s_running = running;
}

/* PC の run で頼まれたモードが終わって、その 1 回だけの値を戻したら呼ぶ(sys/mode.c)。また run を受けられる */
void cmd_end_run_request(void)
{
  s_run_active = false;
}

/* 走っている(モードを動かしている)とき true。4kHz の処理(sys/scheduler.c の stop を見る所)からも読む */
bool cmd_is_running(void)
{
  return s_running;
}
