/*
 * bringup_view.c
 * 立ち上げの確認の表示(モード5 No.7)。MK4 で足したもの(2026-11-30)。手順は docs/bringup.md
 *
 * 実機を初めて動かすときに、モーターを回す前に確かめたいものを、1 秒ごとにシリアルに 4 行出す。
 * モーター・ファンは回さない(電流の制御は止めたまま)。スイッチを押すと終わる。
 *
 *   CHECK  20kHz・4kHz の処理が 1 秒に来た回数(20000・4000 のはず)、1 回にかかった時間の最大、4kHz の間隔の最小・最大
 *   ENC    左右のタイヤが回った量 [回転](電源を入れてから。前に進む向きに回すと増える)、今の角度(0〜2097151)、
 *          読み取りのエラーの回数、MT6835 の最後の警告
 *   IMU    角速度 [deg/s](左回りが +)、角度 [deg]、加速度 x・y [m/s²]、読み取りのエラーの回数
 *   CUR    左右のモーターの電流 [mA](止めているので 0 に近いはず)、ADC の生の値(0〜4095)、電池の電圧 [V]
 *
 * 割り込みの記録(sys/scheduler.c の scheduler_take_stats())は、取り出すたびに 0 から数え直すので、
 * 1 秒ごとに取り出せば「1 秒に来た回数」になる。
 */
#include "sys/bringup_view.h"

#include <stdio.h>

#include "drv/current.h"
#include "drv/encoder.h"
#include "drv/imu.h"
#include "drv/timebase.h"
#include "sys/scheduler.h"
#include "sys/ui.h"

#define PRINT_INTERVAL_MS 1000  /* シリアルに出す間隔 [ms] */

/* 20kHz・4kHz の処理の記録を 1 行出す(前に出してからの分) */
static void print_scheduler(void)
{
  scheduler_stats_t stats;
  scheduler_take_stats(&stats);
  printf("CHECK tick20k=%lu busy20k_us=%lu tick4k=%lu busy4k_us=%lu period4k_us=%lu-%lu\r\n",
         stats.fast_count, stats.fast_busy_max_us,
         stats.tick_count, stats.busy_max_us,
         stats.period_min_us, stats.period_max_us);
}

/* エンコーダの値を 1 行出す */
static void print_encoder(void)
{
  /* カウントを回転に直す(1 回転 = ENCODER_COUNT_PER_REV。drv/encoder.h)。
   * いったん float に入れてから割る(整数どうしで割ると、小数が切り捨てられるため) */
  float left_rev = encoder_get_left_total();
  float right_rev = encoder_get_right_total();
  left_rev = left_rev / ENCODER_COUNT_PER_REV;
  right_rev = right_rev / ENCODER_COUNT_PER_REV;
  printf("ENC L_rev=%.3f R_rev=%.3f L_angle=%lu R_angle=%lu L_err=%lu R_err=%lu status=%u\r\n",
         left_rev, right_rev,
         encoder_get_left_angle(), encoder_get_right_angle(),
         encoder_get_left_error_count(), encoder_get_right_error_count(),
         encoder_get_last_status());
}

/* IMU の値を 1 行出す */
static void print_imu(void)
{
  printf("IMU gyro_dps=%.3f angle_deg=%.2f ax_mps2=%.2f ay_mps2=%.2f err=%lu\r\n",
         imu_get_gyro_z_dps(), imu_get_angle_deg(),
         imu_get_accel_x_mps2(), imu_get_accel_y_mps2(),
         imu_get_error_count());
}

/* 電流と電池の値を 1 行出す */
static void print_current(void)
{
  printf("CUR L_mA=%.1f R_mA=%.1f L_raw=%u R_raw=%u batt_V=%.2f\r\n",
         current_get_left_mA(), current_get_right_mA(),
         current_get_left_raw(), current_get_right_raw(),
         current_get_battery_v());
}

/* スイッチが押されるまで、1 秒ごとに 4 行出し続ける */
void bringup_view_run(void)
{
  scheduler_stats_t first;
  scheduler_take_stats(&first);  /* 前にたまっていた記録を捨てる(最初の 1 行も 1 秒分になるように) */
  uint32_t next_print_ms = timebase_get_ms() + PRINT_INTERVAL_MS;
  while (!ui_switch_pushed()) {
    if (timebase_get_ms() >= next_print_ms) {
      print_scheduler();
      print_encoder();
      print_imu();
      print_current();
      next_print_ms = next_print_ms + PRINT_INTERVAL_MS;
    }
    ui_wait_ms(UI_POLL_MS);
  }
  ui_all_off();
}
