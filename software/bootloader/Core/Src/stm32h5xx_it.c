/*
 * stm32h5xx_it.c — ブートローダの割り込み: SysTick(HAL の 1ms)と USART1(1 文字受けた)
 * ほかの割り込みは使わない(startup の Default_Handler のまま)。
 */
#include "stm32h5xx_hal.h"
#include "boot_flash.h"

extern UART_HandleTypeDef huart1;   /* boot_uart.c */

/* 1ms ごと: HAL の時刻(HAL_GetTick)を進める */
void SysTick_Handler(void)
{
	HAL_IncTick();
}

/* USART1: HAL に任せる(1 文字受けたら HAL_UART_RxCpltCallback が呼ばれる) */
void USART1_IRQHandler(void)
{
	HAL_UART_IRQHandler(&huart1);
}

/* NMI: Flash の ECC の直せない誤り(2 ビット)でも来る。消す・書く途中で電源が切れた所を読んだとき。
 * 印を消し、「誤りがあった」と boot_flash.c に知らせて戻る(読んだ値は使わない)。
 * ここで止まると、起動するたびに止まり、BLE の @flash でも戻せなくなる(2026-11-29) */
void NMI_Handler(void)
{
	if (__HAL_FLASH_GET_FLAG(FLASH_FLAG_ECCD)) {
		__HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ECCD);
		boot_flash_note_ecc_error();
		return;
	}
	while (1) {
	}
}

/* 困ったとき(ふつうは来ない): 止まる */
void HardFault_Handler(void)
{
	while (1) {
	}
}
