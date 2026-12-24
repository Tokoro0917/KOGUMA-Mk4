/*
 * test_control.c
 * 制御（ctrl/control.c）のフェイルセーフの見つけ方の PC 上でのテスト。実機がなくても動く
 *
 * ビルドと実行（このフォルダで）:  make
 *
 * control.c が使うセンサ・モーター・ログなどは、ここで仮に作る（目標の軌道は本物の ctrl/trajectory.c）。
 * 仮のエンコーダは「測った速さ」をテストが決めた値にして、次のことを調べる。
 *   1. 目標どおりに進んでいれば、最後まで止まらない
 *   2. 300mm/s で走っているときに進まなくなったら（壁を押している）、10ms 続いたところで止まる。それより前には止まらない
 *   3. 1000mm/s で走っているときに急に遅くなったら（ぶつかった）、10ms 続いたところで止まる
 *   4. 少しのあいだだけ遅くなって、すぐ戻ったら（ノイズ）、止まらない
 *   5. 吸引しているときは、摩擦の分の電圧を足す
 *   6. 斜めの補正：左の柱に近い（ずれ +）と右へ、右に近いと左へ曲げる。速さに比例し、上限で止まる。切ってあれば曲げない
 *   7. 向きを戻す：使える横の壁がないとき、迷路の向きからずれていたら戻す。壁があるとき・切ってあるときは戻さない。
 *      速さに比例し、上限で止まる。基準の向きのリセット（手で・両側の壁が続いたとき）、始め直しても基準が残ること。
 *      斜めの直進では、柱や壁が見えていないときに、45° ずらした向き（45°・135° …）へ戻す。
 *      壁を見ないで戻すとき（ターンの調整）は、補正を切っていても戻す。基準の向きを 45° 回すと、置いた向きが斜めになる
 *   8. 目標の向き：スタートを 0° として持ち続ける。ターンで回り足りなかった分は、次の直進でも角度のずれとして残り、戻す
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "config/ctrl_gains.h"
#include "config/robot_params.h"
#include "ctrl/control.h"
#include "ctrl/odometry.h"
#include "ctrl/side_edge.h"
#include "ctrl/trajectory.h"
#include "ctrl/wall_ctrl.h"
#include "ctrl/current_ctrl.h"
#include "drv/current.h"
#include "drv/encoder.h"
#include "drv/fan.h"
#include "drv/imu.h"
#include "drv/motor.h"
#include "drv/wall.h"
#include "sys/failsafe.h"
#include "sys/log.h"

/* 割り込みを止める・戻す（本物は App/drv/irq.c）。PC では割り込みがないので、何もしない */
void irq_disable(void)
{
}

void irq_enable(void)
{
}

static int s_fail_count = 0;

/* ok が false なら失敗として数え、message を表示する */
static void check(bool ok, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s\n", message);
  }
}

/* ---------------------------------------------------------------------------
 * 仮のセンサ・モーター・ログ（control.c が使う関数）
 * ------------------------------------------------------------------------- */

static float s_fake_speed_mm_s = 0.0f;     /* 仮のエンコーダが答える、測った速さ */
static float s_fake_distance_mm = 0.0f;    /* 仮のエンコーダが答える、走った距離 */
static bool s_failsafe = false;

float odometry_get_speed_mm_s(void)
{
  return s_fake_speed_mm_s;
}

float odometry_get_distance_mm(void)
{
  return s_fake_distance_mm;
}

static float s_fake_angle_deg = 0.0f;  /* 仮のジャイロが答える角度（テストで決める） */
float imu_get_angle_deg(void)
{
  return s_fake_angle_deg;
}

static float s_fake_gyro_dps = 0.0f;  /* 仮のジャイロが答える角速度（テストで決める。ふつうは 0） */
float imu_get_gyro_z_dps(void)
{
  return s_fake_gyro_dps;
}

/* 前後の加速度（走行ログに残すだけなので、テストでは 0） */
float imu_get_accel_y_mps2(void)
{
  return 0.0f;
}

/* MK4 の control.c は、電圧ではなく左右の電流の目標を決める(ctrl/current_ctrl.c に渡す)。
 * テストの名前の _v は ToraNeko の電圧のときのまま残した(中身は電流の目標 [mA]) */
static float s_last_left_v = 0.0f;   /* 最後に決めた電流の目標(左)[mA] */
static float s_last_right_v = 0.0f;  /* 最後に決めた電流の目標(右)[mA] */
void current_ctrl_set_target_mA(float left_mA, float right_mA)
{
  s_last_left_v = left_mA;
  s_last_right_v = right_mA;
}

void current_ctrl_stop(void)
{
}

float current_ctrl_get_left_duty(void)
{
  return 0.0f;
}

float current_ctrl_get_right_duty(void)
{
  return 0.0f;
}

float current_get_left_mA(void)
{
  return 0.0f;
}

float current_get_right_mA(void)
{
  return 0.0f;
}

float current_get_battery_v(void)
{
  return 12.0f;
}

uint32_t encoder_get_left_error_count(void)
{
  return 0;
}

uint32_t encoder_get_right_error_count(void)
{
  return 0;
}

bool motor_is_fault(void)
{
  return false;
}

bool current_ctrl_is_battery_limited(void)
{
  return false;
}

bool current_ctrl_is_heat_limited(void)
{
  return false;
}

float fan_get_current_mA(void)
{
  return 0.0f;
}

float odometry_get_estimated_speed_mm_s(void)
{
  return s_fake_speed_mm_s;
}

