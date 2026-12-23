/*
 * test_uart.c
 * 本物の App/drv/uart.c(送信待ちのバッファ、#END の確かめの数、XON・XOFF、stop の行)を、PC で動かして確かめる(2026-11-29)
 *
 * HAL の代わり(stub/usart.h):
 *   - HAL_UART_Transmit_IT: 渡された文字を s_sent に足して、「送っている途中」にする。テストが finish_sending() を呼ぶと
 *     送り終わったことにして、uart.c の HAL_UART_TxCpltCallback を呼ぶ(本物は割り込みで呼ばれる)
 *   - HAL_UART_Receive_IT: 1 文字を受ける置き場所を覚える。テストが receive_char() で 1 文字入れて、HAL_UART_RxCpltCallback を呼ぶ
 *   - HAL_GetTick: テストが決める時刻 [ms]
 *
 * ■ テストの内容
 *   1. 確かめの数(CRC32): "123456789" で CBF43926(zlib の CRC32 の決まった答え)。'\r' は数えない
 *   2. 数え始める前・数え終わったあとの文字は数えない
 *   3. 送る順番: 入れ物(4096 文字)を何周もしても、書いた順に送る
 *   4. XOFF のあいだは送らず、XON で続きを送る。XON・XOFF は受けた行には入れない
 *   5. stop の行(前後の空白は気にしない)を見つける。"stopx" は stop ではない
 *   6. 受けた行を、そのまま取り出せる
 *   7. XOFF のまま XON が来なくても、2 秒たてば uart_wait_free() が送るのを続ける
 */
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "drv/uart.h"
#include "usart.h"

USART_TypeDef fake_usart1;
UART_HandleTypeDef huart1 = {&fake_usart1, HAL_UART_STATE_READY, HAL_UART_STATE_READY, {115200}};  /* CubeMX の設定は 115200 のまま */

static int s_fail_count = 0;

static void check(bool ok, const char *message)
{
  if (ok) {
    printf("  成功: %s\n", message);
  } else {
    printf("  失敗: %s\n", message);
    s_fail_count = s_fail_count + 1;
  }
}

/* ---- HAL の代わり ---- */

#define SENT_MAX 40000
static uint8_t s_sent[SENT_MAX];     /* 送った文字(順番どおり) */
static uint32_t s_sent_count = 0;
static bool s_sending = false;       /* HAL が送っている途中か */
static bool s_double_send = false;   /* 送っている途中に、また送るよう頼まれた(uart.c の誤り) */
static bool s_auto_finish = false;   /* true なら、送るよう頼まれたらすぐ送り終わったことにする */
static uint8_t *s_rx_place = NULL;   /* 次の 1 文字を入れる場所 */
static uint32_t s_tick_ms = 0;
static uint32_t s_init_baud = 0;     /* HAL_UART_Init() に渡された速さ */
static bool s_fifo_enabled = false;  /* FIFO を使うようにしたか */
static uint32_t s_irq_priority = 99; /* USART1 の割り込みの優先度(99 は、まだ決めていない) */
static int s_error_count = 0;        /* Error_Handler() が呼ばれた回数 */

HAL_StatusTypeDef HAL_UART_Init(UART_HandleTypeDef *huart)
{
  s_init_baud = huart->Init.BaudRate;
  return HAL_OK;
}

HAL_StatusTypeDef HAL_UARTEx_SetTxFifoThreshold(UART_HandleTypeDef *huart, uint32_t threshold)
{
  (void)huart;
  (void)threshold;
  return HAL_OK;
}

HAL_StatusTypeDef HAL_UARTEx_SetRxFifoThreshold(UART_HandleTypeDef *huart, uint32_t threshold)
{
  (void)huart;
  (void)threshold;
  return HAL_OK;
}

HAL_StatusTypeDef HAL_UARTEx_EnableFifoMode(UART_HandleTypeDef *huart)
{
  (void)huart;
  s_fifo_enabled = true;
  return HAL_OK;
}

void HAL_NVIC_SetPriority(IRQn_Type irq, uint32_t preempt_priority, uint32_t sub_priority)
{
  (void)sub_priority;
  if (irq == USART1_IRQn) {
    s_irq_priority = preempt_priority;
  }
}

void Error_Handler(void)
{
  s_error_count = s_error_count + 1;
}

HAL_StatusTypeDef HAL_UART_Transmit_IT(UART_HandleTypeDef *huart, const uint8_t *data, uint16_t size)
{
  (void)huart;
  if (s_sending) {
    s_double_send = true;
    return HAL_BUSY;
  }
  for (uint16_t i = 0; i < size && s_sent_count < SENT_MAX; i++) {
    s_sent[s_sent_count] = data[i];
    s_sent_count = s_sent_count + 1;
  }
  s_sending = true;
  if (s_auto_finish) {
    s_sending = false;
    HAL_UART_TxCpltCallback(&huart1);
  }
  return HAL_OK;
}

HAL_StatusTypeDef HAL_UART_Receive_IT(UART_HandleTypeDef *huart, uint8_t *data, uint16_t size)
{
  (void)huart;
  (void)size;
  s_rx_place = data;
  return HAL_OK;
}

uint32_t HAL_GetTick(void)
{
  return s_tick_ms;
}

/* 送っている途中の分を、全部送り終わったことにする(割り込みが来たのと同じ) */
static void finish_sending(void)
{
  while (s_sending) {
    s_sending = false;
    HAL_UART_TxCpltCallback(&huart1);
  }
}

/* 1 文字受けたことにする(割り込みが来たのと同じ) */
static void receive_char(uint8_t ch)
{
  *s_rx_place = ch;
  HAL_UART_RxCpltCallback(&huart1);
}

