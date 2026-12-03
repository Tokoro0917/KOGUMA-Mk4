/*
 * power.c
 * マイコンを止める(STOP モード)。MK4 で足したもの(2026-12-03。docs/review_2026-12-03_power.md の 4 の 5)
 *
 * 電池が少ないまま置かれたとき(sys/battery_guard.c)に使う。
 * STOP モードでは、マイコンの中の時計がほとんど止まり、マイコンの電流は約 87mA から 1mA 以下になる。
 * ピンの H・L は止める前のまま残るので、モーター・ファン・ブザー・発光・LED は先に切っておく(sys/scheduler.c)。
 *
 * ■ 流れ
 *   1. 割り込みを全部止める。NVIC(割り込みの受付)で全部を「禁止」にし、もう来ている合図も消す。
 *      割り込みが残っていると、STOP に入ってもすぐ起きてしまう
 *   2. ms を数える SysTick も止め、来ている合図を消す
 *   3. STOP モードに入る(HAL_PWR_EnterSTOPMode)。割り込みを全部止めたので、起こすのはウォッチドッグのリセットだけ
 *      (ウォッチドッグは止められないので、時間を約 2 分に延ばしてから呼ぶ。drv/watchdog.c の watchdog_set_long())
 *   4. もし何かの拍子に起きたら、もう一度 STOP に入る(くり返し)
 * 起きるときはリセット(マイコンを最初から動かし直す)なので、この関数からは戻らない。
 */
#include "drv/power.h"

#include <stdbool.h>

#include "main.h"

#define NVIC_REGISTER_COUNT 16  /* NVIC の「禁止にする」「合図を消す」のレジスタの数(Cortex-M33。1 つで 32 個の割り込み) */

/* 割り込みを全部止めて、STOP モードに入る。戻らない(ウォッチドッグのリセットで起きる) */
void power_stop_forever(void)
{
  /* 1. 割り込みを全部止める。まず CPU が割り込みを受けないようにしてから、NVIC で 1 つずつ禁止にする。
   *    ICER は「1 を書いた所の割り込みを禁止にする」、ICPR は「1 を書いた所の来ている合図を消す」レジスタ。
   *    全部に 1 を書く(0xFFFFFFFF)と、32 個ずつ全部が対象になる */
  __disable_irq();
  for (int i = 0; i < NVIC_REGISTER_COUNT; i++) {
    NVIC->ICER[i] = 0xFFFFFFFF;
    NVIC->ICPR[i] = 0xFFFFFFFF;
  }

  /* 2. SysTick の割り込みを止め(HAL_SuspendTick)、もう来ている SysTick の合図も消す(PENDSTCLR に 1 を書く) */
  HAL_SuspendTick();
  SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk;

  /* 3・4. STOP モードに入る。起きたら、もう一度入る */
  while (true) {
    HAL_PWR_EnterSTOPMode(PWR_LOWPOWERREGULATOR_ON, PWR_STOPENTRY_WFI);
  }
}
