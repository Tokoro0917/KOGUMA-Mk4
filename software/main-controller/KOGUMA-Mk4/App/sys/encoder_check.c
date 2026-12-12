/*
 * encoder_check.c
 * エンコーダの磁界を見る(モード6 No.5。MODES.md)。2026-12-12 に、MT6835 の校正(sys/encoder_cal.c)から替えた
 *
 * エンコーダを MT6835 から AS5147U に替えた(drv/encoder.c)。AS5147U には MT6835 のような自分で校正する仕組みがないので、
 * 校正のモードはなくした。代わりに、磁石の磁界が足りているかを見る。ToraNeko の実機(AS5047P、同じ磁石の付け方)では、
 * いつも「磁界が弱い」だった(docs/spec.md の「エンコーダの磁石の磁界」)ので、MK4 でもまずここを確かめる。
 *
 * ■ 見るもの(データシート V1.00 の 6.10 章、表 23〜27)
 *   AGC(番地 0x3FF9): 磁界の強さに合わせた増幅の量(0〜255)。磁界が弱いほど大きい。255 になったら、増幅が足りない
 *   MAG(番地 0x3FFD): 角度の計算に使う信号の大きさ。AGC が効いていれば、だいたい一定(約 4800 の見込み)
 *   ERRFL(番地 0x0001): エラーの中身。2 = 磁界が半分より弱い(MagHalf)、1 = AGC が端まで行った。読むと 0 に戻る
 * 0.5 秒ごとに 10 秒のあいだ、左右の値をシリアルに出す。タイヤは手で回してよい(角度が変わるのを見る)。
 * 終わりに、左右とも AGC が端(0 か 255)でなく、MagHalf も出ていなければ OK の合図、そうでなければエラーの合図。
 */
#include "sys/encoder_check.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "drv/encoder.h"
#include "sys/ui.h"

#define CHECK_COUNT 20            /* 何回見るか(0.5 秒ごとに 20 回 = 10 秒) */
#define CHECK_INTERVAL_MS 500     /* 見る間隔 [ms] */
#define ADDRESS_ERRFL 0x0001
#define ADDRESS_AGC   0x3FF9
#define ADDRESS_MAG   0x3FFD
#define AGC_MAX 255               /* AGC のいちばん上(磁界が弱すぎる) */
#define FLAG_MAG_HALF 2           /* ERRFL の MagHalf(1 ビット目)。ERRFL を 2 で割った数が奇数なら立っている */

/* 片側の、1 回分の値 */
typedef struct {
  bool ok;              /* 3 つとも読めたら true */
  uint16_t agc;
  uint16_t mag;
  uint16_t errfl;
} magnet_state_t;

/* right の側の AGC・MAG・ERRFL を読む(エンコーダを読むのを止めているあいだに呼ぶ) */
static magnet_state_t read_magnet_state(bool right)
{
  magnet_state_t state = {false, 0, 0, 0};
  bool agc_ok = encoder_read_register(right, ADDRESS_AGC, &state.agc);
  bool mag_ok = encoder_read_register(right, ADDRESS_MAG, &state.mag);
  bool errfl_ok = encoder_read_register(right, ADDRESS_ERRFL, &state.errfl);
  state.agc = state.agc - (state.agc / 256) * 256;  /* AGC は下の 8 ビット(256 で割った余り) */
  state.ok = agc_ok && mag_ok && errfl_ok;
  return state;
}

/* 磁界がよいか(読めていて、AGC が端でなく、MagHalf が出ていない) */
static bool magnet_is_good(magnet_state_t state)
{
  if (!state.ok) {
    return false;
  }
  if (state.agc == 0 || state.agc == AGC_MAX) {
    return false;
  }
  int mag_half = (state.errfl / FLAG_MAG_HALF) - (state.errfl / (FLAG_MAG_HALF * 2)) * 2;  /* 2 で割った数が奇数なら 1 */
  if (mag_half == 1) {
    return false;
  }
  return true;
}

/* 片側の値を 1 行の一部として出す */
static void print_state(const char *name, magnet_state_t state, uint16_t angle)
{
  const char *read_result = "NG";
  if (state.ok) {
    read_result = "OK";
  }
  printf("%s agc %3u mag %5u errfl 0x%04X angle %5u read %s", name, state.agc, state.mag, state.errfl, angle,
         read_result);
}

/* 磁界を見る(先頭のコメント)。タイヤは手で回してよい */
void encoder_check_run(void)
{
  bool all_good = true;
  printf("ENCODER_CHECK start (10 s, you may turn the wheels by hand)\r\n");
  for (int i = 0; i < CHECK_COUNT; i++) {
    /* 4kHz の処理が SPI を使わないように止めてから読む */
    encoder_set_paused(true);
    magnet_state_t left = read_magnet_state(false);
    magnet_state_t right = read_magnet_state(true);
    encoder_set_paused(false);

    printf("ENCODER_CHECK ");
    print_state("L", left, encoder_get_left_angle());
    printf(" | ");
    print_state("R", right, encoder_get_right_angle());
    printf("\r\n");
    if (!magnet_is_good(left) || !magnet_is_good(right)) {
      all_good = false;
    }
    ui_wait_ms(CHECK_INTERVAL_MS);
  }
  printf("ENCODER_CHECK errors L %lu R %lu, warnings L %lu R %lu\r\n",
         encoder_get_left_error_count(), encoder_get_right_error_count(),
         encoder_get_left_warning_count(), encoder_get_right_warning_count());
  if (all_good) {
    printf("ENCODER_CHECK result OK\r\n");
    ui_signal_ok();
  } else {
    printf("ENCODER_CHECK result NG (agc 0/255 = magnet too strong/weak, errfl 0x0002 = magnet less than half)\r\n");
    ui_signal_error();
  }
}