static float s_fake_wheel_turn_mm_s = 0.0f;  /* 左右のタイヤの速さの差の半分（+ なら右が速い。ふつうは 0） */
float odometry_get_left_speed_mm_s(void)
{
  return s_fake_speed_mm_s - s_fake_wheel_turn_mm_s;
}

float odometry_get_right_speed_mm_s(void)
{
  return s_fake_speed_mm_s + s_fake_wheel_turn_mm_s;
}

/* 仮の吸引ファン：s_fake_fan_v を答える（テストで吸引あり・なしを切り替える） */
static float s_fake_fan_v = 0.0f;
float fan_get_voltage(void)
{
  return s_fake_fan_v;
}

void motor_stop(void)
{
}
float wall_get_battery_v(void)
{
  return 8.0f;
}

int32_t wall_ctrl_get_left(void)
{
  return 0;
}

int32_t wall_ctrl_get_right(void)
{
  return 0;
}

float wall_ctrl_get_left_mm(void)
{
  return 42.0f;
}

float wall_ctrl_get_right_mm(void)
{
  return 42.0f;
}

float wall_ctrl_get_front_distance_mm(void)
{
  return 84.0f;
}

float wall_ctrl_get_front_left_mm(void)
{
  return 42.0f;
}

float wall_ctrl_get_front_right_mm(void)
{
  return 42.0f;
}

/* 仮の、横の壁からのずれ：s_fake_side_error を答える（テストで決める） */
static float s_fake_side_error = 0.0f;
float wall_ctrl_get_side_error(void)
{
  return s_fake_side_error;
}

static int s_fake_walls_used = 0;  /* 仮の、横の壁の補正に使える壁（0 なし、1 左、2 右、3 両方） */
int wall_ctrl_get_side_walls_used(void)
{
  return s_fake_walls_used;
}

void wall_ctrl_reset_end_check(float distance_mm)
{
  (void)distance_mm;
}

void wall_ctrl_update_end_check(float distance_mm)
{
  (void)distance_mm;
}

/* 壁の終わり・柱の端を見つける（ctrl/side_edge.c）。このテストでは使わないので、何もしない */
void side_edge_reset(void)
{
}

void side_edge_update(float distance_mm, int32_t left_value, int32_t right_value, bool is_straight)
{
  (void)distance_mm;
  (void)left_value;
  (void)right_value;
  (void)is_straight;
}

int32_t wall_ctrl_get_front_left(void)
{
  return 0;
}

int32_t wall_ctrl_get_front_right(void)
{
  return 0;
}

/* 仮の斜めの補正のずれ：s_fake_diag_error を答える（テストで決める） */
static float s_fake_diag_error = 0.0f;
float wall_ctrl_get_diag_error(void)
{
  return s_fake_diag_error;
}

int wall_ctrl_get_diag_used(void)
{
  if (s_fake_diag_error > 0.0f) {
    return 1;
  }
  if (s_fake_diag_error < 0.0f) {
    return 2;
  }
  return 0;
}

/* 前壁合わせで見る距離（ログに残すだけ） */
float wall_ctrl_get_align_front_left_mm(void)
{
  return 84.0f;
}

float wall_ctrl_get_align_front_right_mm(void)
{
  return 84.0f;
}

/* 仮の前の壁からのずれ [mm]：s_fake_front_distance_error_mm・s_fake_front_angle_error_mm を答える（テストで決める） */
static float s_fake_front_distance_error_mm = 0.0f;
static float s_fake_front_angle_error_mm = 0.0f;
float wall_ctrl_get_front_distance_error(void)
{
  return s_fake_front_distance_error_mm;
}

float wall_ctrl_get_front_angle_error(void)
{
  return s_fake_front_angle_error_mm;
}

static int s_last_flags = 0;  /* 最後にログへ渡した異常の印 */
static float s_last_wall_out_deg_s = 0.0f;  /* 最後にログへ渡した、横の壁の補正で曲げた角速度 */
static float s_logged_target_speed_mm_s = 0.0f;   /* 最後にログへ渡した、目標の速さ */
static float s_logged_target_omega_deg_s = 0.0f;  /* 最後にログへ渡した、目標の角速度 */
void log_record(log_values_t values)
{
  s_last_flags = values.flags;
  s_last_wall_out_deg_s = values.wall_out_deg_s;
  s_logged_target_speed_mm_s = values.speed_target_mm_s;
  s_logged_target_omega_deg_s = values.omega_target_deg_s;
}

bool failsafe_is_stopped(void)
{
  return s_failsafe;
}

void failsafe_stop(void)
{
  s_failsafe = true;
}

/* ---------------------------------------------------------------------------
 * テスト
 * ------------------------------------------------------------------------- */

/* 制御周期を 1 回まわす。仮のエンコーダは speed_mm_s で進んだことにする */
static void tick(float speed_mm_s)
{
  s_fake_speed_mm_s = speed_mm_s;
  s_fake_distance_mm = s_fake_distance_mm + speed_mm_s * CTRL_PERIOD_S;
  control_update();
}

/* 止まった状態から始め直す */
static void reset(void)
{
  s_failsafe = false;
  s_fake_speed_mm_s = 0.0f;
  s_fake_distance_mm = 0.0f;
  control_start();
}

/* 目標の速さ speed_mm_s に乗るまで、目標どおりに進める（1000mm 先まで走る直進） */
static void run_up_to(float speed_mm_s, float accel_mm_s2)
{
  trajectory_start_straight(1000.0f, speed_mm_s, speed_mm_s, accel_mm_s2);
  for (int i = 0; i < 2000 && trajectory_get_speed_mm_s() < speed_mm_s; i++) {
    tick(trajectory_get_speed_mm_s());
  }
}

