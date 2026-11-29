/*
 * test_boot.c
 * ブートローダの書き込みの流れを、本物の App/boot_lines.c・boot_flash.c・base64.c・crc32.c で、PC の上で確かめる(2026-11-29)
 *
 * ブートローダが壊れると、書き込み器(SWD)がないと戻せない。書き込みの約束(docs/ble.md の 6 章、tools/fw.py)が
 * 変わらずに守られているかを、毎回確かめる。
 *
 * ■ Flash の代わり
 * 本物と同じ番地(0x08000000〜、512KB = バンク 1)にメモリを置く(mmap)。boot_flash.c はそこを読み書きする。
 * 消す・書くは HAL の代わり(stub/stm32h5xx_hal.h)をこのファイルで作り、本物と同じ決まりを確かめる:
 *   - 消すのはバンク 1 のセクタ 8〜63 だけ(ブートローダのセクタ 0〜7 を消さない)
 *   - 書くのは 16 バイトずつ、16 バイトそろえの番地、消えている所(0xFF)だけ(二度書きしない)
 *
 * ■ テストの内容
 *   1. ふつうの書き込み: 消す範囲、書いた中身、残りは 0xFF、終わったら「正しい」
 *   2. 途中で切れたとき: 先頭の 1KB は書かれていない(消えたまま)ので「正しくない」
 *   3. 返事が 1 つ消えて、同じ組が送り直されたとき: もう一度返事をし、二度書きしない
 *   4. 行が抜けたとき: #ERR fw gap を 1 回だけ返す(同じ所では 2 回目を返さない)
 *   5. 確かめの数(CRC)が違うとき: #ERR fw crc を返し、先頭を書かない(「正しくない」のまま)
 *   6. 長さが大きすぎるとき: #ERR fw length を返し、何も消さない
 *   7. @link の行・空の行には返事をしない。status には #BOOT ready を返す
 *
 * ビルドと実行(このフォルダで): make
 */
#define _GNU_SOURCE  /* mmap の MAP_FIXED_NOREPLACE を使うため */

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

#include "boot_config.h"
#include "boot_flash.h"
#include "boot_lines.h"
#include "crc32.h"
#include "stm32h5xx_hal.h"

#define FLASH_BASE_ADDRESS 0x08000000U
#define BANK_SIZE (512U * 1024U)
#define LINE_BYTES 192U                 /* tools/fw.py の LINE_BYTES と同じ(1 行で送る中身の大きさ) */

SysTick_Type fake_systick;
SCB_Type fake_scb;
NVIC_Type fake_nvic;

static uint8_t *s_flash = NULL;         /* 0x08000000 からのバンク 1 */
static int s_fail_count = 0;
static int s_reprogram_count = 0;       /* 消えていない所に書こうとした回数(0 でないといけない) */
static int s_bad_address_count = 0;     /* 走るプログラムの外・そろっていない番地に書こうとした回数 */
static int s_bad_erase_count = 0;       /* セクタ 8〜63 の外を消そうとした回数 */
static int s_erase_count = 0;
static uint32_t s_erased_first = 0;     /* 最後に消した最初のセクタ */
static uint32_t s_erased_count = 0;     /* 最後に消したセクタの数 */
static char s_replies[64][64];          /* ブートローダの返事(新しいものから消す) */
static int s_reply_count = 0;

static void check(bool ok, const char *message)
{
  if (ok) {
    printf("  成功: %s\n", message);
  } else {
    printf("  失敗: %s\n", message);
    s_fail_count = s_fail_count + 1;
  }
}

/* ---- HAL と UART の代わり ---- */

HAL_StatusTypeDef HAL_FLASH_Unlock(void)
{
  return HAL_OK;
}

HAL_StatusTypeDef HAL_FLASH_Lock(void)
{
  return HAL_OK;
}

HAL_StatusTypeDef HAL_FLASH_Program(uint32_t type, uint32_t address, uintptr_t data_address)
{
  uint32_t aligned = address / PROGRAM_UNIT * PROGRAM_UNIT;
  if (type != FLASH_TYPEPROGRAM_QUADWORD || aligned != address || address < APP_BASE
      || address + PROGRAM_UNIT > APP_BASE + APP_MAX_SIZE) {
    s_bad_address_count = s_bad_address_count + 1;
    return HAL_ERROR;
  }
  uint8_t *place = &s_flash[address - FLASH_BASE_ADDRESS];
  for (uint32_t i = 0; i < PROGRAM_UNIT; i++) {
    if (place[i] != 0xFFU) {
      s_reprogram_count = s_reprogram_count + 1;
      return HAL_ERROR;
    }
  }
  memcpy(place, (const void *)data_address, PROGRAM_UNIT);
  return HAL_OK;
}

