/*
 * stub/usart.h — PC のテスト(test_uart.c)で、本物の App/drv/uart.c を動かすための、HAL の代わりの見出し(2026-11-29)
 *
 * uart.c が使う HAL の名前だけを、同じ名前で置く。中身(文字を送る・受ける)は test_uart.c が作る。
 * Makefile で -Istub を App/ より先に置くので、uart.c の #include "usart.h" はこれを読む(本物の Core/Inc/usart.h ではなく)
 */
#ifndef STUB_USART_H
#define STUB_USART_H

#include <stdint.h>

typedef enum {
  HAL_OK = 0,
  HAL_ERROR = 1,
  HAL_BUSY = 2,
  HAL_TIMEOUT = 3
} HAL_StatusTypeDef;

#define HAL_UART_STATE_READY 0x20U

typedef struct {
  int dummy;
} USART_TypeDef;

extern USART_TypeDef fake_usart1;
#define USART1 (&fake_usart1)

/* 設定(uart.c は速さだけを変える。2026-11-30 に 1Mbaud にしたとき足した) */
typedef struct {
  uint32_t BaudRate;
} UART_InitTypeDef;

typedef struct {
  USART_TypeDef *Instance;
  volatile uint32_t gState;
  volatile uint32_t RxState;
  UART_InitTypeDef Init;
} UART_HandleTypeDef;

#define UART_TXFIFO_THRESHOLD_1_8 0U
#define UART_RXFIFO_THRESHOLD_1_8 0U

/* 割り込みの番号(uart.c が USART1 の優先度を決めるときに使う) */
typedef enum {
  USART1_IRQn = 58
} IRQn_Type;

extern UART_HandleTypeDef huart1;

HAL_StatusTypeDef HAL_UART_Transmit_IT(UART_HandleTypeDef *huart, const uint8_t *data, uint16_t size);
HAL_StatusTypeDef HAL_UART_Receive_IT(UART_HandleTypeDef *huart, uint8_t *data, uint16_t size);
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart);
void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart);
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart);
uint32_t HAL_GetTick(void);
HAL_StatusTypeDef HAL_UART_Init(UART_HandleTypeDef *huart);
HAL_StatusTypeDef HAL_UARTEx_SetTxFifoThreshold(UART_HandleTypeDef *huart, uint32_t threshold);
HAL_StatusTypeDef HAL_UARTEx_SetRxFifoThreshold(UART_HandleTypeDef *huart, uint32_t threshold);
HAL_StatusTypeDef HAL_UARTEx_EnableFifoMode(UART_HandleTypeDef *huart);
void HAL_NVIC_SetPriority(IRQn_Type irq, uint32_t preempt_priority, uint32_t sub_priority);

/* 割り込みを止める・戻す(PC では割り込みがないので、何もしない) */
static inline uint32_t __get_PRIMASK(void)
{
  return 0;
}
static inline void __disable_irq(void)
{
}
static inline void __set_PRIMASK(uint32_t primask)
{
  (void)primask;
}

#endif /* STUB_USART_H */