/* 1. 目標どおりなら止まらない */
static void test_normal(void)
{
  printf("[1] 目標どおりに進めば、止まらない\n");
  reset();
  trajectory_start_straight(360.0f, 300.0f, 0.0f, 1000.0f);
  for (int i = 0; i < 4000 && !trajectory_is_done(); i++) {
    tick(trajectory_get_speed_mm_s());
  }
  check(!s_failsafe, "最後まで走っても、フェイルセーフにならない");
  check(control_get_failsafe_reason() == CONTROL_FAILSAFE_NONE, "止めたわけは「なし」");
}

/* 走っているところで、測った速さを stuck_mm_s にして、何周期目に止まるかを返す（止まらなければ -1） */
static int ticks_until_failsafe(float cruise_mm_s, float stuck_mm_s)
{
  reset();
  run_up_to(cruise_mm_s, 3000.0f);
  for (int i = 1; i <= 200; i++) {
    tick(stuck_mm_s);
    if (s_failsafe) {
      return i;
    }
  }
  return -1;
}

/* 2. 進まなくなったら（壁を押している）、10ms で止まる */
static void test_stall(void)
{
  printf("[2] 300mm/s で走っていて進まなくなったら、10ms で止まる\n");
  int ticks = ticks_until_failsafe(300.0f, 0.0f);
  printf("  %d 周期目（%.1fms）に止まった\n", ticks, ticks * CTRL_PERIOD_S * 1000.0f);
  check(ticks == FAILSAFE_HOLD_MS * CTRL_FREQ_HZ / 1000, "ちょうど 10ms(4kHz で 40 周期)続いたところで止まる");
  check(control_get_failsafe_reason() == CONTROL_FAILSAFE_STALL, "止めたわけは「ほとんど進んでいない」");
}

/* 3. 1000mm/s で急に遅くなったら（ぶつかった）、10ms で止まる */
static void test_slow(void)
{
  printf("[3] 1000mm/s で走っていて急に遅くなったら、10ms で止まる\n");
  int ticks = ticks_until_failsafe(1000.0f, 100.0f);
  printf("  %d 周期目（%.1fms）に止まった\n", ticks, ticks * CTRL_PERIOD_S * 1000.0f);
  check(ticks == FAILSAFE_HOLD_MS * CTRL_FREQ_HZ / 1000, "ちょうど 10ms(4kHz で 40 周期)続いたところで止まる");
  check(control_get_failsafe_reason() == CONTROL_FAILSAFE_SLOW, "止めたわけは「目標よりずっと遅い」");
}

/* 4. 少しのあいだだけ遅くなっても止まらない */
static void test_glitch(void)
{
  printf("[4] 5ms だけ遅くなって戻ったら（ノイズ）、止まらない\n");
  reset();
  run_up_to(1000.0f, 3000.0f);
  for (int i = 0; i < 10; i++) {
    tick(0.0f);
  }
  for (int i = 0; i < 100; i++) {
    tick(trajectory_get_speed_mm_s());
  }
  check(!s_failsafe, "10ms より短い遅れでは止まらない");
}

/* 5. 吸引しているときは、前に進む分に、吸引で増えた摩擦の分の電流を足す(MK4。ToraNeko は電圧) */
static void test_suction_friction(void)
{
  printf("[5] 吸引しているときは、摩擦の分 FF_SUCTION_FRICTION_MA を足す\n");
  s_fake_fan_v = 0.0f;
  reset();
  run_up_to(300.0f, 1000.0f);
  tick(trajectory_get_speed_mm_s());
  float left_without_v = s_last_left_v;
  float right_without_v = s_last_right_v;

  s_fake_fan_v = 5.0f;
  reset();
  run_up_to(300.0f, 1000.0f);
  tick(trajectory_get_speed_mm_s());
  float left_diff_v = s_last_left_v - left_without_v;
  float right_diff_v = s_last_right_v - right_without_v;
  s_fake_fan_v = 0.0f;

  printf("  吸引ありとなしの電流の目標の差:左 %.3fmA、右 %.3fmA\n", left_diff_v, right_diff_v);
  check(fabsf(left_diff_v - FF_SUCTION_FRICTION_MA) < 0.001f, "左は FF_SUCTION_FRICTION_MA だけ大きい");
  check(fabsf(right_diff_v - FF_SUCTION_FRICTION_MA) < 0.001f, "右も FF_SUCTION_FRICTION_MA だけ大きい");
}

/* 速さ speed_mm_s で斜めに走っていて、斜めの補正のずれが diag_error のときの、右 − 左 の電圧 [V]（+ なら左へ曲げる）。
 * use_correction は斜めの補正を入れるか */
static float diag_turn_voltage(float speed_mm_s, float diag_error, bool use_correction)
{
  reset();
  control_set_on_diagonal(true);
  control_set_diag_control(use_correction);
  run_up_to(speed_mm_s, 6000.0f);
  s_fake_diag_error = diag_error;
  tick(trajectory_get_speed_mm_s());
  s_fake_diag_error = 0.0f;
  control_set_on_diagonal(false);
  control_set_diag_control(false);
  return s_last_right_v - s_last_left_v;
}