HAL_StatusTypeDef HAL_FLASHEx_Erase(FLASH_EraseInitTypeDef *erase, uint32_t *sector_error)
{
  (void)sector_error;
  s_erase_count = s_erase_count + 1;
  if (erase->Banks != FLASH_BANK_1 || erase->Sector < APP_FIRST_SECTOR || erase->Sector + erase->NbSectors > 64U) {
    s_bad_erase_count = s_bad_erase_count + 1;
    return HAL_ERROR;
  }
  s_erased_first = erase->Sector;
  s_erased_count = erase->NbSectors;
  memset(&s_flash[erase->Sector * SECTOR_SIZE], 0xFF, erase->NbSectors * SECTOR_SIZE);
  return HAL_OK;
}

HAL_StatusTypeDef HAL_RCC_DeInit(void)
{
  return HAL_OK;
}

HAL_StatusTypeDef HAL_DeInit(void)
{
  return HAL_OK;
}

void boot_uart_send(const char *text)
{
  if (s_reply_count < 64) {
    strncpy(s_replies[s_reply_count], text, 63);
    s_replies[s_reply_count][63] = '\0';
    s_reply_count = s_reply_count + 1;
  }
}

/* ---- PC の側(tools/fw.py と同じ形の行を作る) ---- */

/* 3 バイトずつ、64 種類の文字 4 つにする(base64)。ビット演算を使わず、掛け算と割り算で書く */
static void encode_base64(const uint8_t *data, uint32_t length, char *out)
{
  static const char table[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  uint32_t out_pos = 0;
  for (uint32_t i = 0; i < length; i = i + 3) {
    uint32_t b0 = data[i];
    uint32_t b1 = 0;
    uint32_t b2 = 0;
    if (i + 1 < length) {
      b1 = data[i + 1];
    }
    if (i + 2 < length) {
      b2 = data[i + 2];
    }
    uint32_t n = b0 * 65536U + b1 * 256U + b2;       /* 24 ビットの数 */
    uint32_t c0 = n / 262144U;                        /* 上から 6 ビットずつ */
    uint32_t c1 = n / 4096U - c0 * 64U;
    uint32_t c2 = n / 64U - (n / 4096U) * 64U;
    uint32_t c3 = n - (n / 64U) * 64U;
    out[out_pos] = table[c0];
    out[out_pos + 1] = table[c1];
    out[out_pos + 2] = '=';
    out[out_pos + 3] = '=';
    if (i + 1 < length) {
      out[out_pos + 2] = table[c2];
    }
    if (i + 2 < length) {
      out[out_pos + 3] = table[c3];
    }
    out_pos = out_pos + 4;
  }
  out[out_pos] = '\0';
}

/* 1 行をブートローダに渡す(boot_lines_handle は行を書きかえるので、写してから渡す) */
static void send_line(const char *text)
{
  char line[LINE_MAX + 1];
  strncpy(line, text, LINE_MAX);
  line[LINE_MAX] = '\0';
  boot_lines_handle(line);
}

static void send_begin(uint32_t length, uint32_t crc)
{
  char line[64];
  unsigned long length_value = length;   /* printf の %lu・%lx で出すため、unsigned long の変数に入れる */
  unsigned long crc_value = crc;
  snprintf(line, sizeof(line), "fw begin %lu %08lx\n", length_value, crc_value);
  send_line(line);
}

/* image の offset から 1 行(最大 LINE_BYTES)を送る。送ったバイト数を返す */
static uint32_t send_data_line(const uint8_t *image, uint32_t image_length, uint32_t offset)
{
  uint32_t length = image_length - offset;
  if (length > LINE_BYTES) {
    length = LINE_BYTES;
  }
  char base64[300];
  encode_base64(&image[offset], length, base64);
  char line[LINE_MAX + 1];
  unsigned long offset_value = offset;
  snprintf(line, sizeof(line), "fw %lu %s\n", offset_value, base64);
  send_line(line);
  return length;
}

/* 全部の行を送る(skip_offset の行だけ送らない。送らないときは 0xFFFFFFFF) */
static void send_all(const uint8_t *image, uint32_t image_length, uint32_t skip_offset)
{
  uint32_t offset = 0;
  while (offset < image_length) {
    uint32_t length = LINE_BYTES;
    if (offset != skip_offset) {
      length = send_data_line(image, image_length, offset);
    } else if (image_length - offset < LINE_BYTES) {
      length = image_length - offset;
    }
    offset = offset + length;
  }
}

/* いちばん新しい返事が text で始まるか */
static bool last_reply_is(const char *text)
{
  if (s_reply_count == 0) {
    return false;
  }
  return strncmp(s_replies[s_reply_count - 1], text, strlen(text)) == 0;
}

/* text で始まる返事の数 */
static int count_replies(const char *text)
{
  int count = 0;
  for (int i = 0; i < s_reply_count; i++) {
    if (strncmp(s_replies[i], text, strlen(text)) == 0) {
      count = count + 1;
    }
  }
  return count;
}

/* 走るプログラムの見本: 先頭はベクタテーブル(スタックの初めの値と、リセットの番地)、あとはでたらめ */
static void make_image(uint8_t *image, uint32_t length, unsigned int seed)
{
  srand(seed);
  for (uint32_t i = 0; i < length; i++) {
    image[i] = (uint8_t)(rand() / 7);
  }
  uint32_t stack_top = 0x20050000U;
  uint32_t reset_handler = APP_BASE + 0x201U;   /* 走るプログラムの中で、Thumb の印(いちばん下が 1)つき */
  memcpy(&image[0], &stack_top, 4);
  memcpy(&image[4], &reset_handler, 4);
}

/* 前の走るプログラムが入っていたことにする(消えていない、0 でうめる) */
static void fill_old_app(void)
{
  memset(&s_flash[APP_BASE - FLASH_BASE_ADDRESS], 0x00, APP_MAX_SIZE);
  s_reply_count = 0;
}

/* ---- テスト ---- */

static uint8_t s_image[APP_MAX_SIZE];

static void test_normal_write(void)
{
  printf("[1] ふつうの書き込み\n");
  uint32_t length = 50001;               /* 16 でも 192 でも割り切れない長さ */
  make_image(s_image, length, 1);
  uint32_t crc = crc32_update(0, s_image, length);
  fill_old_app();
  send_begin(length, crc);
  check(last_reply_is("#OK fw begin"), "fw begin に #OK fw begin を返す");
  check(s_erased_first == 8 && s_erased_count == 7, "消すのはバンク 1 のセクタ 8 から、50001 バイトが入る 7 つ(56KB)だけ");
  send_all(s_image, length, 0xFFFFFFFFU);
  check(count_replies("#OK fw ") - 1 == 13, "4KB ごと(と最後)に #OK fw <位置> を返す(12 回 + 最後の 1 回)");
  send_line("fw end\n");
  check(last_reply_is("#OK fw end"), "fw end に #OK fw end を返す(CRC が合った)");
  const uint8_t *app = &s_flash[APP_BASE - FLASH_BASE_ADDRESS];
  check(memcmp(app, s_image, length) == 0, "書いた中身が、送った中身と同じ");
  bool tail_erased = true;
  for (uint32_t i = length; i < 7U * SECTOR_SIZE; i++) {
    if (app[i] != 0xFFU) {
      tail_erased = false;
    }
  }
  check(tail_erased, "中身のあとは 0xFF(消えたまま。最後の 16 バイトの残りも 0xFF でうめる)");
  check(boot_flash_app_is_valid() == 1, "書き終わったら、走るプログラムが「正しい」");
  check(boot_lines_finished() == 1, "書き終わったら、走るプログラムへ移ってよい");
}

static void test_interrupted(void)
{
  printf("[2] 途中で切れたとき\n");
  uint32_t length = 20000;
  make_image(s_image, length, 2);
  fill_old_app();
  send_begin(length, crc32_update(0, s_image, length));
  for (uint32_t offset = 0; offset < 10000; offset = offset + LINE_BYTES) {
    send_data_line(s_image, length, offset);
  }
  const uint8_t *app = &s_flash[APP_BASE - FLASH_BASE_ADDRESS];
  bool first_erased = true;
  for (uint32_t i = 0; i < FIRST_BLOCK_SIZE; i++) {
    if (app[i] != 0xFFU) {
      first_erased = false;
    }
  }
  check(first_erased, "先頭の 1KB は、fw end まで書かない(消えたまま)");
  check(boot_flash_app_is_valid() == 0, "途中で切れたら、走るプログラムは「正しくない」(書き込みを待つ)");
}

static void test_resend(void)
{
  printf("[3] 返事が消えて、同じ組が送り直されたとき\n");
  uint32_t length = 12288;
  make_image(s_image, length, 3);
  fill_old_app();
  send_begin(length, crc32_update(0, s_image, length));
  /* はじめの 4KB の組(0〜4223)を送る。返事 #OK fw 4224 は PC に届かなかったことにして、同じ組をもう一度送る */
  uint32_t offset = 0;
  while (offset < 4224) {
    offset = offset + send_data_line(s_image, length, offset);
  }
  offset = 0;
  while (offset < 4224) {
    offset = offset + send_data_line(s_image, length, offset);
  }
  check(count_replies("#OK fw 4224") == 2, "送り直された組にも、もう一度 #OK fw 4224 を返す");
  check(s_reprogram_count == 0, "同じ中身は書き直さない(二度書きしない)");
  send_all(s_image, length, 0xFFFFFFFFU);
  send_line("fw end\n");
  check(last_reply_is("#OK fw end"), "そのまま最後まで書ける");
}

static void test_gap(void)
{
  printf("[4] 行が抜けたとき\n");
  uint32_t length = 8000;
  make_image(s_image, length, 4);
  fill_old_app();
  send_begin(length, crc32_update(0, s_image, length));
  send_all(s_image, length, 192U * 3U);   /* 4 行目(576〜767)が届かなかった */
  check(count_replies("#ERR fw gap 576") == 1, "抜けた所を #ERR fw gap 576 で知らせる(同じ所では 1 回だけ)");
  send_all(s_image, length, 0xFFFFFFFFU); /* PC が送り直す */
  send_line("fw end\n");
  check(last_reply_is("#OK fw end"), "送り直せば、最後まで書ける");
}

static void test_bad_crc(void)
{
  printf("[5] 確かめの数(CRC)が違うとき\n");
  uint32_t length = 6000;
  make_image(s_image, length, 5);
  fill_old_app();
  send_begin(length, crc32_update(0, s_image, length) + 1U);
  send_all(s_image, length, 0xFFFFFFFFU);
  send_line("fw end\n");
  check(last_reply_is("#ERR fw crc"), "CRC が合わなければ #ERR fw crc を返す");
  check(boot_flash_app_is_valid() == 0, "先頭を書かないので、走るプログラムは「正しくない」のまま");
}

static void test_too_long(void)
{
  printf("[6] 長さが大きすぎるとき\n");
  fill_old_app();
  int erase_count_before = s_erase_count;
  send_begin(APP_MAX_SIZE + 1U, 0);
  check(last_reply_is("#ERR fw length"), "448KB を超える長さには #ERR fw length を返す");
  check(s_erase_count == erase_count_before, "何も消さない");
}

static void test_other_lines(void)
{
  printf("[7] ほかの行\n");
  s_reply_count = 0;
  send_line("@link up\n");
  send_line("\n");
  check(s_reply_count == 0, "@link の行・空の行には返事をしない(fw.py が fw begin の返事とまちがえないように)");
  send_line("status\n");
  check(last_reply_is("#BOOT ready"), "status には #BOOT ready を返す");
}

int main(void)
{
  void *place = mmap((void *)(uintptr_t)FLASH_BASE_ADDRESS, BANK_SIZE, PROT_READ | PROT_WRITE,
                     MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
  if (place != (void *)(uintptr_t)FLASH_BASE_ADDRESS) {
    printf("Flash の代わりのメモリを 0x08000000 に置けない\n");
    return 1;
  }
  s_flash = (uint8_t *)place;
  memset(s_flash, 0x00, BANK_SIZE);

  test_normal_write();
  test_interrupted();
  test_resend();
  test_gap();
  test_bad_crc();
  test_too_long();
  test_other_lines();
  check(s_bad_address_count == 0, "走るプログラムの外・そろっていない番地には、一度も書かない");
  check(s_bad_erase_count == 0, "バンク 1 のセクタ 8〜63 の外は、一度も消さない");
  check(s_reprogram_count == 0, "消えていない所には、一度も書かない");

  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗: %d 件\n", s_fail_count);
  return 1;
}
