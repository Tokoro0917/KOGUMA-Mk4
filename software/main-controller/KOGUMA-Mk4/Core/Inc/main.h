/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : ピンの名前(CubeMX の User Label と同じ形)と、main.c の宣言
  ******************************************************************************
  * KOGUMA MK4(STM32H562RGV6)。2026-11-28 に Claude が手で書いた(CubeMX を使える環境がなかったため)。
  * CubeMX が作るファイルと同じ形にしてあるので、あとで CubeMX で .ioc を作って生成し直しても、
  * USER CODE 欄と App/ はそのまま残る。ピンは docs/pinmap.md、設定は ../CUBEMX_SETUP.md。
  ******************************************************************************
  */
/* USER CODE END Header */

#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32h5xx_hal.h"

/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

void Error_Handler(void);

/* ピンの名前(docs/pinmap.md の割り当て表)。2026-12-03 にピンの割り当てを並べ直した
 * (docs/plan_2026-12-03_pins_place.md。表示の LED 7 個は I2C の LED ドライバ LP5009 へ移したので、ここにはない) */
/* 右の辺(1〜17 番ピン) */
#define ENC_R_CS_Pin GPIO_PIN_13
#define ENC_R_CS_GPIO_Port GPIOC
#define SW_Pin GPIO_PIN_14
#define SW_GPIO_Port GPIOC
#define ENC_CAL_Pin GPIO_PIN_15
#define ENC_CAL_GPIO_Port GPIOC
#define BATT_Pin GPIO_PIN_0
#define BATT_GPIO_Port GPIOC
#define FAN_ISENSE_Pin GPIO_PIN_1
#define FAN_ISENSE_GPIO_Port GPIOC
#define WALL_L_Pin GPIO_PIN_2
#define WALL_L_GPIO_Port GPIOC
#define WALL_FR_Pin GPIO_PIN_3
#define WALL_FR_GPIO_Port GPIOC
#define WALL_LED_L_Pin GPIO_PIN_0
#define WALL_LED_L_GPIO_Port GPIOA
#define WALL_LED_FR_Pin GPIO_PIN_1
#define WALL_LED_FR_GPIO_Port GPIOA
#define BUZZER_Pin GPIO_PIN_2
#define BUZZER_GPIO_Port GPIOA
#define LED_STATUS1_Pin GPIO_PIN_3
#define LED_STATUS1_GPIO_Port GPIOA
/* 前の辺(18〜34 番ピン) */
#define LED_FRONT_Pin GPIO_PIN_4
#define LED_FRONT_GPIO_Port GPIOA
#define ENC_SCK_Pin GPIO_PIN_5
#define ENC_SCK_GPIO_Port GPIOA
#define ENC_MISO_Pin GPIO_PIN_6
#define ENC_MISO_GPIO_Port GPIOA
#define ENC_MOSI_Pin GPIO_PIN_7
#define ENC_MOSI_GPIO_Port GPIOA
#define WALL_R_Pin GPIO_PIN_4
#define WALL_R_GPIO_Port GPIOC
#define WALL_FL_Pin GPIO_PIN_5
#define WALL_FL_GPIO_Port GPIOC
#define MOT_R_I_Pin GPIO_PIN_0
#define MOT_R_I_GPIO_Port GPIOB
#define MOT_L_I_Pin GPIO_PIN_1
#define MOT_L_I_GPIO_Port GPIOB
#define WALL_LED_R_Pin GPIO_PIN_10
#define WALL_LED_R_GPIO_Port GPIOB
#define WALL_LED_FL_Pin GPIO_PIN_11
#define WALL_LED_FL_GPIO_Port GPIOB
#define LED_STATUS0_Pin GPIO_PIN_12
#define LED_STATUS0_GPIO_Port GPIOB
/* 左の辺(35〜51 番ピン) */
#define IMU_SCK_Pin GPIO_PIN_13
#define IMU_SCK_GPIO_Port GPIOB
#define IMU_MISO_Pin GPIO_PIN_14
#define IMU_MISO_GPIO_Port GPIOB
#define IMU_MOSI_Pin GPIO_PIN_15
#define IMU_MOSI_GPIO_Port GPIOB
#define IMU_INT_Pin GPIO_PIN_11
#define IMU_INT_GPIO_Port GPIOD
#define IMU_CS_Pin GPIO_PIN_12
#define IMU_CS_GPIO_Port GPIOD
#define ENC_L_CS_Pin GPIO_PIN_6
#define ENC_L_CS_GPIO_Port GPIOC
#define MOT_nFAULT_Pin GPIO_PIN_9
#define MOT_nFAULT_GPIO_Port GPIOC
#define MOT_L_IN1_Pin GPIO_PIN_8
#define MOT_L_IN1_GPIO_Port GPIOA
#define MOT_L_IN2_Pin GPIO_PIN_9
#define MOT_L_IN2_GPIO_Port GPIOA
#define MOT_R_IN1_Pin GPIO_PIN_10
#define MOT_R_IN1_GPIO_Port GPIOA
#define MOT_R_IN2_Pin GPIO_PIN_11
#define MOT_R_IN2_GPIO_Port GPIOA
/* モータードライバのスリープ(2026-12-03 に PB2 から。ドライバの側の辺で、線が短い) */
#define MOT_EN_Pin GPIO_PIN_12
#define MOT_EN_GPIO_Port GPIOA
/* 後ろの辺(52〜68 番ピン) */
#define FAN_PWM_Pin GPIO_PIN_5
#define FAN_PWM_GPIO_Port GPIOB
#define UART_TX_Pin GPIO_PIN_6
#define UART_TX_GPIO_Port GPIOB
#define UART_RX_Pin GPIO_PIN_7
#define UART_RX_GPIO_Port GPIOB
#define I2C_SCL_Pin GPIO_PIN_8
#define I2C_SCL_GPIO_Port GPIOB
#define I2C_SDA_Pin GPIO_PIN_9
#define I2C_SDA_GPIO_Port GPIOB
/* 使わないピン(浮かせないように出力の L にする。gpio.c)。
 * PB2・PC11・PE0 は、どこにもつないでいない(PB2 は 2026-12-03 に MOT_EN を PA12 へ移して空いた)。PA15・PB4 はリセットのあと中で引き上げられるピン(JTAG)だが、
 * 使わないので、ほかと同じく L にする。PB3 も JTAG のピン(SWD だけ使うので、ふつうのピンにしてよい) */
#define SPARE_PB2_Pin GPIO_PIN_2
#define SPARE_PB2_GPIO_Port GPIOB
#define SPARE_PC7_Pin GPIO_PIN_7
#define SPARE_PC7_GPIO_Port GPIOC
#define SPARE_PC8_Pin GPIO_PIN_8
#define SPARE_PC8_GPIO_Port GPIOC
#define SPARE_PA15_Pin GPIO_PIN_15
#define SPARE_PA15_GPIO_Port GPIOA
#define SPARE_PC10_Pin GPIO_PIN_10
#define SPARE_PC10_GPIO_Port GPIOC
#define SPARE_PC11_Pin GPIO_PIN_11
#define SPARE_PC11_GPIO_Port GPIOC
#define SPARE_PC12_Pin GPIO_PIN_12
#define SPARE_PC12_GPIO_Port GPIOC
#define SPARE_PB3_Pin GPIO_PIN_3
#define SPARE_PB3_GPIO_Port GPIOB
#define SPARE_PB4_Pin GPIO_PIN_4
#define SPARE_PB4_GPIO_Port GPIOB
#define SPARE_PE0_Pin GPIO_PIN_0
#define SPARE_PE0_GPIO_Port GPIOE

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
