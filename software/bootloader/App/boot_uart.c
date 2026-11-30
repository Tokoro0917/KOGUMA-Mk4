/*
 * boot_uart.c — ブートローダの UART(USART1、PB6 = 送る、PB7 = 受ける、1Mbaud)
 *
 * 走るプログラムと同じ USART1・同じ速さ(2026-11-30 に 115200 から 1Mbaud に上げた。走るプログラムの drv/uart.c の「速さ」)。
 * 時計は起動のままの HSI(32MHz)なので、32MHz ÷ 1MHz = 32 でちょうど割り切れる。
 * FIFO(8 文字)を使う: 1Mbaud では 1 文字が 10µs で届くので、割り込みが少し遅れても USART1 の中にたまるようにする。
 *有線(TP1)と BLE(HY0020)の両方がこの 1 本につながっている(docs/ble.md の 9 章)。
 * 受ける: 1 文字ごとの割り込みで、リングバッファに入れる(下の boot_uart_irq())。
 *   Flash を書いているあいだは CPU が止まって割り込みも来ない(自分と同じバンク 1 に書くため)。なので、文字が届いている
 *   あいだは書かない(boot_lines.c が 4KB ためてから書く。PC はそのあいだ返事を待っていて、何も送ってこない)。
 * 送る: 短い返事だけなので、送り終わるまで待つ HAL の関数で送る。
 */
#include <string.h>
#include "stm32h5xx_hal.h"
#include "boot_uart.h"

#define RX_RING_SIZE 2048U

UART_HandleTypeDef huart1;                  /* stm32h5xx_it.c の割り込みからも使う */
static uint8_t rx_ring[RX_RING_SIZE];
static volatile uint32_t rx_head = 0;       /* 次に書く場所(割り込みが進める) */
static volatile uint32_t rx_tail = 0;       /* 次に読む場所(boot_uart_get_byte が進める) */

/* USART1 のピンを決める(HAL_UART_Init から呼ばれる) */
void HAL_UART_MspInit(UART_HandleTypeDef *huart)
{
	GPIO_InitTypeDef gpio = {0};

	if (huart->Instance != USART1) {
		return;
	}
	__HAL_RCC_USART1_CLK_ENABLE();
	__HAL_RCC_GPIOB_CLK_ENABLE();
	gpio.Pin = GPIO_PIN_6 | GPIO_PIN_7;   /* PB6 と PB7 の 2 本(HAL の決まった書き方) */
	gpio.Mode = GPIO_MODE_AF_PP;
	gpio.Pull = GPIO_NOPULL;              /* UART_RX は基板の R101 で引き上げてある */
	gpio.Speed = GPIO_SPEED_FREQ_LOW;
	gpio.Alternate = GPIO_AF7_USART1;     /* DS14258 の表15: PB6・PB7 の AF7 が USART1 */
	HAL_GPIO_Init(GPIOB, &gpio);
	HAL_NVIC_SetPriority(USART1_IRQn, 0, 0);
	HAL_NVIC_EnableIRQ(USART1_IRQn);
}

void boot_uart_init(void)
{
	huart1.Instance = USART1;
	huart1.Init.BaudRate = 1000000;
	huart1.Init.WordLength = UART_WORDLENGTH_8B;
	huart1.Init.StopBits = UART_STOPBITS_1;
	huart1.Init.Parity = UART_PARITY_NONE;
	huart1.Init.Mode = UART_MODE_TX_RX;
	huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
	huart1.Init.OverSampling = UART_OVERSAMPLING_16;
	huart1.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
	huart1.Init.ClockPrescaler = UART_PRESCALER_DIV1;
	huart1.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
	HAL_UART_Init(&huart1);
	HAL_UARTEx_SetTxFifoThreshold(&huart1, UART_TXFIFO_THRESHOLD_1_8);
	HAL_UARTEx_SetRxFifoThreshold(&huart1, UART_RXFIFO_THRESHOLD_1_8);
	HAL_UARTEx_EnableFifoMode(&huart1);                /* 上の説明 */
	__HAL_UART_ENABLE_IT(&huart1, UART_IT_RXFNE);      /* 受けた文字があれば割り込み(boot_uart_irq())。取りこぼしのときも来る */
}

void boot_uart_deinit(void)
{
	HAL_NVIC_DisableIRQ(USART1_IRQn);
	HAL_UART_DeInit(&huart1);
	__HAL_RCC_USART1_CLK_DISABLE();
}

/* 1 文字をリングバッファに入れる(割り込みの中から呼ぶ)。いっぱいなら捨てる(fw の行は CRC で確かめるので、送り直しになるだけ) */
static void put_byte(uint8_t byte)
{
	uint32_t next = rx_head + 1U;

	if (next >= RX_RING_SIZE) {
		next = 0;
	}
	if (next != rx_tail) {
		rx_ring[rx_head] = byte;
		rx_head = next;
	}
}

/* USART1 の割り込み(Core/Src/stm32h5xx_it.c の USART1_IRQHandler から呼ぶ): 届いた文字を全部リングバッファに入れる。
 * 1Mbaud では 1 文字が 10µs で届く。HAL の割り込みの処理(HAL_UART_IRQHandler。1 文字ごとに受け直す)は、
 * 起動のままの 32MHz では 1 文字に数百命令かかって間に合わないので、HAL のヘッダにある決まった書き方で、直接読む(2026-11-30):
 *   1. 「受けた文字がある」の印(RXFNE)が立っているあいだ、受けた文字の置き場所(RDR)から 1 文字ずつ読む。
 *      読むと、FIFO の次の文字が置き場所に来る(FIFO に何文字もたまっていれば、ここで全部読む)。
 *      8 ビットで受けているので、RDR の中身はそのまま 1 文字
 *   2. 取りこぼし(ORE)・ノイズ(NE)・枠の誤り(FE)・パリティ(PE)の印を消す(消さないと、割り込みがすぐまた来る。
 *      @flash で UART_RX が L のままだったときなどに立つ)。落とした文字は、fw の行の CRC で見つかって送り直しになる */
void boot_uart_irq(void)
{
	while (__HAL_UART_GET_FLAG(&huart1, UART_FLAG_RXFNE)) {
		uint8_t byte = huart1.Instance->RDR;

		put_byte(byte);
	}
	__HAL_UART_CLEAR_OREFLAG(&huart1);
	__HAL_UART_CLEAR_NEFLAG(&huart1);
	__HAL_UART_CLEAR_FEFLAG(&huart1);
	__HAL_UART_CLEAR_PEFLAG(&huart1);
}

int boot_uart_get_byte(uint8_t *byte)
{
	if (rx_tail == rx_head) {
		return 0;
	}
	*byte = rx_ring[rx_tail];
	uint32_t next = rx_tail + 1U;

	if (next >= RX_RING_SIZE) {
		next = 0;
	}
	rx_tail = next;
	return 1;
}

void boot_uart_send(const char *text)
{
	HAL_UART_Transmit(&huart1, (const uint8_t *)text, (uint16_t)strlen(text), 100);
}
