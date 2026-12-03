/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file    i2c.c
  * @brief   I2C1 の設定(../../CUBEMX_SETUP.md の 6.1 章)。2026-12-03 に足した
  ******************************************************************************
  * 表示の LED 7 個を点ける LED ドライバ LP5009(U8)とつなぐ。ピンは PB8 = SCL、PB9 = SDA(AF4)。
  * 引き上げの抵抗は基板の上にある(R103・R104 4.7kΩ)ので、マイコンの中の引き上げは使わない。
  * 速さは 400kHz(LP5009 は 400kHz まで。データシート SLVSEH2B)。DMA・割り込みは使わず、
  * HAL_I2C_Mem_Write で書き終わるまで待つ(1 回 4 バイトで約 0.1ms。メインの処理からだけ呼ぶ。drv/led.c)。
  ******************************************************************************
  */
/* USER CODE END Header */

#include "i2c.h"

/* USER CODE BEGIN 0 */

/* USER CODE END 0 */

I2C_HandleTypeDef hi2c1;

/* I2C1: LP5009(400kHz) */
void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  /* Timing は I2C の時計(PCLK1 = 240MHz)から 400kHz を作る値。CubeMX が計算して入れる値を、手で計算した。
   * 中身は 4 つの数を 1 つにまとめたもの(TIMINGR レジスタ。RM0481 の I2C の章):
   *   PRESC  = 5  … 240MHz ÷ (5 + 1) = 40MHz、1 カウント = 25ns
   *   SCLDEL = 15 … データを変えてから SCL を上げるまで (15 + 1) × 25ns = 400ns(100ns + 立ち上がり 300ns 以上)
   *   SDADEL = 10 … SCL を下げてからデータを変えるまで 10 × 25ns = 250ns
   *   SCLH   = 35 … SCL の H の長さ (35 + 1) × 25ns = 0.9µs(0.6µs 以上)
   *   SCLL   = 55 … SCL の L の長さ (55 + 1) × 25ns = 1.4µs(1.3µs 以上)
   *   → 1 周期は 0.9 + 1.4 = 2.3µs と、線の立ち上がりなどの時間で約 2.5µs(約 390kHz)
   * 16 進で書くと、上の桁から PRESC(5)・0・SCLDEL(F)・SDADEL(A)・SCLH(23)・SCLL(37)の順に並ぶ */
  hi2c1.Init.Timing = 0x50FA2337;
  hi2c1.Init.OwnAddress1 = 0;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  hi2c1.Init.OwnAddress2 = 0;
  hi2c1.Init.OwnAddress2Masks = I2C_OA2_NOMASK;
  hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) {
    Error_Handler();
  }
  /* 線にのる短いノイズを消すフィルタ(アナログは使う、デジタルは使わない。CubeMX の初めの値と同じ) */
  if (HAL_I2CEx_ConfigAnalogFilter(&hi2c1, I2C_ANALOGFILTER_ENABLE) != HAL_OK) {
    Error_Handler();
  }
  if (HAL_I2CEx_ConfigDigitalFilter(&hi2c1, 0) != HAL_OK) {
    Error_Handler();
  }
}

/* I2C の時計とピンを設定する(HAL_I2C_Init から呼ばれる) */
void HAL_I2C_MspInit(I2C_HandleTypeDef *i2cHandle)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};

  if (i2cHandle->Instance == I2C1) {
    __HAL_RCC_I2C1_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    /* I2C の線はオープンドレイン(L に引くだけ。H は外の引き上げの抵抗で作る)。AF4 は ST のピンのデータで確かめた */
    GPIO_InitStruct.Pin = I2C_SCL_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_AF_OD;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
    GPIO_InitStruct.Alternate = GPIO_AF4_I2C1;
    HAL_GPIO_Init(I2C_SCL_GPIO_Port, &GPIO_InitStruct);
    GPIO_InitStruct.Pin = I2C_SDA_Pin;
    HAL_GPIO_Init(I2C_SDA_GPIO_Port, &GPIO_InitStruct);
  }
}

/* USER CODE BEGIN 1 */

/* USER CODE END 1 */
