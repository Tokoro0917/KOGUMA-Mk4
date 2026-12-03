/*
 * fake_flash.h — PC のテストで使う、Flash の代わりのメモリと HAL の代わり(test_boot.c と boot_host.c で使う。2026-11-30)
 *
 * 本物と同じ番地(0x08000000〜、512KB = バンク 1)にメモリを置く。boot_flash.c はそこを読み書きする。
 * 消す・書く(HAL_FLASHEx_Erase・HAL_FLASH_Program)は fake_flash.c が作り、本物と同じ決まりを確かめて数える:
 *   - 消すのはバンク 1 のセクタ 8〜63 だけ(ブートローダのセクタ 0〜7 を消さない)
 *   - 書くのは 16 バイトずつ、16 バイトそろえの番地、消えている所(0xFF)だけ(二度書きしない)
 */
#ifndef FAKE_FLASH_H
#define FAKE_FLASH_H

#include <stdbool.h>
#include <stdint.h>

#define FLASH_BASE_ADDRESS 0x08000000U
#define BANK_SIZE (512U * 1024U)

extern int fake_flash_reprogram_count;     /* 消えていない所に書こうとした回数(0 でないといけない) */
extern int fake_flash_bad_address_count;   /* 走るプログラムの外・そろっていない番地に書こうとした回数 */
extern int fake_flash_bad_erase_count;     /* セクタ 8〜63 の外を消そうとした回数 */
extern int fake_flash_erase_count;         /* 消した回数 */
extern uint32_t fake_flash_erased_first;   /* 最後に消した最初のセクタ */
extern uint32_t fake_flash_erased_count;   /* 最後に消したセクタの数 */

/* Flash の代わりのメモリを 0x08000000 に置く。置けなければ false */
bool fake_flash_init(void);

/* 前の走るプログラムが入っていたことにする(消えていない、0 でうめる) */
void fake_flash_fill_old_app(void);

/* 走るプログラムの先頭(0x08010000)のメモリ */
const uint8_t *fake_flash_app(void);

#endif