static void receive_text(const char *text)
{
  for (size_t i = 0; i < strlen(text); i++) {
    receive_char((uint8_t)text[i]);
  }
}

static void write_text(const char *text)
{
  uart_write((const uint8_t *)text, strlen(text));
}

/* 次の文字(A → B → … → Z → A と回る) */
static uint8_t next_letter(uint8_t letter)
{
  if (letter >= 'Z') {
    return 'A';
  }
  return (uint8_t)(letter + 1);
}

/* ---- テスト ---- */

static void test_crc(void)
{
  printf("[1・2] 確かめの数\n");
  write_text("#BEGIN X\r\n");           /* 数え始める前: 数えない */
  uart_crc_start();
  write_text("1234\r56789");             /* '\r' は数えない */
  uint32_t length = 0;
  uint32_t crc = uart_crc_finish(&length);
  write_text("#END X\r\n");             /* 数え終わったあと: 数えない */
  finish_sending();
  unsigned long crc_value = crc;         /* printf の %lx・%lu で出すため、unsigned long の変数に入れる */
  unsigned long length_value = length;
  printf("  crc=%08lx len=%lu\n", crc_value, length_value);
  check(crc == 0xCBF43926U, "\"123456789\" の CRC32 は CBF43926(zlib と同じ)");
  check(length == 9, "'\\r' と、数え始める前・終わったあとの文字は数えない(9 文字)");
}

static void test_order(void)
{
  printf("[3] 送る順番(入れ物を何周もする)\n");
  s_sent_count = 0;
  uint8_t data[100];
  uint32_t written = 0;
  uint8_t letter = 'A';
  int rounds_since_finish = 0;
  for (int round = 0; round < 300; round++) {
    for (int i = 0; i < 100; i++) {
      data[i] = letter;
      letter = next_letter(letter);
    }
    uart_write(data, 100);
    written = written + 100;
    rounds_since_finish = rounds_since_finish + 1;
    if (rounds_since_finish >= 7) {
      finish_sending();   /* 7 回に 1 回送り終わる(入れ物の位置がいろいろな所で回るように) */
      rounds_since_finish = 0;
    }
  }
  finish_sending();
  bool same = s_sent_count == written;
  uint8_t expected = 'A';
  for (uint32_t i = 0; i < s_sent_count && same; i++) {
    if (s_sent[i] != expected) {
      same = false;
    }
    expected = next_letter(expected);
  }
  check(same, "30000 文字を、書いた順に全部送る(4096 文字の入れ物を何周もしても)");
  check(!s_double_send, "送っている途中に、HAL にまた送るよう頼まない");
  check(uart_get_dropped_count() == 0, "送り終わるのを待ちながら書けば、捨てる文字はない");
}

static void test_xon_xoff(void)
{
  printf("[4] XON・XOFF\n");
  s_sent_count = 0;
  receive_char(0x13);                    /* XOFF */
  write_text("hello");
  check(!s_sending && s_sent_count == 0, "XOFF のあいだは送らない");
  receive_char(0x11);                    /* XON */
  finish_sending();
  check(s_sent_count == 5 && memcmp(s_sent, "hello", 5) == 0, "XON で、止めていた分を送る");
  uint8_t ch = 0;
  check(!uart_read_char(&ch), "XON・XOFF は、受けた文字には入れない");
}

static void test_stop_and_lines(void)
{
  printf("[5・6] stop の行と、受けた行\n");
  receive_text(" stop \n");
  check(uart_take_stop_request(), "\" stop \" の行を stop と見る(前後の空白は気にしない)");
  check(!uart_take_stop_request(), "stop の印は、1 回取り出したら消える");
  receive_text("stopx\n");
  check(!uart_take_stop_request(), "\"stopx\" は stop ではない");
  /* ここまでに受けた行を読み捨てる */
  uint8_t ch = 0;
  while (uart_read_char(&ch)) {
  }
  receive_text("set log.div_ms 4\n");
  char line[64];
  int count = 0;
  while (uart_read_char(&ch) && count < 63) {
    line[count] = (char)ch;
    count = count + 1;
  }
  line[count] = '\0';
  check(strcmp(line, "set log.div_ms 4\n") == 0, "受けた行を、そのまま取り出せる");
}

static void test_xoff_timeout(void)
{
  printf("[7] XON が来ないとき\n");
  s_sent_count = 0;
  s_tick_ms = 1000;
  receive_char(0x13);                    /* XOFF(1000ms) */
  write_text("data");
  s_tick_ms = 3100;                      /* 2.1 秒たった。XON は来ていない */
  s_auto_finish = true;                  /* ここからは、送るとすぐ送り終わる */
  uart_wait_free(4095);                  /* 入れ物が空になるまで待つ(XOFF のままなら、いつまでも待つ) */
  s_auto_finish = false;
  check(s_sent_count == 4, "XOFF から 2 秒たっても XON が来なければ、送るのを続ける");
}

/* 起動したら 1Mbaud・FIFO・割り込みの優先度 1 になる(uart.c の「速さ」。2026-11-30) */
static void test_speed(void)
{
  printf("[0] 速さ\n");
  check(s_init_baud == 1000000, "uart_init() で 1Mbaud にする(CubeMX の 115200 から)");
  check(s_fifo_enabled, "FIFO を使う");
  check(s_irq_priority == 1, "USART1 の割り込みの優先度を 1 にする(4kHz の処理 2 より高く)");
  check(s_error_count == 0, "Error_Handler() は呼ばれない");
}

int main(void)
{
  uart_init();
  test_speed();
  test_crc();
  test_order();
  test_xon_xoff();
  test_stop_and_lines();
  test_xoff_timeout();
  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗: %d 件\n", s_fail_count);
  return 1;
}
