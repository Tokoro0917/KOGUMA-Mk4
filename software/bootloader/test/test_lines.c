/*
 * test_lines.c
 * ブートローダの行の処理(App/boot_lines.c)を PC の上で動かす。Flash の代わりに配列を使う(2026-11-30)
 *
 * 標準入力から 1 行ずつ読んで boot_lines_handle() に渡し、返事(boot_uart_send)を標準出力に出す。
 * 終わったら、Flash に書いた回数と、決まりに合わない書き方の回数を標準エラーに出す。
 * 送る側は run_test.py(tools/fw.py と同じ送り方で、行や返事を落とす)。
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "boot_config.h"
#include "boot_flash.h"
#include "boot_lines.h"
#include "crc32.h"

static uint8_t s_flash[APP_MAX_SIZE];  /* 走るプログラムの領域の代わり */
static int s_write_count = 0;          /* boot_flash_write() が呼ばれた回数 */
static int s_bad_write_count = 0;      /* 決まりに合わない書き方の回数(16 バイトの区切り・消えていない所に別の中身) */

int boot_flash_app_is_valid(void)
{
  return 1;
}

int boot_flash_erase_app(uint32_t length)
{
  (void)length;
  memset(s_flash, 0xFF, sizeof(s_flash));
  return 0;
}

/* 本物(App/boot_flash.c)と同じ決まりを確かめて、配列に書く */
int boot_flash_write(uint32_t offset, const uint8_t *data, uint32_t length, uint32_t image_length)
{
  s_write_count = s_write_count + 1;
  if (offset % PROGRAM_UNIT != 0U || offset + length > image_length) {
    s_bad_write_count = s_bad_write_count + 1;
    return -1;
  }
  if (length % PROGRAM_UNIT != 0U && offset + length != image_length) {
    s_bad_write_count = s_bad_write_count + 1;
    return -1;
  }
  for (uint32_t i = 0; i < length; i++) {
    if (s_flash[offset + i] != 0xFFU && s_flash[offset + i] != data[i]) {
      s_bad_write_count = s_bad_write_count + 1;
      return -1;
    }
    s_flash[offset + i] = data[i];
  }
  return 0;
}

uint32_t boot_flash_crc(uint32_t image_length)
{
  return crc32_update(0, s_flash, image_length);
}

int boot_flash_write_first_block(uint32_t image_length)
{
  (void)image_length;
  return 0;
}

void boot_flash_jump_to_app(void)
{
}

void boot_uart_send(const char *text)
{
  fputs(text, stdout);
  fflush(stdout);
}

int main(void)
{
  static char line[1000];
  while (fgets(line, sizeof(line), stdin) != NULL) {
    boot_lines_handle(line);
  }
  fprintf(stderr, "write=%d bad=%d finished=%d\n", s_write_count, s_bad_write_count, boot_lines_finished());
  return 0;
}
