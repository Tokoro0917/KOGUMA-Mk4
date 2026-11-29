# ブートローダの PC 上のテスト(2026-11-29)
#   make        ビルドしてテストを実行する
#   make clean  ビルドしたものを消す
#
#   test_boot  書き込みの流れ(本物の App/boot_lines.c・boot_flash.c・base64.c・crc32.c)。HAL は stub/ の代わり、
#              Flash は 0x08000000 に置いたメモリ(test_boot.c の先頭)

APP_DIR = ../App
# boot_flash.c は Flash の番地(uint32_t)をポインタにして読む。PC(64 ビット)ではポインタのほうが大きいので gcc が
# 注意を出すが、テストの Flash は 4GB より下の番地(0x08000000)に置くので正しく動く。この注意だけ止める
CFLAGS = -std=c11 -Wall -Wextra -Werror -Wno-int-to-pointer-cast -O2 -g -Istub -I$(APP_DIR)
SOURCES = $(APP_DIR)/boot_lines.c $(APP_DIR)/boot_flash.c $(APP_DIR)/base64.c $(APP_DIR)/crc32.c

test: test_boot
	./test_boot

test_boot: test_boot.c $(SOURCES) $(wildcard $(APP_DIR)/*.h) stub/stm32h5xx_hal.h
	$(CC) $(CFLAGS) -o $@ test_boot.c $(SOURCES)

clean:
	rm -f test_boot

.PHONY: test clean
