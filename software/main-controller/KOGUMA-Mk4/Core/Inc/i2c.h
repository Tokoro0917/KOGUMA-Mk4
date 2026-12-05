/* USER CODE BEGIN Header */
/* i2c.h — i2c の初期化(CubeMX が作る形と同じ。中身は ../Src/i2c.c) */
/* USER CODE END Header */
#ifndef __I2C_H__
#define __I2C_H__

#ifdef __cplusplus
extern "C" {
#endif

#include "main.h"

/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

extern I2C_HandleTypeDef hi2c1;   /* 表示の LED のドライバ LP5009(U8)。2026-12-03 から */

void MX_I2C1_Init(void);

/* USER CODE BEGIN Prototypes */

/* USER CODE END Prototypes */

#ifdef __cplusplus
}
#endif

#endif