/* 6. 斜めの補正の向き・大きさ */
static void test_diag_control(void)
{
  printf("[6] 斜めの補正：柱に近い側と反対へ曲げる（速さに比例、上限あり）\n");
  float none_v = diag_turn_voltage(800.0f, 0.0f, true);
  float left_close_v = diag_turn_voltage(800.0f, 200.0f, true);
  float right_close_v = diag_turn_voltage(800.0f, -200.0f, true);
  float off_v = diag_turn_voltage(800.0f, 200.0f, false);
  float slow_v = diag_turn_voltage(400.0f, 200.0f, true);
  float big_v = diag_turn_voltage(800.0f, 100000.0f, true);
  float bigger_v = diag_turn_voltage(800.0f, 200000.0f, true);
  printf("  右 − 左 の電流の目標:ずれなし %.4fmA、左に近い %.4fmA、右に近い %.4fmA、補正なし %.4fmA、400mm/s %.4fmA\n",
         none_v, left_close_v, right_close_v, off_v, slow_v);
  check(fabsf(none_v) < 0.0001f, "ずれがなければ曲げない");
  check(left_close_v < -0.0001f, "左の柱に近ければ（ずれ +）、右へ曲げる（右 − 左 が −）");
  check(right_close_v > 0.0001f, "右の柱に近ければ（ずれ −）、左へ曲げる");
  check(fabsf(off_v) < 0.0001f, "斜めの補正を切ってあれば曲げない");
  check(fabsf(slow_v - left_close_v / 2.0f) < 0.0001f, "半分の速さなら、曲げる量も半分");
  check(fabsf(big_v - bigger_v) < 0.0001f, "大きなずれでは、上限 DIAG_OMEGA_LIMIT_DEG_S で止まる");
}

/* 速さ speed_mm_s で縦横に走っていて、目標の向きが（迷路の向きの基準から）angle_deg のときに、向きを戻すために足す
 * 角速度 [deg/s]（+ なら左へ）。hold は向きを戻すのを入れるか、walls_used は使える横の壁。制御は 0° で始める。
 * 目標の向きは直接は変えられないので、基準の向きを −angle_deg 回して、目標の向き（0°）が基準から angle_deg になるようにする。
 * 向きを戻すのは、速くし終わってから入れる（速くするあいだに、目標の向きを動かしてしまわないように） */
static float hold_omega(float speed_mm_s, float angle_deg, bool hold, int walls_used)
{
  s_fake_angle_deg = 0.0f;
  s_fake_walls_used = walls_used;
  reset();
  control_set_wall_control(true);
  run_up_to(speed_mm_s, 6000.0f);
  control_set_heading_hold(hold);
  control_turn_heading_reference(-angle_deg);
  tick(trajectory_get_speed_mm_s());
  control_set_wall_control(false);
  s_fake_angle_deg = 0.0f;
  s_fake_walls_used = 0;
  return control_get_heading_hold_omega_deg_s();
}

/* 速さ speed_mm_s で斜めに走っていて、目標の向きが angle_deg のときに、向きを戻すために足す角速度 [deg/s]（+ なら左へ）。
 * use_correction は斜めの補正を入れるか、diag_error は斜めの補正のずれ（0 でなければ、柱や壁が見えている）、
 * without_walls は壁を見ないで戻すか。制御は 0° で始める（目標の向きのずらし方は hold_omega() と同じ） */
static float diag_hold_omega(float speed_mm_s, float angle_deg, bool use_correction, float diag_error, bool without_walls)
{
  s_fake_angle_deg = 0.0f;
  reset();
  control_set_on_diagonal(true);
  control_set_diag_control(use_correction);
  control_set_heading_hold_without_walls(without_walls);
  run_up_to(speed_mm_s, 6000.0f);
  control_set_heading_hold(true);
  control_turn_heading_reference(-angle_deg);
  s_fake_diag_error = diag_error;
  tick(trajectory_get_speed_mm_s());
  s_fake_diag_error = 0.0f;
  s_fake_angle_deg = 0.0f;
  control_set_on_diagonal(false);
  control_set_diag_control(false);
  control_set_heading_hold_without_walls(false);
  return control_get_heading_hold_omega_deg_s();
}

/* 横の壁の補正も斜めの補正も切って、800mm/s で走っていて、目標の向きが angle_deg のときに、向きを戻すために足す
 * 角速度 [deg/s]（ターンの調整の直進）。on_diagonal は斜めの直進か、without_walls は壁を見ないで戻すか、
 * reference_turn_deg は始めたあとに基準の向きを回す角度（斜めに置いたとき）。制御は 0° で始める
 * （目標の向きのずらし方は hold_omega() と同じ） */
static float open_hold_omega(float angle_deg, bool on_diagonal, bool without_walls, float reference_turn_deg)
{
  s_fake_angle_deg = 0.0f;
  reset();
  control_set_heading_hold_without_walls(without_walls);
  control_turn_heading_reference(reference_turn_deg);
  control_set_on_diagonal(on_diagonal);
  run_up_to(800.0f, 6000.0f);
  control_set_heading_hold(true);
  control_turn_heading_reference(-angle_deg);
  tick(trajectory_get_speed_mm_s());
  s_fake_angle_deg = 0.0f;
  control_set_on_diagonal(false);
  control_set_heading_hold_without_walls(false);
  return control_get_heading_hold_omega_deg_s();
}

/* 2 つの値がほぼ同じか（0.01 まで） */
static bool nearly_equal(float a, float b)
{
  return fabsf(a - b) < 0.01f;
}

