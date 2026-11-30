/*
 * stm32h5xx_it.c — ブートローダの割り込み: SysTick(HAL の 1ms)と USART1(文字を受けた)
 * ほかの割り込みは使わない(startup の Default_Handler のまま)。
 */
#include "stm32h5xx_hal.h"
#include "boot_uart.h"

/* 1ms ごと: HAL の時刻(HAL_GetTick)を進める */
void SysTick_Handler(void)
{
	HAL_IncTick();
}

/* USART1: 届いた文字をリングバッファに入れる(App/boot_uart.c。1Mbaud に間に合うように、HAL の処理は使わない) */
void USART1_IRQHandler(void)
{
	boot_uart_irq();
}

/* 困ったとき(ふつうは来ない): 止まる */
void HardFault_Handler(void)
{
	while (1) {
	}
}
