/*
 * fake_flash.c — PC のテストで使う、Flash の代わりのメモリと HAL の代わり(2026-11-30。test_boot.c から分けた)
 * 決まりは fake_flash.h の先頭
 */
#define _GNU_SOURCE  /* mmap の MAP_FIXED_NOREPLACE を使うため */

#include "fake_flash.h"

#include <string.h>
#include <sys/mman.h>

#include "boot_config.h"
#include "stm32h5xx_hal.h"

/* 走るプログラムへ移るときに使うレジスタ(stub/stm32h5xx_hal.h。テストでは、ただの変数) */
SysTick_Type fake_systick;
SCB_Type fake_scb;
NVIC_Type fake_nvic;

int fake_flash_reprogram_count = 0;
int fake_flash_bad_address_count = 0;
int fake_flash_bad_erase_count = 0;
int fake_flash_erase_count = 0;
uint32_t fake_flash_erased_first = 0;
uint32_t fake_flash_erased_count = 0;

static uint8_t *s_flash = NULL;   /* 0x08000000 からのバンク 1 */

bool fake_flash_init(void)
{
  /* Flash の代わりのメモリを、本物と同じ番地 0x08000000 に置く(boot_flash.c は番地を数で持ち、そのまま読み書きするため)。
   * PROT_READ・PROT_WRITE: 読み書きできる。MAP_PRIVATE・MAP_ANONYMOUS: ファイルに結びつかない、ただのメモリ。
   * MAP_FIXED_NOREPLACE: その番地ちょうどに置く(ほかのものが置いてあれば失敗にする。上書きしない) */
  void *place = mmap((void *)(uintptr_t)FLASH_BASE_ADDRESS, BANK_SIZE, PROT_READ | PROT_WRITE,
                     MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
  if (place != (void *)(uintptr_t)FLASH_BASE_ADDRESS) {
    return false;
  }
  s_flash = (uint8_t *)place;
  memset(s_flash, 0x00, BANK_SIZE);
  return true;
}

void fake_flash_fill_old_app(void)
{
  memset(&s_flash[APP_BASE - FLASH_BASE_ADDRESS], 0x00, APP_MAX_SIZE);
}

const uint8_t *fake_flash_app(void)
{
  return &s_flash[APP_BASE - FLASH_BASE_ADDRESS];
}

/* ---- HAL の代わり ---- */

HAL_StatusTypeDef HAL_FLASH_Unlock(void)
{
  return HAL_OK;
}

HAL_StatusTypeDef HAL_FLASH_Lock(void)
{
  return HAL_OK;
}

/* 16 バイトを書く。本物の Flash と同じく、消えていない所には書けない */
HAL_StatusTypeDef HAL_FLASH_Program(uint32_t type, uint32_t address, uintptr_t data_address)
{
  uint32_t aligned = address / PROGRAM_UNIT * PROGRAM_UNIT;
  if (type != FLASH_TYPEPROGRAM_QUADWORD || aligned != address || address < APP_BASE
      || address + PROGRAM_UNIT > APP_BASE + APP_MAX_SIZE) {
    fake_flash_bad_address_count = fake_flash_bad_address_count + 1;
    return HAL_ERROR;
  }
  uint8_t *place = &s_flash[address - FLASH_BASE_ADDRESS];
  for (uint32_t i = 0; i < PROGRAM_UNIT; i++) {
    if (place[i] != 0xFFU) {
      fake_flash_reprogram_count = fake_flash_reprogram_count + 1;
      return HAL_ERROR;
    }
  }
  memcpy(place, (const void *)data_address, PROGRAM_UNIT);
  return HAL_OK;
}

/* セクタを消す(0xFF にする)。バンク 1 のセクタ 8〜63 の外は消さない */
HAL_StatusTypeDef HAL_FLASHEx_Erase(FLASH_EraseInitTypeDef *erase, uint32_t *sector_error)
{
  (void)sector_error;
  fake_flash_erase_count = fake_flash_erase_count + 1;
  if (erase->Banks != FLASH_BANK_1 || erase->Sector < APP_FIRST_SECTOR || erase->Sector + erase->NbSectors > 64U) {
    fake_flash_bad_erase_count = fake_flash_bad_erase_count + 1;
    return HAL_ERROR;
  }
  fake_flash_erased_first = erase->Sector;
  fake_flash_erased_count = erase->NbSectors;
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
