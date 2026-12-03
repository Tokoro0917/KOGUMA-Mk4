/*
 * test_boot_main.c
 * ブートローダの起動の判断と、書き込みの待ち(本物の App/boot_main.c)を、PC の上で確かめる(2026-11-30)
 *
 * boot_main.c は「待つか、走るプログラムへ移るか」を決める。ここを誤ると、書き込みができなくなるか、
 * 走るプログラムに戻らなくなる(どちらも、書き込み器(SWD)がないと戻せない)。
 *
 * ■ 作り
 * boot_main.c の main を、Makefile で boot_main_run という名前にかえて、このファイルから呼ぶ。
 * HAL(stub/stm32h5xx_hal.h)・UART(boot_uart.h)・行の処理(boot_lines.h)・Flash(boot_flash.h)は、ここで代わりを作る。
 *   - 時刻: 1 文字も受けていないとき(boot_uart_get_byte が 0 を返すとき)と、UART_RX を読むときに 1ms 進める。
 *     HAL_Delay は、その長さだけ進める
 *   - 走るプログラムへ移る(boot_flash_jump_to_app): 本物は戻らないので、longjmp でテストに戻る
 *     (longjmp: 前に setjmp した所へ、関数の呼び出しを飛びこえて戻る C の仕組み)
 *   - いつまでも待つときは、決めた時刻(s_end_ms)で longjmp で戻る
 *
 * ■ テストの内容
 *   1. 走るプログラムが正しく、頼まれていない → 待たずに移る
 *   2. 走るプログラムが頼んだ(TAMP の印)→ 印を消して待つ。10 秒なにも来なければ移る
 *   3. 2 と同じで、HY0020 が 1 秒ごとに XON・XOFF を送る → それは「受けた」と数えず、10 秒で移る(2026-11-29 に直した所)
 *   4. 2 と同じで、3 秒目に status の行が来る → そこから 10 秒(13 秒目)で移る
 *   5. 走るプログラムが正しくない → 移らない。10 秒ごとに #BOOT ready を出しなおす
 *   6. UART_RX が L(HY0020 の @flash)→ 待つ。RX が H に戻ってから #BOOT ready を出す
 *   7. fw end で書き終わった → すぐ移る
 *
 * ビルドと実行(このフォルダで): make
 */
#include <setjmp.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "boot_config.h"
#include "boot_flash.h"
#include "boot_lines.h"
#include "boot_uart.h"
#include "stm32h5xx_hal.h"

int boot_main_run(void);   /* boot_main.c の main(Makefile の -Dmain=boot_main_run で名前をかえた) */

GPIO_TypeDef fake_gpiob;
GPIO_TypeDef fake_gpioa;
TAMP_TypeDef fake_tamp;

#define INPUT_MAX 64

/* ある時刻に届く文字 */
typedef struct {
  uint32_t time_ms;
  char text[32];
} TimedInput;

static int s_fail_count = 0;
static jmp_buf s_return_to_test;        /* 移った・時間切れで、ここへ戻る */

static uint32_t s_now_ms = 0;           /* 今の時刻 */
static uint32_t s_end_ms = 0;           /* この時刻を過ぎたら、テストへ戻る(移らずに待ち続けたとき) */
static bool s_app_valid = false;        /* 走るプログラムが正しいことにするか */
static uint32_t s_rx_low_until_ms = 0;  /* この時刻まで UART_RX が L */
static bool s_xon_every_second = false; /* HY0020 が 1 秒ごとに XON・XOFF を送るか */
static uint32_t s_next_xon_ms = 0;
static TimedInput s_inputs[INPUT_MAX];  /* 届く文字(時刻の順) */
static int s_input_count = 0;
static int s_input_index = 0;           /* 次に届く s_inputs の番号 */
static int s_input_char = 0;            /* その中の、次の文字 */
static bool s_finished = false;         /* fw end を受けたか(boot_lines_finished の代わり) */

/* 結果 */
static bool s_jumped = false;           /* 走るプログラムへ移った */
static uint32_t s_jump_ms = 0;          /* 移った時刻 */
static bool s_waited = false;           /* 書き込みを待った(UART を動かした) */
static int s_ready_count = 0;           /* #BOOT ready を出した数 */
static uint32_t s_first_ready_ms = 0;   /* はじめに #BOOT ready を出した時刻 */
static char s_last_line[64];            /* 最後に受けた行 */

