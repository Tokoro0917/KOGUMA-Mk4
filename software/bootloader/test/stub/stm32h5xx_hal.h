/*
 * stub/stm32h5xx_hal.h — PC のテスト(test_boot.c)で、本物の App/boot_flash.c を動かすための、HAL の代わりの見出し(2026-11-29)
 *
 * boot_flash.c が使う名前だけを置く。Flash を消す・書くのは test_boot.c が作る(番地 0x08000000 に置いた、Flash の代わりのメモリ)。
 * 走るプログラムへ移る関数(boot_flash_jump_to_app)のためのレジスタ(SysTick・SCB・NVIC)は、ただの変数にする(テストでは呼ばない)。
 * 下の半分(GPIO・TAMP・時刻)は boot_main.c のため。中身は test_boot_main.c が作る(2026-11-30)
 */
#ifndef STUB_STM32H5XX_HAL_H
#define STUB_STM32H5XX_HAL_H

#include <stdint.h>

typedef enum {
  HAL_OK = 0,
  HAL_ERROR = 1
} HAL_StatusTypeDef;

typedef struct {
  uint32_t TypeErase;
  uint32_t Banks;
  uint32_t Sector;
  uint32_t NbSectors;
} FLASH_EraseInitTypeDef;

#define FLASH_TYPEERASE_SECTORS    1U
#define FLASH_BANK_1               1U
#define FLASH_TYPEPROGRAM_QUADWORD 2U
#define FLASH_FLAG_ALL_ERRORS      0xFFU
#define __HAL_FLASH_CLEAR_FLAG(flags) ((void)(flags))

HAL_StatusTypeDef HAL_FLASH_Unlock(void);
HAL_StatusTypeDef HAL_FLASH_Lock(void);
HAL_StatusTypeDef HAL_FLASH_Program(uint32_t type, uint32_t address, uintptr_t data_address);
HAL_StatusTypeDef HAL_FLASHEx_Erase(FLASH_EraseInitTypeDef *erase, uint32_t *sector_error);
HAL_StatusTypeDef HAL_RCC_DeInit(void);
HAL_StatusTypeDef HAL_DeInit(void);

/* 走るプログラムへ移るときに使うレジスタ(テストでは、ただの変数) */
typedef struct {
  volatile uint32_t CTRL;
} SysTick_Type;
typedef struct {
  volatile uint32_t ICSR;
  volatile uint32_t VTOR;
} SCB_Type;
typedef struct {
  volatile uint32_t ICER[8];
  volatile uint32_t ICPR[8];
} NVIC_Type;
extern SysTick_Type fake_systick;
extern SCB_Type fake_scb;
extern NVIC_Type fake_nvic;
#define SysTick (&fake_systick)
#define SCB (&fake_scb)
#define NVIC (&fake_nvic)
#define SCB_ICSR_PENDSTCLR_Msk 0x02000000U

static inline void __disable_irq(void)
{
}
static inline void __enable_irq(void)
{
}
static inline void __DSB(void)
{
}
static inline void __ISB(void)
{
}
static inline void __set_MSPLIM(uint32_t limit)
{
  (void)limit;
}
static inline void __set_MSP(uint32_t stack_top)
{
  (void)stack_top;
}

/* ---- boot_main.c のため ---- */

typedef enum {
  GPIO_PIN_RESET = 0,
  GPIO_PIN_SET = 1
} GPIO_PinState;

typedef struct {
  uint32_t Pin;
  uint32_t Mode;
  uint32_t Pull;
  uint32_t Speed;
} GPIO_InitTypeDef;

typedef struct {
  int dummy;
} GPIO_TypeDef;

typedef struct {
  volatile uint32_t BKP0R;
} TAMP_TypeDef;

extern GPIO_TypeDef fake_gpiob;
extern GPIO_TypeDef fake_gpioc;
extern TAMP_TypeDef fake_tamp;
#define GPIOB (&fake_gpiob)
#define GPIOC (&fake_gpioc)
#define TAMP (&fake_tamp)

#define GPIO_PIN_7               7U
#define GPIO_PIN_11              11U
#define GPIO_MODE_INPUT          0U
#define GPIO_MODE_OUTPUT_PP      1U
#define GPIO_NOPULL              0U
#define GPIO_SPEED_FREQ_LOW      0U
#define __HAL_RCC_GPIOB_CLK_ENABLE()  ((void)0)
#define __HAL_RCC_GPIOC_CLK_ENABLE()  ((void)0)
#define __HAL_RCC_RTCAPB_CLK_ENABLE() ((void)0)

HAL_StatusTypeDef HAL_Init(void);
void HAL_PWR_EnableBkUpAccess(void);
void HAL_GPIO_Init(GPIO_TypeDef *port, GPIO_InitTypeDef *init);
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *port, uint16_t pin);
void HAL_GPIO_WritePin(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState state);
void HAL_GPIO_TogglePin(GPIO_TypeDef *port, uint16_t pin);
uint32_t HAL_GetTick(void);
void HAL_Delay(uint32_t delay_ms);

#endif /* STUB_STM32H5XX_HAL_H */
