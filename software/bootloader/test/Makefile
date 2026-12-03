# ブートローダの PC 上のテスト(2026-11-29)
#   make        ビルドしてテストを実行する
#   make clean  ビルドしたものを消す
#
#   test_boot  書き込みの流れ(本物の App/boot_lines.c・boot_flash.c・base64.c・crc32.c)。HAL は stub/ の代わり、
#              Flash は 0x08000000 に置いたメモリ(fake_flash.c)
#   test_boot_main  起動の判断と書き込みの待ち(本物の App/boot_main.c。main の名前をかえて呼ぶ)
#   test_fw.py 本物の tools/fw.py を、boot_host(本物の行の処理を TCP の口で動かすもの)につないで書く。pyserial がいる

APP_DIR = ../App
# boot_flash.c は Flash の番地(uint32_t)をポインタにして読む。PC(64 ビット)ではポインタのほうが大きいので gcc が
# 注意を出すが、テストの Flash は 4GB より下の番地(0x08000000)に置くので正しく動く。この注意だけ止める
CFLAGS = -std=c11 -Wall -Wextra -Werror -Wno-int-to-pointer-cast -O2 -g -Istub -I$(APP_DIR)
SOURCES = $(APP_DIR)/boot_lines.c $(APP_DIR)/boot_flash.c $(APP_DIR)/base64.c $(APP_DIR)/crc32.c fake_flash.c

test: test_boot test_boot_main boot_host
	./test_boot
	./test_boot_main
	python3 -B test_fw.py

test_boot: test_boot.c $(SOURCES) $(wildcard $(APP_DIR)/*.h) stub/stm32h5xx_hal.h fake_flash.h
	$(CC) $(CFLAGS) -o $@ test_boot.c $(SOURCES)

boot_host: boot_host.c $(SOURCES) $(wildcard $(APP_DIR)/*.h) stub/stm32h5xx_hal.h fake_flash.h
	$(CC) $(CFLAGS) -o $@ boot_host.c $(SOURCES)

# boot_main.c だけを、main の名前を boot_main_run にかえてコンパイルする(テストの main と分けるため、別にコンパイルする)
boot_main_run.o: $(APP_DIR)/boot_main.c $(wildcard $(APP_DIR)/*.h) stub/stm32h5xx_hal.h
	$(CC) $(CFLAGS) -Dmain=boot_main_run -c -o $@ $(APP_DIR)/boot_main.c

test_boot_main: test_boot_main.c boot_main_run.o stub/stm32h5xx_hal.h
	$(CC) $(CFLAGS) -o $@ test_boot_main.c boot_main_run.o

clean:
	rm -f test_boot test_boot_main boot_host boot_main_run.o

.PHONY: test clean