/* 7. 向きを戻す */
static void test_heading_hold(void)
{
  printf("[7] 向きを戻す：使える横の壁や柱がないとき、迷路の向きへ戻す\n");
  /* 1° のずれなら、800mm/s で 1 × HEADING_HOLD_GAIN × 0.8 = 16deg/s（上限 45deg/s より小さい） */
  float one_deg_omega = HEADING_HOLD_GAIN * 0.8f;
  float none = hold_omega(800.0f, 0.0f, true, 0);
  float left = hold_omega(800.0f, 1.0f, true, 0);
  float right = hold_omega(800.0f, -1.0f, true, 0);
  float near_90 = hold_omega(800.0f, 91.0f, true, 0);
  float wall = hold_omega(800.0f, 1.0f, true, 3);
  float off = hold_omega(800.0f, 1.0f, false, 0);
  float slow = hold_omega(400.0f, 1.0f, true, 0);
  float big = hold_omega(800.0f, 30.0f, true, 0);
  printf("  戻す角速度 [deg/s]：ずれなし %.2f、左へ 1° %.2f、右へ 1° %.2f、91° %.2f、壁あり %.2f、切ってある %.2f、400mm/s %.2f、30° %.2f\n",
         none, left, right, near_90, wall, off, slow, big);
  check(nearly_equal(none, 0.0f), "ずれがなければ曲げない");
  check(nearly_equal(left, -one_deg_omega), "左を向いていたら（+1°）、右へ曲げる");
  check(nearly_equal(right, one_deg_omega), "右を向いていたら（−1°）、左へ曲げる");
  check(nearly_equal(near_90, -one_deg_omega), "91° なら、迷路の向き 90° から +1° として、同じだけ右へ曲げる");
  check(nearly_equal(wall, 0.0f), "使える横の壁があるときは、向きを戻さない（横の壁の補正だけ）");
  check(nearly_equal(off, 0.0f), "向きを戻すのを入れていなければ曲げない");
  check(nearly_equal(slow, -one_deg_omega / 2.0f), "半分の速さなら、曲げる量も半分");
  check(nearly_equal(big, -HEADING_HOLD_LIMIT_DEG_S), "大きなずれでは、上限 HEADING_HOLD_LIMIT_DEG_S で止まる");

  /* ジャイロの角度だけがずれていても（目標の向きは迷路の向き）、向きは戻さない。その差は角度のフィードバック（ANGLE_KI）が直す */
  s_fake_angle_deg = 0.0f;
  s_fake_walls_used = 0;
  reset();
  control_set_wall_control(true);
  control_set_heading_hold(true);
  run_up_to(800.0f, 6000.0f);
  s_fake_angle_deg = 1.0f;
  tick(trajectory_get_speed_mm_s());
  float gyro_only = control_get_heading_hold_omega_deg_s();
  s_fake_angle_deg = 0.0f;
  control_set_wall_control(false);
  printf("  ジャイロだけ 1° ずれている %.2f\n", gyro_only);
  check(nearly_equal(gyro_only, 0.0f), "ジャイロだけがずれていても（目標の向きは 0°）、向きは戻さない（2 か所で直さない）");

  /* 斜めの直進：斜めの補正を入れているときは戻さない。切っているときは、壁を見ないで戻すとき（ターンの調整）だけ 45° ずらした向きへ戻す */
  float diag_46 = diag_hold_omega(800.0f, 46.0f, false, 0.0f, true);
  float diag_minus_134 = diag_hold_omega(800.0f, -134.0f, false, 0.0f, true);
  float diag_correcting = diag_hold_omega(800.0f, 46.0f, true, 0.0f, false);
  float diag_pillar = diag_hold_omega(800.0f, 46.0f, true, 200.0f, false);
  float diag_off = diag_hold_omega(800.0f, 46.0f, false, 0.0f, false);
  printf("  斜めの直進 [deg/s]：46° %.2f、−134° %.2f、斜めの補正を入れている（柱が見えない %.2f、見えている %.2f）、切ってある %.2f\n",
         diag_46, diag_minus_134, diag_correcting, diag_pillar, diag_off);
  check(nearly_equal(diag_46, -one_deg_omega), "斜めで 46° なら、斜めの向き 45° から +1° として右へ曲げる");
  check(nearly_equal(diag_minus_134, -one_deg_omega), "斜めで −134° なら、斜めの向き −135° から +1° として右へ曲げる");
  check(nearly_equal(diag_correcting, 0.0f), "斜めの補正を入れているときは、柱や壁が見えていなくても、向きを戻さない（補正で変えた向きを残す）");
  check(nearly_equal(diag_pillar, 0.0f), "柱や壁が見えているときも、向きを戻さない（斜めの補正だけ）");
  check(nearly_equal(diag_off, 0.0f), "斜めの補正を切ってあるとき（ターンの調整など）は、向きも戻さない");

  /* 壁を見ないで戻す（ターンの調整）：補正を切っていても戻す。切ってあれば戻さない */
  float open_on = open_hold_omega(1.0f, false, true, 0.0f);
  float open_off = open_hold_omega(1.0f, false, false, 0.0f);
  float open_diag = open_hold_omega(46.0f, true, true, 0.0f);
  /* 北東を向けて置いたとき（基準を 45° 左へ回す）：置いた向き 0° が斜めの向きになり、1° なら +1° として戻す */
  float placed_diag = open_hold_omega(1.0f, true, true, 45.0f);
  printf("  壁を見ないで戻す [deg/s]：縦横 1° %.2f、入れていない %.2f、斜め 46° %.2f、斜めに置いて 1° %.2f\n",
         open_on, open_off, open_diag, placed_diag);
  check(nearly_equal(open_on, -one_deg_omega), "壁を見ないで戻すときは、横の壁の補正を切っていても、縦横の向きへ戻す");
  check(nearly_equal(open_off, 0.0f), "壁を見ないで戻すのを入れていなければ、補正を切った直進では戻さない（ターンの前距離・後距離と同じ）");
  check(nearly_equal(open_diag, -one_deg_omega), "壁を見ないで戻すときは、斜めの補正を切っていても、斜めの向きへ戻す");
  check(nearly_equal(placed_diag, -one_deg_omega), "基準を 45° 回すと、置いた向き（0°）が斜めの向きになる");

  /* 基準の向きのリセット：ジャイロが 1° 向いているところでリセットすると、そこ（ジャイロの向き）が迷路の向きになる。
   * 目標の向きは 0° のままなので、迷路の向きから −1°（右を向いている）として、左へ戻す */
  s_fake_angle_deg = 0.0f;
  s_fake_walls_used = 0;
  reset();
  control_set_wall_control(true);
  control_set_heading_hold(true);
  run_up_to(800.0f, 6000.0f);
  s_fake_angle_deg = 1.0f;
  control_reset_heading_reference();
  tick(trajectory_get_speed_mm_s());
  float after_reset = control_get_heading_hold_omega_deg_s();
  /* 始め直し（control_restart）では、基準の向きも、向きを戻すかどうかも、そのまま。始め直すと、目標の向きは
   * そのときのジャイロの角度（2°）になる。基準 1° から +1° なので、右へ戻す */
  s_fake_angle_deg = 2.0f;
  control_restart();
  run_up_to(800.0f, 6000.0f);
  float after_restart = control_get_heading_hold_omega_deg_s();
  check(nearly_equal(after_reset, one_deg_omega), "リセットしたジャイロの向き（1°）を迷路の向きとみなし、目標の向き（0°）を左へ戻す");
  check(after_restart < -0.1f, "始め直しても基準（1°）が残り、目標の向き 2° を右へ戻す");

  /* 前壁合わせのあとの直し方：基準を今の向きに近づけるが、1 回に動かすのは決めた角度まで（2026-12-25） */
  s_fake_angle_deg = 0.0f;
  reset();
  s_fake_angle_deg = 5.0f;
  control_fix_heading_reference(1.0f);
  check(nearly_equal(control_get_heading_error_90_deg(), 4.0f), "5° 傾いて合わせたとき、基準が動くのは 1° まで（ずれは 4° 残る）");
  s_fake_angle_deg = 90.0f;
  control_fix_heading_reference(1.0f);
  check(nearly_equal(control_get_heading_error_90_deg(), 0.0f), "右へ 1° なら、全部動く（90° 曲がった先でも同じ）");
  s_fake_angle_deg = -3.0f;
  control_fix_heading_reference(45.0f);
  check(nearly_equal(control_get_heading_error_90_deg(), 0.0f), "上限を 45° にすると、今の向きがそのまま迷路の向きになる");

  /* 両側の壁が続いたら、基準の向きをリセットする（入れたときだけ） */
  s_fake_angle_deg = 0.0f;
  s_fake_walls_used = 3;
  reset();
  control_set_wall_control(true);
  control_set_heading_hold(true);
  control_set_heading_auto_reset(true);
  s_fake_angle_deg = 2.0f;
  run_up_to(800.0f, 6000.0f);
  for (int i = 0; i < 1000; i++) {
    tick(trajectory_get_speed_mm_s());  /* 800mm/s で 0.25 秒(4kHz で 1000 回)= 200mm。HEADING_RESET_DISTANCE_MM(180mm)より長く、両側の壁で走る */
  }
  s_fake_walls_used = 0;
  tick(trajectory_get_speed_mm_s());
  float auto_reset = control_get_heading_hold_omega_deg_s();
  /* このテストでは、ジャイロだけ 2° にしてあり、目標の向きは 0° のまま。基準が 2° になったので、目標の向きを左へ 2° 戻す */
  check(nearly_equal(auto_reset, 2.0f * one_deg_omega), "両側の壁で 180mm より長く走ったら、そのときのジャイロの向き(2°)を迷路の向きとみなす");
  check(control_get_heading_auto_reset_count() == 1, "両側の壁で 200mm 走ったら、リセットは 1 回(数えた回数が sim_maze に出る)");
  s_fake_angle_deg = 0.0f;
  control_set_wall_control(false);
}

