/*
 * flash_memory.c
 * Flash の保存場所を消す・書く・読む。ToraNeko.Mk3 の App/drv/flash_memory.c から(2026-11-28。STM32H562 に合わせた)
 * 保存場所と H562 の Flash の性質は flash_memory.h の先頭。
 *
 * ■ 書き方(H562)
 * 1 語を 16 バイトの組に入れる: 組の先頭の 4 バイトに語を、残りの 12 バイトに 0xFF を入れて、16 バイトを 1 回で書く
 * (HAL_FLASH_Program の FLASH_TYPEPROGRAM_QUADWORD)。index 番目の語の番地 = 保存場所の先頭 + index × 16。
 *
 * ■ 書いたあとに読むとき
 * 命令のキャッシュ(ICACHE)は Flash の中身を覚えている。書いた・消したあとは、古い中身を読まないように
 * キャッシュを捨てる(HAL_ICACHE_Invalidate。docs/firmware_memory.md の 5 章)。
 *
 * ■ 消す・書くあいだはキャッシュを切る(2026-11-29 のコードの見直しで足した)
 * ST の H5 の Flash の例は、Flash を書き換える前に ICACHE を切り(HAL_ICACHE_Disable)、終わってから入れ直している。
 * キャッシュが入ったまま、キャッシュされる場所(Flash)に書くと、ICACHE が「使い方の誤り」(ERRF)にするため。
 * 切っているあいだは、割り込みのプログラムを Flash から直接読むので少し遅くなるが、保存は走っていないときだけなので困らない。
 *
 * ■ 読めない所(ECC の 2 ビットの誤り)
 * 書いている・消しているあいだに電源が切れると、16 バイトの組が中途半端になり、読むと ECC の誤り(直せない 2 ビット)
 * になることがある。H5 はそのとき NMI の割り込みを起こす。flash_memory_take_ecc_error() で、それがバンク 2 の
 * 保存場所の誤りなら印を消して戻る(読んだ値はでたらめになるが、確かめの和で捨てられる)。
 */
#include "drv/flash_memory.h"

#include <string.h>

#include "main.h"

#define BANK2_START_ADDRESS 0x08080000U  /* バンク 2 の先頭 */
#define AREA_SECTOR_COUNT   4            /* 1 つの保存場所のセクタの数(32KB ÷ 8KB) */
#define SLOT_BYTES          16           /* 1 語に使う大きさ(書く単位) */

/* 保存場所 area の、バンク 2 の中のセクタの番号(0〜63)。GOAL = 0〜3、MAZE = 4〜7、PARAMS = 8〜11 */
static uint32_t area_first_sector(flash_area_t area)
{
  if (area == FLASH_AREA_MAZE) {
    return 4;
  }
  if (area == FLASH_AREA_PARAMS) {
    return 8;
  }
  return 0;
}

/* 保存場所 area の先頭の番地 */
static uint32_t area_address(flash_area_t area)
{
  return BANK2_START_ADDRESS + area_first_sector(area) * 0x2000U;  /* 1 セクタ = 8KB = 0x2000 */
}

/* 前の操作で残ったエラーの印を消す(残っていると、次の操作が失敗することがある) */
static void clear_error_flags(void)
{
  __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ALL_ERRORS);
}

/* 消す・書く前に呼ぶ: キャッシュを切り、Flash を書き換えられるようにし、前のエラーの印を消す(先頭のコメント) */
static void begin_change(void)
{
  HAL_ICACHE_Disable();
  HAL_FLASH_Unlock();
  clear_error_flags();
}

/* 消した・書いたあとに呼ぶ: Flash を書き換えられなくし、キャッシュを入れ直して、古い中身を捨てる */
static void end_change(void)
{
  HAL_FLASH_Lock();
  HAL_ICACHE_Enable();
  HAL_ICACHE_Invalidate();
}

/* NMI の割り込み(Core/Src/stm32h5xx_it.c)から呼ぶ。Flash の ECC の直せない誤り(2 ビット)が起きていて、
 * それがバンク 2(保存場所)なら、印を消して true を返す(先頭のコメントの「読めない所」)。
 * バンク 1(プログラム)の誤りや、ほかのわけの NMI なら false(そのときは止めるしかない) */
bool flash_memory_take_ecc_error(void)
{
  if (!__HAL_FLASH_GET_FLAG(FLASH_FLAG_ECCD)) {
    return false;  /* ECC の誤りではない */
  }
  /* ECCDETR の BK_ECC(誤りが起きたバンク)が 1 ならバンク 2。READ_BIT はその印だけを取り出す */
  if (READ_BIT(FLASH->ECCDETR, FLASH_ECCR_BK_ECC) == 0U) {
    return false;  /* バンク 1 = プログラムの所。読み続けると、また同じ誤りになる */
  }
  __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ECCD);
  return true;
}

/* 保存場所 area(32KB、セクタ 4 つ)を消す。どの語も 0xFFFFFFFF になる。うまくいったら true。
 * 約 8ms かかる。バンク 2 なので CPU は止まらないが、走っているときは呼ばない(ToraNeko と同じ決まり) */