static void check(bool ok, const char *message)
{
  if (ok) {
    printf("  成功: %s\n", message);
  } else {
    printf("  失敗: %s\n", message);
    s_fail_count = s_fail_count + 1;
  }
}

/* 時刻を進める。決めた時刻を過ぎたら、テストへ戻る */
static void advance_ms(uint32_t step_ms)
{
  s_now_ms = s_now_ms + step_ms;
  if (s_now_ms > s_end_ms) {
    longjmp(s_return_to_test, 1);
  }
}

/* ---- HAL の代わり ---- */

HAL_StatusTypeDef HAL_Init(void)
{
  return HAL_OK;
}

void HAL_PWR_EnableBkUpAccess(void)
{
}

void HAL_GPIO_Init(GPIO_TypeDef *port, GPIO_InitTypeDef *init)
{
  (void)port;
  (void)init;
}

/* UART_RX(PB7)を読む。読むたびに 1ms 進める(本物は読むのを何度もくり返して、時刻を見ている) */
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *port, uint16_t pin)
{
  (void)port;
  (void)pin;
  advance_ms(1);
  if (s_now_ms < s_rx_low_until_ms) {
    return GPIO_PIN_RESET;
  }
  return GPIO_PIN_SET;
}

void HAL_GPIO_WritePin(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState state)
{
  (void)port;
  (void)pin;
  (void)state;
}

void HAL_GPIO_TogglePin(GPIO_TypeDef *port, uint16_t pin)
{
  (void)port;
  (void)pin;
}

uint32_t HAL_GetTick(void)
{
  return s_now_ms;
}

void HAL_Delay(uint32_t delay_ms)
{
  advance_ms(delay_ms);
}

/* ---- UART・行の処理・Flash の代わり ---- */

void boot_uart_init(void)
{
  s_waited = true;
}

void boot_uart_deinit(void)
{
}

/* 届いた文字を 1 つ返す。なければ 1ms 進めて 0 を返す */
int boot_uart_get_byte(uint8_t *byte)
{
  if (s_xon_every_second && s_now_ms >= s_next_xon_ms) {
    s_next_xon_ms = s_next_xon_ms + 1000U;
    *byte = 0x11U;   /* XON(1 秒ごと。software/ble/src/stm32_uart.c の XON_REPEAT_MS) */
    return 1;
  }
  if (s_input_index < s_input_count && s_now_ms >= s_inputs[s_input_index].time_ms) {
    const char *text = s_inputs[s_input_index].text;
    *byte = (uint8_t)text[s_input_char];
    s_input_char = s_input_char + 1;
    if (text[s_input_char] == '\0') {
      s_input_index = s_input_index + 1;
      s_input_char = 0;
    }
    return 1;
  }
  advance_ms(1);
  return 0;
}

void boot_uart_send(const char *text)
{
  if (strcmp(text, "#BOOT ready\n") == 0) {
    if (s_ready_count == 0) {
      s_first_ready_ms = s_now_ms;
    }
    s_ready_count = s_ready_count + 1;
  }
}

void boot_lines_handle(char *line)
{
  strncpy(s_last_line, line, sizeof(s_last_line) - 1);
  s_last_line[sizeof(s_last_line) - 1] = '\0';
  if (strcmp(line, "fw end\n") == 0) {
    s_finished = true;
  }
}

int boot_lines_finished(void)
{
  if (s_finished) {
    return 1;
  }
  return 0;
}

int boot_flash_app_is_valid(void)
{
  if (s_app_valid) {
    return 1;
  }
  return 0;
}

/* 走るプログラムへ移る(本物は戻らない)。時刻を覚えて、テストへ戻る */
void boot_flash_jump_to_app(void)
{
  s_jumped = true;
  s_jump_ms = s_now_ms;
  longjmp(s_return_to_test, 1);
}

/* ---- テスト ---- */

/* 初めの状態にする */
static void reset(bool app_valid, uint32_t magic, uint32_t end_ms)
{
  s_now_ms = 0;
  s_end_ms = end_ms;
  s_app_valid = app_valid;
  fake_tamp.BKP0R = magic;
  s_rx_low_until_ms = 0;
  s_xon_every_second = false;
  s_next_xon_ms = 500;
  s_input_count = 0;
  s_input_index = 0;
  s_input_char = 0;
  s_finished = false;
  s_jumped = false;
  s_jump_ms = 0;
  s_waited = false;
  s_ready_count = 0;
  s_first_ready_ms = 0;
  s_last_line[0] = '\0';
}