/* 制御周期を 1 回まわし、仮のジャイロが、目標の角速度どおりに回ったことにする（角度も同じだけ進める） */
static void tick_turning_as_target(void)
{
  tick(trajectory_get_speed_mm_s());
  s_fake_gyro_dps = trajectory_get_omega_deg_s();
  s_fake_angle_deg = s_fake_angle_deg + s_fake_gyro_dps * CTRL_PERIOD_S;
}

/* 8. 目標の向き */
static void test_target_heading(void)
{
  printf("[8] 目標の向き：スタートを 0° として持ち続け、ターンで回り足りなかった分を、次の直進で戻す\n");
  s_fake_angle_deg = 0.0f;
  s_fake_gyro_dps = 0.0f;
  reset();
  run_up_to(800.0f, 6000.0f);
  /* 右へ 45° のターン（目標どおりに回る） */
  trajectory_start_slalom(-45.0f, 800.0f, 700.0f, 10000.0f);
  for (int i = 0; i < 4000 && !trajectory_is_done(); i++) {
    tick_turning_as_target();
  }
  s_fake_gyro_dps = 0.0f;
  float after_turn_error_deg = control_get_angle_error_deg();
  printf("  ターンのあと：ジャイロの角度 %.2f°、角度のずれ %.3f°\n", s_fake_angle_deg, after_turn_error_deg);
  check(nearly_equal(s_fake_angle_deg, -45.0f), "（テストの確かめ）目標どおりに回ると、ジャイロの角度は −45°");
  check(fabsf(after_turn_error_deg) < 0.1f, "目標どおりに回れば、角度のずれはほぼ 0");

  /* 次の直進。本当は 3° 回り足りず −42° を向いていた */
  trajectory_start_straight(500.0f, 800.0f, 800.0f, 6000.0f);
  s_fake_angle_deg = -42.0f;
  tick(trajectory_get_speed_mm_s());
  float straight_error_deg = control_get_angle_error_deg();
  float turn_v = (s_last_right_v - s_last_left_v) / 2.0f;
  printf("  次の直進の始め：角度のずれ %.3f°、向きの分の電流 %.3fmA(− なら右へ)\n", straight_error_deg, turn_v);
  check(nearly_equal(straight_error_deg, -3.0f), "ターンが終わっても、目標の向き −45° は残り、角度のずれは −3°（右へ回し足りない）");
  check(fabsf(turn_v - (-3.0f * ANGLE_KI)) < 1.0f, "角度のずれ × ANGLE_KI だけ、右へ曲げる電流を流す(1mA まで合う。MK4 は電流)");
  s_fake_angle_deg = 0.0f;
}

