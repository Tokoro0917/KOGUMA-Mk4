/*
 * stub/main.h — PC のテスト(test_uart.c)で、本物の App/drv/uart.c を動かすための、main.h の代わり(2026-11-30)
 * uart.c が使うのは Error_Handler() だけ。中身は test_uart.c が作る(呼ばれたら失敗にする)
 */
#ifndef STUB_MAIN_H
#define STUB_MAIN_H

void Error_Handler(void);

#endif /* STUB_MAIN_H */