/* time_ms に text が届くことにする */
static void add_input(uint32_t time_ms, const char *text)
{
  if (s_input_count < INPUT_MAX) {
    s_inputs[s_input_count].time_ms = time_ms;
    strncpy(s_inputs[s_input_count].text, text, sizeof(s_inputs[0].text) - 1);
    s_inputs[s_input_count].text[sizeof(s_inputs[0].text) - 1] = '\0';
    s_input_count = s_input_count + 1;
  }
}

/* boot_main.c の main を動かす(移るか、決めた時刻を過ぎると戻る) */
static void run_boot(void)
{
  if (setjmp(s_return_to_test) == 0) {
    boot_main_run();
  }
}

/* 移った時刻が from_ms〜to_ms か */
static bool jumped_between(uint32_t from_ms, uint32_t to_ms)
{
  return s_jumped && s_jump_ms >= from_ms && s_jump_ms <= to_ms;
}

static void print_result(void)
{
  unsigned long jump_ms = s_jump_ms;   /* printf の %lu で出すため、unsigned long の変数に入れる */
  printf("  (移った: %d、時刻 %lu ms、待った: %d、#BOOT ready: %d 回)\n", s_jumped, jump_ms, s_waited, s_ready_count);
}

static void test_normal_start(void)
{
  printf("[1] 走るプログラムが正しく、頼まれていない\n");
  reset(true, 0, 60000);
  run_boot();
  print_result();
  check(jumped_between(0, 10) && !s_waited, "待たずに、すぐ(10ms 以内)走るプログラムへ移る");
}

static void test_requested(void)
{
  printf("[2] 走るプログラムが書き込みを頼んだ(TAMP の印)\n");
  reset(true, BOOT_REQUEST_MAGIC, 60000);
  run_boot();
  print_result();
  check(s_waited && s_ready_count == 1, "待って、#BOOT ready を出す");
  check(fake_tamp.BKP0R == 0, "印は 1 回で消す(次の起動では待たない)");
  check(jumped_between(10000, 10020), "10 秒なにも来なければ、走るプログラムへ移る");
}

static void test_xon_is_not_receive(void)
{
  printf("[3] 2 と同じで、HY0020 が 1 秒ごとに XON を送る\n");
  reset(true, BOOT_REQUEST_MAGIC, 60000);
  s_xon_every_second = true;
  run_boot();
  print_result();
  check(jumped_between(10000, 10020), "XON は「受けた」と数えないので、10 秒で走るプログラムへ移る");
}

static void test_line_restarts_wait(void)
{
  printf("[4] 2 と同じで、3 秒目に status の行が来る\n");
  reset(true, BOOT_REQUEST_MAGIC, 60000);
  add_input(3000, "status\n");
  run_boot();
  print_result();
  check(strcmp(s_last_line, "status\n") == 0, "受けた行を行の処理に渡す");
  check(jumped_between(13000, 13020), "最後に受けてから 10 秒(13 秒目)で移る");
}

static void test_invalid_app(void)
{
  printf("[5] 走るプログラムが正しくない\n");
  reset(false, 0, 35000);
  run_boot();
  print_result();
  check(!s_jumped, "走るプログラムへ移らない(35 秒たっても待つ)");
  check(s_ready_count == 4, "10 秒ごとに #BOOT ready を出しなおす(0・10・20・30 秒目の 4 回)");
}

static void test_rx_held_low(void)
{
  printf("[6] UART_RX が L(HY0020 の @flash。100ms で放す)\n");
  reset(true, 0, 60000);
  s_rx_low_until_ms = 100;
  run_boot();
  print_result();
  check(s_waited, "走るプログラムが正しくても、待つ");
  check(s_first_ready_ms >= 100, "UART_RX が H に戻ってから #BOOT ready を出す(L のうちに出すと HY0020 が受けられない)");
  check(jumped_between(10000, 10130), "10 秒なにも来なければ、走るプログラムへ移る(待ち始めから数える)");
}

static void test_finished(void)
{
  printf("[7] fw end で書き終わった\n");
  reset(true, BOOT_REQUEST_MAGIC, 60000);
  add_input(2000, "fw end\n");
  run_boot();
  print_result();
  check(jumped_between(2000, 2020), "書き終わったら、すぐ走るプログラムへ移る");
}

int main(void)
{
  test_normal_start();
  test_requested();
  test_xon_is_not_receive();
  test_line_restarts_wait();
  test_invalid_app();
  test_rx_held_low();
  test_finished();
  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗: %d 件\n", s_fail_count);
  return 1;
}