/* 左右のタイヤの差を wheel_turn_mm_s、ジャイロを gyro_dps にして 1 周期まわし、向きの分の電流 [mA] を返す */
static float turn_current_with_spin(float wheel_turn_mm_s, float gyro_dps)
{
  s_fake_wheel_turn_mm_s = wheel_turn_mm_s;
  s_fake_gyro_dps = gyro_dps;
  tick(trajectory_get_speed_mm_s());
  return (s_last_right_v - s_last_left_v) / 2.0f;
}

/* 9. タイヤの空転の抑え（800mm/s で直進中。ふだんのずれは 50 + 800 × 5% = 90mm/s まで） */
static void test_spin_guard(void)
{
  printf("[9] タイヤの空転の抑え：切ってあれば印だけ、入れると空転を遅くする向きに電流を足す\n");
  reset();
  run_up_to(800.0f, 6000.0f);

  /* 切ってある（初め） */
  control_set_spin_guard(false);
  float off_mA = turn_current_with_spin(190.0f, 0.0f);
  check(fabsf(off_mA) < 1.0f, "切ってあれば、空転しても電流は変えない");
  check(s_last_flags == LOG_FLAG_WHEEL_SPIN, "切ってあっても、ログに空転の印が付く");

  /* 入れる */
  control_set_spin_guard(true);
  float left_spin_mA = turn_current_with_spin(190.0f, 0.0f);
  printf("  ずれ 190mm/s（ふだんのずれ 90 を 100 超えた）：向きの分の電流 %.1fmA\n", left_spin_mA);
  check(fabsf(left_spin_mA + 100.0f * SPIN_GUARD_GAIN) < 1.0f, "超えた 100mm/s の分だけ、右へ回す向きの電流を足す");
  float right_spin_mA = turn_current_with_spin(-190.0f, 0.0f);
  check(fabsf(right_spin_mA - 100.0f * SPIN_GUARD_GAIN) < 1.0f, "逆向きの空転なら、左へ回す向きの電流を足す");
  float small_mA = turn_current_with_spin(80.0f, 0.0f);
  check(fabsf(small_mA) < 1.0f, "ふだんのずれ（90mm/s まで）なら何もしない");
  check(s_last_flags == 0, "ふだんのずれなら、印も付かない");

  /* 機体も同じだけ回っていれば（ジャイロが同じ）、空転ではない。300mm/s ÷ トレッドの半分 = 回る速さ */
  float same_dps = 300.0f / (TREAD_MM / 2.0f) * 180.0f / 3.14159265f;
  turn_current_with_spin(300.0f, same_dps);
  check(s_last_flags == 0, "ジャイロも同じだけ回っていれば、空転と見なさない");

  control_set_spin_guard(false);
  s_fake_wheel_turn_mm_s = 0.0f;
  s_fake_gyro_dps = 0.0f;
}

/* 10. ターンのあいだに横の壁からのずれが大きく動いても、ターンを抜けた最初の周期に、その変わり方を持ち込まない */
static void test_wall_error_after_turn(void)
{
  printf("[10] ターンを抜けた直進で、横の壁の補正が急に振れない\n");
  s_fake_walls_used = 3;
  s_fake_side_error = 0.0f;
  reset();
  control_set_wall_control(true);
  run_up_to(500.0f, 6000.0f);

  /* 1. スラロームのあいだ、横のセンサが壁をなめて、ずれが大きく動く */
  trajectory_start_slalom(90.0f, 500.0f, 400.0f, 6000.0f);
  s_fake_angle_deg = 0.0f;
  for (int i = 0; i < 4000 && !trajectory_is_done(); i++) {
    s_fake_side_error = s_fake_side_error + 2.0f;
    s_fake_angle_deg = trajectory_get_angle_deg();  /* 機体は目標どおりに曲がる */
    tick(500.0f);
  }
  check(trajectory_is_done() && !s_failsafe, "ターンが終わる");

  /* 2. 抜けたら、ずれはまん中（0）に近い小さな値。最初の周期の補正は、その小さなずれの分だけのはず */
  s_fake_side_error = 0.0f;
  tick(500.0f);
  trajectory_start_straight(180.0f, 500.0f, 500.0f, 6000.0f);
  tick(500.0f);
  printf("  抜けた最初の周期に、壁の補正で曲げる角速度 %.2f deg/s\n", s_last_wall_out_deg_s);
  check(fabsf(s_last_wall_out_deg_s) < 0.1f, "ターンのあいだのずれの変わり方を、直進に持ち込まない");
  control_set_wall_control(false);
  s_fake_walls_used = 0;
  s_fake_angle_deg = 0.0f;
}

