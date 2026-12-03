/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file    stm32h5xx_hal_msp.c
  * @brief   HAL_Init() から呼ばれる、全体の初めの設定(CubeMX が作る形と同じ)
  ******************************************************************************
  * 周辺機能ごとの設定(時計・ピン・割り込み)は、adc.c・spi.c・tim.c・usart.c の *_MspInit にある。
  ******************************************************************************
  */
/* USER CODE END Header */

#include "main.h"

/* USER CODE BEGIN 0 */

/* USER CODE END 0 */

/* 全体の初めの設定 */
void HAL_MspInit(void)
{
  /* USER CODE BEGIN MspInit 0 */
  /* USB-C(UCPD1)の「電池切れのときの下げの抵抗」(dead battery)を切る(2026-11-29)。
   * PB13(IMU_SCK)と PB14(IMU_MISO。2026-12-03 から)は UCPD1_CC1・CC2 を兼ねるピン(データシート DS14258 のピンの表)で、
   * リセットのあとはこの機能が入っていて、ピンが弱く下げられることがある。MK4 は USB-C を使わない。
   * HAL の説明(stm32h5xx_hal_pwr_ex.c の HAL_PWREx_DisableUCPDDeadBattery)も「どの場合も切るのを勧める」 */
  HAL_PWREx_DisableUCPDDeadBattery();
  /* USER CODE END MspInit 0 */
}

/* USER CODE BEGIN 1 */

/* USER CODE END 1 */