bool flash_memory_erase(flash_area_t area)
{
  FLASH_EraseInitTypeDef erase;
  erase.TypeErase = FLASH_TYPEERASE_SECTORS;  /* セクタを消す */
  erase.Banks = FLASH_BANK_2;
  erase.Sector = area_first_sector(area);
  erase.NbSectors = AREA_SECTOR_COUNT;
  uint32_t error_sector = 0;                  /* 失敗したときに、そのセクタの番号が入る(使わない) */

  begin_change();
  HAL_StatusTypeDef status = HAL_FLASHEx_Erase(&erase, &error_sector);
  end_change();

  return status == HAL_OK;
}

/* 保存場所 area の index 番目の語(0 から数える)に value を書く。うまくいったら true。
 * 書けるのは、消したあとの語だけ */
bool flash_memory_write_word(flash_area_t area, int index, uint32_t value)
{
  if (index < 0 || index >= FLASH_AREA_WORD_COUNT) {
    return false;  /* 保存場所の外 */
  }
  uint32_t address = area_address(area) + index * SLOT_BYTES;
  /* 16 バイト = 4 語。先頭に書きたい語、残りは消したままの値 */
  uint32_t slot[4] = {value, FLASH_ERASED_WORD, FLASH_ERASED_WORD, FLASH_ERASED_WORD};

  begin_change();
  /* HAL_FLASH_Program の 3 つ目は「書く中身がある RAM の番地」を数として渡す決まりなので、配列の番地を uint32_t にして渡す */
  HAL_StatusTypeDef status = HAL_FLASH_Program(FLASH_TYPEPROGRAM_QUADWORD, address, (uint32_t)slot);
  end_change();

  return status == HAL_OK;
}

/* 保存場所 area の index 番目の語を読む。保存場所の外なら、消したあとの値を返す */
uint32_t flash_memory_read_word(flash_area_t area, int index)
{
  if (index < 0 || index >= FLASH_AREA_WORD_COUNT) {
    return FLASH_ERASED_WORD;
  }
  /* Flash は、RAM と同じように番地を指定して読める。index 番目の組の先頭の番地を「uint32_t の場所」とみなして読む */
  const volatile uint32_t *word = (const volatile uint32_t *)(area_address(area) + index * SLOT_BYTES);
  return *word;
}

/* ログの保存場所 block の、バンク 2 の中の最初のセクタの番号と、セクタの数
 * (LOG = 12〜44 の 33 個 = 264KB、EXPLORE = 45〜50 の 6 個 = 48KB。flash_memory.h の先頭) */
static uint32_t block_first_sector(flash_block_t block)
{
  if (block == FLASH_BLOCK_EXPLORE) {
    return 45;
  }
  return 12;
}

static uint32_t block_sector_count(flash_block_t block)
{
  if (block == FLASH_BLOCK_EXPLORE) {
    return 6;
  }
  return 33;
}

/* ログの保存場所 block の大きさ [バイト] */
uint32_t flash_memory_get_block_bytes(flash_block_t block)
{
  return block_sector_count(block) * 0x2000U;
}

/* ログの保存場所 block の先頭の番地 */
static uint32_t block_address(flash_block_t block)
{
  return BANK2_START_ADDRESS + block_first_sector(block) * 0x2000U;
}

/* ログの保存場所 block を全部消す(LOG は約 70ms。CPU は止まらない) */
bool flash_memory_erase_block(flash_block_t block)
{
  FLASH_EraseInitTypeDef erase;
  erase.TypeErase = FLASH_TYPEERASE_SECTORS;
  erase.Banks = FLASH_BANK_2;
  erase.Sector = block_first_sector(block);
  erase.NbSectors = block_sector_count(block);
  uint32_t error_sector = 0;

  begin_change();
  HAL_StatusTypeDef status = HAL_FLASHEx_Erase(&erase, &error_sector);
  end_change();
  return status == HAL_OK;
}

/* ログの保存場所 block の先頭から offset バイト目(16 の倍数)に、data の 16 バイトを書く。うまくいったら true */
bool flash_memory_write_block16(flash_block_t block, uint32_t offset, const uint8_t data[16])
{
  if (offset + 16 > flash_memory_get_block_bytes(block)) {
    return false;
  }
  /* HAL は書く中身を 4 バイトの数の並びとして読むので、4 バイトにそろった配列に写してから渡す */
  uint32_t slot[4];
  memcpy(slot, data, 16);
  begin_change();
  /* 3 つ目は「書く中身がある RAM の番地」を数として渡す決まり(flash_memory_write_word と同じ) */
  HAL_StatusTypeDef status = HAL_FLASH_Program(FLASH_TYPEPROGRAM_QUADWORD, block_address(block) + offset, (uint32_t)slot);
  end_change();
  return status == HAL_OK;
}

/* ログの保存場所 block の offset バイト目から length バイトを data に読む(全部書いたあと、HAL_ICACHE_Invalidate() は
 * flash_memory_erase_block() がしているが、書いたあとの古い中身を読まないように、読む前にもう一度捨てる) */
void flash_memory_read_block(flash_block_t block, uint32_t offset, uint8_t data[], uint32_t length)
{
  HAL_ICACHE_Invalidate();
  /* Flash は RAM と同じように番地で読めるので、その番地から memcpy で写す */
  memcpy(data, (const void *)(block_address(block) + offset), length);
}