/* 前壁合わせで、1 つ前の周期の目標（ログに渡された値）どおりに、機体が動いて回ったことにして、1 周期進める */
static void tick_align_as_target(void)
{
  s_fake_gyro_dps = s_logged_target_omega_deg_s;
  s_fake_angle_deg = s_fake_angle_deg + s_fake_gyro_dps * CTRL_PERIOD_S;
  tick(s_logged_target_speed_mm_s);
}

/* 11. 前壁合わせ（ToraNeko の 2026-12-16・18 の変更から。2026-12-24） */
static void test_front_align(void)
{
  printf("[11] 前壁合わせ：目標を少しずつ変える、動いてよい距離の端\n");

  /* 目標は 0 から始まり、1 周期に ALIGN_ACCEL_MM_S2・ALIGN_ALPHA_DEG_S2 の分しか変わらない */
  reset();
  s_fake_front_distance_error_mm = 20.0f;  /* 前の壁に 20mm 近すぎる（後ろへ 5mm より多く下がりたい） */
  s_fake_front_angle_error_mm = 5.0f;      /* 右を向いている（左へ回したい） */
  control_set_front_align(true);
  check(!control_is_front_align_at_limit(), "始めたときは、端で止めていない");
  tick(0.0f);
  float last_speed_mm_s = s_logged_target_speed_mm_s;
  float last_omega_deg_s = s_logged_target_omega_deg_s;
  float biggest_speed_step = fabsf(last_speed_mm_s);
  float biggest_omega_step = fabsf(last_omega_deg_s);

  /* 目標どおりに動いたことにして、0.5 秒まわす */
  bool at_limit_before_end = false;
  for (int i = 0; i < CTRL_FREQ_HZ / 2; i++) {
    tick_align_as_target();
    biggest_speed_step = fmaxf(biggest_speed_step, fabsf(s_logged_target_speed_mm_s - last_speed_mm_s));
    biggest_omega_step = fmaxf(biggest_omega_step, fabsf(s_logged_target_omega_deg_s - last_omega_deg_s));
    last_speed_mm_s = s_logged_target_speed_mm_s;
    last_omega_deg_s = s_logged_target_omega_deg_s;
    if (control_is_front_align_at_limit() && s_fake_distance_mm > -ALIGN_BACKWARD_LIMIT_MM) {
      at_limit_before_end = true;
    }
  }
  printf("  下がった距離 %.2f mm、1 周期に変わった目標 %.3f mm/s・%.3f deg/s\n", s_fake_distance_mm, biggest_speed_step,
         biggest_omega_step);
  check(biggest_speed_step <= ALIGN_ACCEL_MM_S2 * CTRL_PERIOD_S * 1.01f, "目標の速さは、少しずつ変わる");
  check(biggest_omega_step <= ALIGN_ALPHA_DEG_S2 * CTRL_PERIOD_S * 1.01f, "目標の角速度も、少しずつ変わる");
  check(s_logged_target_omega_deg_s > 0.0f, "右を向いていれば、左へ回す");
  check(s_fake_distance_mm <= -ALIGN_BACKWARD_LIMIT_MM && s_fake_distance_mm > -ALIGN_BACKWARD_LIMIT_MM - 2.0f,
        "後ろへ ALIGN_BACKWARD_LIMIT_MM（から 2mm 以内）で止まる");
  check(control_is_front_align_at_limit(), "そこで「端で止めている」になる");
  check(!at_limit_before_end, "端に来る前は「端で止めている」にならない");
  check(fabsf(control_get_align_distance_error_mm() - 20.0f) < 0.1f, "見ているずれを読める");

  /* ずれが逆（遠すぎる）になれば、前へは動けるので、端で止めていない。ゆれを減らしているので、少し待ってから見る */
  s_fake_front_distance_error_mm = -1.0f;
  s_fake_front_angle_error_mm = 0.0f;
  for (int i = 0; i < CTRL_FREQ_HZ / 10; i++) {
    tick_align_as_target();
  }
  check(!control_is_front_align_at_limit() && s_logged_target_speed_mm_s > 0.0f, "遠すぎるときは前へ動く。端で止めていない");

  /* センサの値が 1 周期だけ跳んでも、ずれはほとんど変わらない */
  s_fake_front_distance_error_mm = 9.0f;  /* 1 周期だけ 10mm 跳ぶ */
  tick(0.0f);
  s_fake_front_distance_error_mm = -1.0f;
  check(fabsf(control_get_align_distance_error_mm() + 1.0f) < 0.5f, "1 周期だけの値の跳びは、ほとんど効かない");

  check(!s_failsafe, "ここまで、フェイルセーフにならない");

  /* やめて始め直すと、端の印は消え、始めた位置から数え直す */
  s_fake_front_distance_error_mm = 20.0f;
  control_set_front_align(false);
  control_set_front_align(true);
  check(!control_is_front_align_at_limit(), "始め直すと、端で止めていない");
  tick(0.0f);
  check(!control_is_front_align_at_limit(), "始め直した位置から 5mm までは、また下がれる");
  control_set_front_align(false);
  s_fake_front_distance_error_mm = 0.0f;
  s_fake_gyro_dps = 0.0f;
  s_fake_angle_deg = 0.0f;
}

int main(void)
{
  test_normal();
  test_stall();
  test_slow();
  test_glitch();
  test_suction_friction();
  test_diag_control();
  test_heading_hold();
  test_target_heading();
  test_spin_guard();
  test_wall_error_after_turn();
  test_front_align();

  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗 %d 件\n", s_fail_count);
  return 1;
}
