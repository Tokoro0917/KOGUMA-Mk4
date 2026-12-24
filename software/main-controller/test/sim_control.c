/*
 * sim_control.c
 * 制御のシミュレーション: 実機と同じ制御のコード(ctrl/control.c・current_ctrl.c・trajectory.c・odometry.c)を、
 * PC の上の機体のモデルにつないで走らせる。MK4 で足したもの(2026-11-29)
 *
 * ■ 何のためか
 * 基板ができる前に、制御の係数(config/ctrl_gains.h、ctrl/current_ctrl.c の CURRENT_KP・KI。今は計算の値)で、
 * 直進・ターン・その場旋回が目標に付いていくか、ゆれないか、電流・duty が上限に張り付かないかを確かめる。
 * 実機で最初に走らせるときに暴れないよう、だいたいの値を決めておく。
 *
 * ■ 機体のモデル(値は config/robot_params.h。t24 の機体)
 *   モーター(左右それぞれ): L × 電流の変わる速さ = duty × 電池 − R × 電流 − Ke × モーターの角速度
 *   タイヤの力 = Kt × ギア比 × 電流 ÷ タイヤの半径(滑らない)
 *   前に進む:  有効質量 × 加速度 = 左の力 + 右の力 − 転がりの摩擦
 *   回る:      慣性モーメント × 角加速度 = (右の力 − 左の力)× トレッドの半分
 *   インダクタンス L はまだ測っていないので、初めは 100µH(--inductance-uH で変えられる)
 *   センサ: エンコーダは 1 回転 65536 に切り捨てた数、ジャイロは本当の角速度 + ゆれ、電流は本当の電流 + ゆれ + ADC の刻み
 *
 * ■ 時間の進め方(実機の sys/scheduler.c と同じ順)
 *   20kHz ごと: 電流を測る → 電流の制御(current_ctrl_update)→ duty
 *   その 5 回に 1 回(4kHz): エンコーダ → 速さ(odometry_update)→ 速度・角度の制御(control_update)→ 電流の目標
 *   機体のモデルは 50µs を 10 に分けて進める
 *
 * ■ 走らせる動き(探索・最短走行と同じ値。config/run_params.h・turn_params.h)
 *   1. 探索の直進: 3 区画(540mm)を 500mm/s・3000mm/s² で走って止まる
 *   2. 探索のスラローム: 半区画進んで、左に 90° のスラローム、半区画進んで止まる(500mm/s)
 *   3. その場 180° 旋回(720deg/s・7200deg/s²)
 *   4. 最短の直進: 12 区画(2160mm)を 3000mm/s・14000mm/s² で走って止まる
 *   5. 大回り 90°(800mm/s): 助走 1 区画 → ターン → 1 区画で止まる
 *   6. 吸引探索のスラローム(1000mm/s。角速度 2 倍・角加速度 4 倍)
 *   7. 外から押す: 500mm/s で直進中に、後ろから 0.3N で 30ms 押す(ぶつかった・床の段差のかわり)。速さの係数で戻り方が変わる
 *   8. 外から回す: 500mm/s で直進中に、0.002N・m で 30ms 回す(片輪が滑った・柱をこすったかわり)。角度の係数で戻り方が変わる
 *
 * ■ タイヤが滑るモデル(--slip のときだけ。2026-12-23)
 * 上のモデルは「タイヤは滑らない」としている。--slip では、タイヤの回転と機体の速さを別々に進めて、滑りも計算する。
 *   1. モーターの力は、まずタイヤを回す(タイヤ 1 つの回る部品の重さは、有効質量 − 機体の質量 の半分)
 *   2. タイヤの面と床の「ずれの速さ」から、床がタイヤを押す力を求める(tire_force)。力はグリップの上限で頭打ちになり、
 *      滑り出すと少し下がる(SLIDE_RATIO)。前後と横の力は、合わせて上限まで(摩擦円)
 *   3. 機体は、床から受ける力だけで動く。だから滑ると、エンコーダ(タイヤの回転)と本当の速さがずれる
 * グリップは「滑り出す加速度 [mm/s²]」で決める。吸引なしの 14900 は μ 1.52(docs/spec.md。MK3 で測った下限)× 9810mm/s²。
 * 片輪だけ・一部だけ滑りやすい床(ほこり)も入れられる。走らせる場面と確かめは s_slip_cases のところ。
 * 滑りの形(SLIDE_RATIO・GRIP_SLIP_*)は仮の値なので、細かい数字ではなく、止まるか・暴れるかを見る。
 *
 * ジャイロは、LSM6DSR の中のフィルタの遅れのかわりに、時定数 --gyro-delay-ms(初めは 0.3ms)で遅らせる。
 *
 * ■ 使い方(test/ で)
 *   make sim_control && ./sim_control                 ← まとめの表と、確かめ(make でも走る)
 *   ./sim_control --slip                                 ← タイヤが滑る場面の表と、確かめ(make でも走る)
 *   ./sim_control --slip --spin-guard                    ← 空転の抑え(set ctrl.spin_guard 1 と同じ)を入れて、同じ場面
 *   ./sim_control --csv /tmp/sim                         ← 動きごとに /tmp/sim_1.csv … を書く(tools/sim_plot.py でグラフに)
 *   ./sim_control --inductance-uH 30 --friction-scale 3 --mass-scale 1.2 --gyro-delay-ms 1   ← モデルを変えて、ずれに強いかを見る
 *   python3 ../tools/sim_sweep.py                        ← 係数を変えて何回も作り直し、くらべる
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config/ctrl_gains.h"
#include "config/robot_params.h"
#include "config/run_params.h"
#include "config/turn_params.h"
#include "ctrl/control.h"
#include "ctrl/current_ctrl.h"
#include "ctrl/odometry.h"
#include "ctrl/side_edge.h"
#include "ctrl/trajectory.h"
#include "ctrl/wall_ctrl.h"
#include "drv/current.h"
#include "drv/encoder.h"
#include "drv/fan.h"
#include "drv/imu.h"
#include "drv/motor.h"
#include "sys/failsafe.h"
#include "sys/log.h"

/* 割り込みを止める・戻す（本物は App/drv/irq.c）。PC では割り込みがないので、何もしない */
void irq_disable(void)
{
}

void irq_enable(void)
{
}

#define PI_VALUE 3.14159265f
#define DEG_TO_RAD (PI_VALUE / 180.0f)
#define SUB_STEPS 10                 /* 50µs を何回に分けてモデルを進めるか */
#define BATTERY_V 11.5f              /* 電池の電圧 [V](走っているあいだの、少し下がった値) */
#define ADC_MA_PER_COUNT 3.22f       /* 電流の ADC の 1 カウント [mA](drv/current.c) */

/* ---------------------------------------------------------------------------
 * モデルの値(コマンドの引数で変えられる)
 * ------------------------------------------------------------------------- */

static float s_inductance_h = 0.0001f;   /* インダクタンス [H] */
static float s_friction_n = 0.04f;       /* 転がりの摩擦の力 [N](機体全体。仮。FF_FRICTION_MA × 2 輪 ≒ 0.04N に合わせた) */
static float s_mass_scale = 1.0f;        /* 本当の重さ・慣性が、計算の値の何倍か(ずれに強いかを見る) */
static bool s_noise = true;              /* センサのゆれを入れるか */
static float s_gyro_delay_s = 0.0003f;   /* ジャイロの遅れの時定数 [s] */

/* 外からの力(動きの 7・8)。s_disturb_start_s から s_disturb_length_s のあいだ、前向きの力と左回りのトルクを足す */
static float s_disturb_start_s = -1.0f;
static float s_disturb_length_s = 0.0f;
static float s_disturb_force_n = 0.0f;
static float s_disturb_torque_nm = 0.0f;
static float s_time_s = 0.0f;            /* 動きを始めてからの時刻 [s] */
static float s_gyro_filtered_dps = 0.0f; /* 遅らせたジャイロの値 */

/* タイヤの滑り(先頭のコメントの「タイヤが滑るモデル」。--slip のときだけ使う)。s_grip_mm_s2 が 0 なら滑らない(今までのモデル) */
#define SLIDE_RATIO 0.8f             /* 滑り出したあとのグリップが、滑り出す前の何倍か(仮) */
#define GRIP_SLIP_BASE_MM_S 5.0f     /* グリップが上限になる滑りの速さ [mm/s](ゆっくりのとき。仮) */
#define GRIP_SLIP_RATIO 0.05f        /* それに足す、タイヤの速さに対する割合(5%。ゴムのタイヤの、だいたいの値) */
#define SLIDING_MM_S 100.0f          /* これより速くずれていたら「滑っている」と数える [mm/s] */
static float s_grip_mm_s2 = 0.0f;    /* 滑り出す加速度 [mm/s²](両輪とも同じ床のとき) */
static float s_patch_start_mm = -1.0f;  /* ほこりのある所が始まる、機体の進んだ距離 [mm](−1 ならない) */
static float s_patch_length_mm = 0.0f;  /* ほこりのある所の長さ [mm] */
static float s_patch_left_ratio = 1.0f;   /* ほこりのある所での、左のタイヤのグリップの倍率 */
static float s_patch_right_ratio = 1.0f;
static float s_path_mm = 0.0f;           /* 機体が本当に進んだ距離 [mm] */

/* ---------------------------------------------------------------------------
 * 機体の本当の状態
 * ------------------------------------------------------------------------- */

typedef struct {
  float speed_m_s;        /* 前に進む速さ [m/s] */
  float omega_rad_s;      /* 角速度 [rad/s](左回りが +) */
  float accel_m_s2;       /* 前後の加速度 [m/s²] */
  float x_m;              /* 位置 [m](走り始めの向きが x) */
  float y_m;
  float heading_rad;      /* 向き [rad] */
  float left_wheel_m;     /* 左のタイヤが進んだ距離 [m] */
  float right_wheel_m;
  float left_current_a;   /* 左のモーターの電流 [A](前に進む向きが +) */
  float right_current_a;
  /* ここから下は、滑るモデルだけが使う */
  float side_speed_m_s;   /* 機体が横へ滑る速さ [m/s](左が +) */
  float left_tire_m_s;    /* 左のタイヤの、床に触れる面の速さ [m/s] */
  float right_tire_m_s;
  float left_slip_m_s;    /* 左のタイヤと床の、前後のずれの速さ [m/s](+ なら空回り) */
  float right_slip_m_s;
} plant_t;

static plant_t s_plant;
static float s_duty_left = 0.0f;   /* 電流の制御が出した duty(drv/motor.c の代わり) */
static float s_duty_right = 0.0f;
static float s_measured_left_mA = 0.0f;   /* この 20kHz の回に測った電流 */
static float s_measured_right_mA = 0.0f;
static float s_gyro_dps = 0.0f;           /* ジャイロの値 */
static float s_gyro_angle_deg = 0.0f;     /* ジャイロを足した角度(drv/imu.c と同じ) */
static bool s_failsafe = false;

/* 0 平均、ばらつき 1 の乱数(決まった種から作るので、毎回同じ結果になる) */
static uint32_t s_random_state = 12345;
static float random_normal(void)
{
  float u1 = 0.0f;
  float u2 = 0.0f;
  do {
    s_random_state = s_random_state * 1103515245u + 12345u;
    u1 = (s_random_state / 65536u % 32768u + 1) / 32769.0f;
    s_random_state = s_random_state * 1103515245u + 12345u;
    u2 = (s_random_state / 65536u % 32768u) / 32768.0f;
  } while (u1 <= 0.0f);
  return sqrtf(-2.0f * logf(u1)) * cosf(2.0f * PI_VALUE * u2);
}

/* センサのゆれ(s_noise が false なら 0) */
static float noise(float size)
{
  if (!s_noise) {
    return 0.0f;
  }
  return random_normal() * size;
}

/* 1 つのモーターの電流を dt 秒進める */
static float step_current(float current_a, float duty, float wheel_speed_m_s, float dt_s)
{
  float motor_rad_s = wheel_speed_m_s * GEAR_RATIO / (TIRE_DIAMETER_MM / 2000.0f);
  float voltage_v = duty * BATTERY_V - MOTOR_RESISTANCE_OHM * current_a - MOTOR_KE_V_PER_RAD_S * motor_rad_s;
  return current_a + voltage_v / s_inductance_h * dt_s;
}

/* 機体を dt 秒進める */
static void step_plant(float dt_s)
{
  float half_tread_m = TREAD_MM / 2000.0f;
  float left_speed = s_plant.speed_m_s - s_plant.omega_rad_s * half_tread_m;
  float right_speed = s_plant.speed_m_s + s_plant.omega_rad_s * half_tread_m;
  s_plant.left_current_a = step_current(s_plant.left_current_a, s_duty_left, left_speed, dt_s);
  s_plant.right_current_a = step_current(s_plant.right_current_a, s_duty_right, right_speed, dt_s);

  float force_per_a = MOTOR_KT_NM_PER_A * GEAR_RATIO / (TIRE_DIAMETER_MM / 2000.0f);
  float left_force = force_per_a * s_plant.left_current_a;
  float right_force = force_per_a * s_plant.right_current_a;
  float friction = 0.0f;
  if (s_plant.speed_m_s > 0.001f) {
    friction = s_friction_n;
  } else if (s_plant.speed_m_s < -0.001f) {
    friction = -s_friction_n;
  }
  float mass_kg = EFFECTIVE_MASS_G / 1000.0f * s_mass_scale;
  float inertia = (INERTIA_G_CM2 * 1e-7f + 0.0101f * half_tread_m * half_tread_m) * s_mass_scale;  /* 本体 + ロータの分 */
  float disturb_force = 0.0f;
  float disturb_torque = 0.0f;
  if (s_time_s >= s_disturb_start_s && s_time_s < s_disturb_start_s + s_disturb_length_s) {
    disturb_force = s_disturb_force_n;
    disturb_torque = s_disturb_torque_nm;
  }
  s_plant.accel_m_s2 = (left_force + right_force - friction + disturb_force) / mass_kg;
  float alpha = ((right_force - left_force) * half_tread_m + disturb_torque) / inertia;

  s_plant.speed_m_s = s_plant.speed_m_s + s_plant.accel_m_s2 * dt_s;
  s_plant.omega_rad_s = s_plant.omega_rad_s + alpha * dt_s;
  s_plant.heading_rad = s_plant.heading_rad + s_plant.omega_rad_s * dt_s;
  s_plant.x_m = s_plant.x_m + s_plant.speed_m_s * cosf(s_plant.heading_rad) * dt_s;
  s_plant.y_m = s_plant.y_m + s_plant.speed_m_s * sinf(s_plant.heading_rad) * dt_s;
  s_plant.left_wheel_m = s_plant.left_wheel_m + left_speed * dt_s;
  s_plant.right_wheel_m = s_plant.right_wheel_m + right_speed * dt_s;
  /* ジャイロの遅れ(1 次の遅れ: 時定数ぶんかけて、本当の値に近づく) */
  float true_dps = s_plant.omega_rad_s / DEG_TO_RAD;
  s_gyro_filtered_dps = s_gyro_filtered_dps + (true_dps - s_gyro_filtered_dps) * dt_s / (s_gyro_delay_s + dt_s);
  s_time_s = s_time_s + dt_s;
}

/* タイヤ 1 つが床から受ける力 [N] を求める。
 *   slip_forward・slip_side: タイヤの面が床に対してずれる速さ [m/s](前・左が +)
 *   grip_n: このタイヤが出せる力の上限 [N](前後と横を合わせた大きさの上限)
 * ずれが小さいうちは、ずれに比例して力が増える。上限まで来ると滑り出し、力は SLIDE_RATIO 倍まで下がる。
 * 力の向きは、ずれを減らす向き */
static void tire_force(float slip_forward, float slip_side, float tire_speed_m_s, float grip_n,
                       float *force_forward, float *force_side)
{
  float slip = sqrtf(slip_forward * slip_forward + slip_side * slip_side);
  if (slip < 1e-7f) {
    *force_forward = 0.0f;
    *force_side = 0.0f;
    return;
  }
  float full_slip = GRIP_SLIP_BASE_MM_S / 1000.0f + GRIP_SLIP_RATIO * fabsf(tire_speed_m_s);
  float x = slip / full_slip;   /* 1 で上限 */
  float ratio = x;
  if (x > 1.0f) {
    ratio = 1.0f - (1.0f - SLIDE_RATIO) * (x - 1.0f);   /* 上限を超えたら、ずれが 2 倍になるまでに SLIDE_RATIO まで下げる */
    if (ratio < SLIDE_RATIO) {
      ratio = SLIDE_RATIO;
    }
  }
  *force_forward = grip_n * ratio * slip_forward / slip;
  *force_side = grip_n * ratio * slip_side / slip;
}

/* 機体を dt 秒進める(タイヤが滑るモデル。先頭のコメント) */
static void step_plant_with_slip(float dt_s)
{
  float half_tread_m = TREAD_MM / 2000.0f;
  float body_kg = ROBOT_MASS_G / 1000.0f * s_mass_scale;
  float wheel_kg = (EFFECTIVE_MASS_G - ROBOT_MASS_G) / 2000.0f;   /* タイヤ 1 つの、回る部品の重さ(質量に直した分) */
  float inertia = INERTIA_G_CM2 * 1e-7f * s_mass_scale;

  /* 1. モーターの電流と、タイヤを回す力 */
  s_plant.left_current_a = step_current(s_plant.left_current_a, s_duty_left, s_plant.left_tire_m_s, dt_s);
  s_plant.right_current_a = step_current(s_plant.right_current_a, s_duty_right, s_plant.right_tire_m_s, dt_s);
  float force_per_a = MOTOR_KT_NM_PER_A * GEAR_RATIO / (TIRE_DIAMETER_MM / 2000.0f);
  float left_motor_n = force_per_a * s_plant.left_current_a;
  float right_motor_n = force_per_a * s_plant.right_current_a;

  /* 2. タイヤと床のずれ → 床から受ける力 */
  float left_ground = s_plant.speed_m_s - s_plant.omega_rad_s * half_tread_m;
  float right_ground = s_plant.speed_m_s + s_plant.omega_rad_s * half_tread_m;
  s_plant.left_slip_m_s = s_plant.left_tire_m_s - left_ground;
  s_plant.right_slip_m_s = s_plant.right_tire_m_s - right_ground;
  float wheel_grip_n = body_kg * s_grip_mm_s2 / 1000.0f / 2.0f;
  float left_grip_n = wheel_grip_n;
  float right_grip_n = wheel_grip_n;
  if (s_patch_start_mm >= 0.0f && s_path_mm >= s_patch_start_mm && s_path_mm < s_patch_start_mm + s_patch_length_mm) {
    left_grip_n = wheel_grip_n * s_patch_left_ratio;
    right_grip_n = wheel_grip_n * s_patch_right_ratio;
  }
  float left_forward_n = 0.0f;
  float left_side_n = 0.0f;
  float right_forward_n = 0.0f;
  float right_side_n = 0.0f;
  tire_force(s_plant.left_slip_m_s, -s_plant.side_speed_m_s, s_plant.left_tire_m_s, left_grip_n, &left_forward_n, &left_side_n);
  tire_force(s_plant.right_slip_m_s, -s_plant.side_speed_m_s, s_plant.right_tire_m_s, right_grip_n, &right_forward_n, &right_side_n);

  /* 3. 転がりの摩擦と、外からの力 */
  float friction = 0.0f;
  if (s_plant.speed_m_s > 0.001f) {
    friction = s_friction_n;
  } else if (s_plant.speed_m_s < -0.001f) {
    friction = -s_friction_n;
  }
  float disturb_force = 0.0f;
  float disturb_torque = 0.0f;
  if (s_time_s >= s_disturb_start_s && s_time_s < s_disturb_start_s + s_disturb_length_s) {
    disturb_force = s_disturb_force_n;
    disturb_torque = s_disturb_torque_nm;
  }

  /* 4. 力から、タイヤと機体の速さを進める。機体の向きが変わるので、前と横の速さは入れかわっていく(omega の項) */
  s_plant.accel_m_s2 = (left_forward_n + right_forward_n - friction + disturb_force) / body_kg;
  float side_accel = (left_side_n + right_side_n) / body_kg;
  float alpha = ((right_forward_n - left_forward_n) * half_tread_m + disturb_torque) / inertia;
  float speed = s_plant.speed_m_s;
  float side_speed = s_plant.side_speed_m_s;
  s_plant.speed_m_s = speed + (s_plant.accel_m_s2 + s_plant.omega_rad_s * side_speed) * dt_s;
  s_plant.side_speed_m_s = side_speed + (side_accel - s_plant.omega_rad_s * speed) * dt_s;
  s_plant.omega_rad_s = s_plant.omega_rad_s + alpha * dt_s;
  s_plant.left_tire_m_s = s_plant.left_tire_m_s + (left_motor_n - left_forward_n) / wheel_kg * dt_s;
  s_plant.right_tire_m_s = s_plant.right_tire_m_s + (right_motor_n - right_forward_n) / wheel_kg * dt_s;

  /* 5. 位置・向き・タイヤが回った距離(エンコーダが読むのは、タイヤが回った距離) */
  float c = cosf(s_plant.heading_rad);
  float n = sinf(s_plant.heading_rad);
  s_plant.x_m = s_plant.x_m + (s_plant.speed_m_s * c - s_plant.side_speed_m_s * n) * dt_s;
  s_plant.y_m = s_plant.y_m + (s_plant.speed_m_s * n + s_plant.side_speed_m_s * c) * dt_s;
  s_plant.heading_rad = s_plant.heading_rad + s_plant.omega_rad_s * dt_s;
  s_plant.left_wheel_m = s_plant.left_wheel_m + s_plant.left_tire_m_s * dt_s;
  s_plant.right_wheel_m = s_plant.right_wheel_m + s_plant.right_tire_m_s * dt_s;
  s_path_mm = s_path_mm + fabsf(s_plant.speed_m_s) * dt_s * 1000.0f;

  float true_dps = s_plant.omega_rad_s / DEG_TO_RAD;
  s_gyro_filtered_dps = s_gyro_filtered_dps + (true_dps - s_gyro_filtered_dps) * dt_s / (s_gyro_delay_s + dt_s);
  s_time_s = s_time_s + dt_s;
}

/* ---------------------------------------------------------------------------
 * 制御のコードが使う関数の、モデルにつないだもの(drv/ の代わり)
 * ------------------------------------------------------------------------- */

/* エンコーダ: タイヤが進んだ距離を、1 回転 65536 の数に切り捨てる */
static int32_t wheel_count(float wheel_m)
{
  float revolutions = wheel_m * 1000.0f / (TIRE_DIAMETER_MM * PI_VALUE);
  return (int32_t)floorf(revolutions * ENCODER_COUNT_PER_REV);
}
int32_t encoder_get_left_total(void) { return wheel_count(s_plant.left_wheel_m); }
int32_t encoder_get_right_total(void) { return wheel_count(s_plant.right_wheel_m); }
uint32_t encoder_get_left_error_count(void) { return 0; }
uint32_t encoder_get_right_error_count(void) { return 0; }

/* IMU: ジャイロは 4kHz ごとに読む(sim_tick_control で更新) */
float imu_get_gyro_z_dps(void) { return s_gyro_dps; }
float imu_get_angle_deg(void) { return s_gyro_angle_deg; }
float imu_get_accel_y_mps2(void) { return s_plant.accel_m_s2 + noise(0.05f); }

/* 電流・電池 */
float current_get_left_mA(void) { return s_measured_left_mA; }
float current_get_right_mA(void) { return s_measured_right_mA; }
float current_get_battery_v(void) { return BATTERY_V; }

/* モーター */
void motor_set_duty(float left_duty, float right_duty)
{
  s_duty_left = left_duty;
  s_duty_right = right_duty;
}
void motor_stop(void)
{
  s_duty_left = 0.0f;
  s_duty_right = 0.0f;
}
void motor_enable(bool on) { (void)on; }
bool motor_is_fault(void) { return false; }

/* ファン(吸引なし) */
float fan_get_voltage(void) { return 0.0f; }
float fan_get_current_mA(void) { return 0.0f; }

/* 壁センサ(壁なし。横壁制御は使わない) */
int32_t wall_ctrl_get_left(void) { return 0; }
int32_t wall_ctrl_get_right(void) { return 0; }
int32_t wall_ctrl_get_front_left(void) { return 0; }
int32_t wall_ctrl_get_front_right(void) { return 0; }
float wall_ctrl_get_left_mm(void) { return 84.0f; }
float wall_ctrl_get_right_mm(void) { return 84.0f; }
float wall_ctrl_get_front_left_mm(void) { return 200.0f; }
float wall_ctrl_get_front_right_mm(void) { return 200.0f; }
float wall_ctrl_get_front_distance_mm(void) { return 200.0f; }
float wall_ctrl_get_align_front_left_mm(void) { return 200.0f; }
float wall_ctrl_get_align_front_right_mm(void) { return 200.0f; }
float wall_ctrl_get_side_error(void) { return 0.0f; }
int wall_ctrl_get_side_walls_used(void) { return 0; }
void wall_ctrl_reset_end_check(float distance_mm) { (void)distance_mm; }
void wall_ctrl_update_end_check(float distance_mm) { (void)distance_mm; }
float wall_ctrl_get_diag_error(void) { return 0.0f; }
int wall_ctrl_get_diag_used(void) { return 0; }
float wall_ctrl_get_front_distance_error(void) { return 0.0f; }
float wall_ctrl_get_front_angle_error(void) { return 0.0f; }
void side_edge_reset(void) {}
void side_edge_update(float distance_mm, int32_t left_value, int32_t right_value, bool is_straight)
{
  (void)distance_mm;
  (void)left_value;
  (void)right_value;
  (void)is_straight;
}

/* フェイルセーフ・ログ */
bool failsafe_is_stopped(void) { return s_failsafe; }
void failsafe_stop(void) { s_failsafe = true; }
void log_record(log_values_t values) { (void)values; }

/* ---------------------------------------------------------------------------
 * 時間を進める
 * ------------------------------------------------------------------------- */

static int s_tick_count = 0;

/* 4kHz の処理(sys/scheduler.c の run_control と同じ順) */
static void sim_tick_control(void)
{
  s_gyro_dps = s_gyro_filtered_dps + noise(0.2f);
  s_gyro_angle_deg = s_gyro_angle_deg + s_gyro_dps * CTRL_PERIOD_S;
  odometry_update();
  current_ctrl_set_wheel_speed(odometry_get_left_speed_mm_s(), odometry_get_right_speed_mm_s());
  control_update();
}

/* 電流の ADC の値(本当の電流 + ゆれを、ADC の刻みに丸める) */
static float measure_current_mA(float current_a)
{
  float mA = current_a * 1000.0f + noise(5.0f);
  return roundf(mA / ADC_MA_PER_COUNT) * ADC_MA_PER_COUNT;
}

/* 20kHz の 1 回 */
static void sim_tick(void)
{
  s_measured_left_mA = measure_current_mA(s_plant.left_current_a);
  s_measured_right_mA = measure_current_mA(s_plant.right_current_a);
  current_ctrl_update();
  s_tick_count = s_tick_count + 1;
  if (s_tick_count >= 5) {
    s_tick_count = 0;
    sim_tick_control();
  }
  for (int i = 0; i < SUB_STEPS; i++) {
    if (s_grip_mm_s2 > 0.0f) {
      step_plant_with_slip(CURRENT_CTRL_PERIOD_S / SUB_STEPS);
    } else {
      step_plant(CURRENT_CTRL_PERIOD_S / SUB_STEPS);
    }
  }
}

/* ---------------------------------------------------------------------------
 * 動き(直進・スラローム・その場旋回を並べたもの)
 * ------------------------------------------------------------------------- */

typedef enum {
  SEGMENT_STRAIGHT,   /* a 距離 [mm]、b 最高速 [mm/s]、c 終わりの速さ [mm/s]、d 加速度 [mm/s²] */
  SEGMENT_SLALOM,     /* a 角度 [deg]、b 速さ [mm/s]、c 最高の角速度 [deg/s]、d 角加速度 [deg/s²] */
  SEGMENT_PIVOT,      /* a 角度 [deg]、b 最高の角速度 [deg/s]、c 角加速度 [deg/s²] */
  SEGMENT_END,
} segment_kind_t;

typedef struct {
  segment_kind_t kind;
  float a;
  float b;
  float c;
  float d;
} segment_t;

#define SEGMENT_MAX 6

typedef struct {
  const char *name;
  segment_t segments[SEGMENT_MAX];
  float disturb_start_s;    /* 外から押し始める時刻 [s](-1 なら押さない) */
  float disturb_force_n;    /* 前向きの力 [N] */
  float disturb_torque_nm;  /* 左回りのトルク [N・m] */
} scenario_t;

/* 動きの一覧(先頭のコメントの 1〜6) */
static const scenario_t s_scenarios[] = {
  {"探索の直進 540mm", {
    {SEGMENT_STRAIGHT, 3 * CELL_MM, SEARCH_SPEED_MM_S, 0.0f, SEARCH_ACCEL_MM_S2},
    {SEGMENT_END, 0, 0, 0, 0}}, -1.0f, 0.0f, 0.0f},
  {"探索のスラローム 90°", {
    {SEGMENT_STRAIGHT, HALF_CELL_MM + SLALOM_PRE_MM, SEARCH_SPEED_MM_S, SEARCH_SPEED_MM_S, SEARCH_ACCEL_MM_S2},
    {SEGMENT_SLALOM, 90.0f, SEARCH_SPEED_MM_S, SLALOM_OMEGA_DEG_S, SLALOM_ALPHA_DEG_S2},
    {SEGMENT_STRAIGHT, SLALOM_POST_MM + HALF_CELL_MM, SEARCH_SPEED_MM_S, 0.0f, SEARCH_ACCEL_MM_S2},
    {SEGMENT_END, 0, 0, 0, 0}}, -1.0f, 0.0f, 0.0f},
  {"その場 180°", {
    {SEGMENT_PIVOT, 180.0f, PIVOT_OMEGA_DEG_S, PIVOT_ALPHA_DEG_S2, 0.0f},
    {SEGMENT_END, 0, 0, 0, 0}}, -1.0f, 0.0f, 0.0f},
  {"最短の直進 2160mm", {
    {SEGMENT_STRAIGHT, 12 * CELL_MM, 3000.0f, 0.0f, 14000.0f},
    {SEGMENT_END, 0, 0, 0, 0}}, -1.0f, 0.0f, 0.0f},
  {"大回り 90°(1000mm/s)", {
    {SEGMENT_STRAIGHT, CELL_MM + BIG90_PRE_MM, BIG90_SPEED_MM_S, BIG90_SPEED_MM_S, 6000.0f},
    {SEGMENT_SLALOM, 90.0f, BIG90_SPEED_MM_S, BIG90_OMEGA_DEG_S, BIG90_ALPHA_DEG_S2},
    {SEGMENT_STRAIGHT, BIG90_POST_MM + CELL_MM, BIG90_SPEED_MM_S, 0.0f, 6000.0f},
    {SEGMENT_END, 0, 0, 0, 0}}, -1.0f, 0.0f, 0.0f},
  {"吸引探索のスラローム(1000mm/s)", {
    {SEGMENT_STRAIGHT, HALF_CELL_MM + SLALOM_PRE_MM, SUCTION_SEARCH_SPEED_MM_S, SUCTION_SEARCH_SPEED_MM_S, SUCTION_SEARCH_ACCEL_MM_S2},
    {SEGMENT_SLALOM, 90.0f, SUCTION_SEARCH_SPEED_MM_S, SLALOM_OMEGA_DEG_S * 2.0f, SLALOM_ALPHA_DEG_S2 * 4.0f},
    {SEGMENT_STRAIGHT, SLALOM_POST_MM + HALF_CELL_MM, SUCTION_SEARCH_SPEED_MM_S, 0.0f, SUCTION_SEARCH_ACCEL_MM_S2},
    {SEGMENT_END, 0, 0, 0, 0}}, -1.0f, 0.0f, 0.0f},
  {"外から押す(0.3N を 30ms)", {
    {SEGMENT_STRAIGHT, 4 * CELL_MM, SEARCH_SPEED_MM_S, 0.0f, SEARCH_ACCEL_MM_S2},
    {SEGMENT_END, 0, 0, 0, 0}}, 0.6f, 0.3f, 0.0f},
  {"外から回す(0.002N・m を 30ms)", {
    {SEGMENT_STRAIGHT, 4 * CELL_MM, SEARCH_SPEED_MM_S, 0.0f, SEARCH_ACCEL_MM_S2},
    {SEGMENT_END, 0, 0, 0, 0}}, 0.6f, 0.0f, 0.002f},
};
#define SCENARIO_COUNT ((int)(sizeof(s_scenarios) / sizeof(s_scenarios[0])))

/* 1 つの区間を始める */
static void start_segment(const segment_t *segment)
{
  if (segment->kind == SEGMENT_STRAIGHT) {
    trajectory_start_straight(segment->a, segment->b, segment->c, segment->d);
  } else if (segment->kind == SEGMENT_SLALOM) {
    trajectory_start_slalom(segment->a, segment->b, segment->c, segment->d);
  } else if (segment->kind == SEGMENT_PIVOT) {
    trajectory_start_pivot(segment->a, segment->b, segment->c);
  }
}

/* 1 つの動きの結果 */
typedef struct {
  float max_speed_error_mm_s;   /* 目標の速さとのずれのいちばん大きいもの */
  float max_omega_error_dps;    /* 目標の角速度とのずれのいちばん大きいもの */
  float max_position_error_mm;  /* 目標の軌道の位置とのずれのいちばん大きいもの */
  float end_position_error_mm;  /* 止まったときの位置のずれ */
  float end_heading_error_deg;  /* 止まったときの向きのずれ */
  float max_current_mA;         /* 電流のいちばん大きいもの(左右) */
  float max_duty;               /* |duty| のいちばん大きいもの */
  float current_rms_error_mA;   /* 電流の目標とのずれ(2 乗平均の平方根) */
  float settle_wobble_dps;      /* 止まったあとの角速度のゆれ(最後の 0.1 秒の |ω| の最大) */
  bool failsafe;
  float max_slip_mm_s;          /* タイヤと床の前後のずれの、いちばん大きいもの(滑るモデルだけ) */
  float max_side_slip_mm_s;     /* 機体が横へ滑る速さの、いちばん大きいもの */
  float slide_ms;               /* どちらかのタイヤが滑っていた時間 */
  bool tripped;                 /* 電流の守り(5.5A)で止まった */
} result_t;

/* value が今までの最大より大きければ入れ替える */
static void keep_max(float *max_value, float value)
{
  if (fabsf(value) > *max_value) {
    *max_value = fabsf(value);
  }
}

/* 動き scenario を走らせて結果を返す。csv が NULL でなければ、1ms ごとの値を書く */
static result_t run_scenario(const scenario_t *scenario, FILE *csv)
{
  memset(&s_plant, 0, sizeof(s_plant));
  s_time_s = 0.0f;
  s_path_mm = 0.0f;
  s_gyro_filtered_dps = 0.0f;
  s_disturb_start_s = scenario->disturb_start_s;
  s_disturb_length_s = 0.03f;
  s_disturb_force_n = scenario->disturb_force_n;
  s_disturb_torque_nm = scenario->disturb_torque_nm;
  s_duty_left = 0.0f;
  s_duty_right = 0.0f;
  s_gyro_angle_deg = 0.0f;
  s_failsafe = false;
  s_tick_count = 0;
  s_random_state = 12345;
  current_ctrl_unlock();   /* 前の動きが守り・フェイルセーフで止まっていても、また回せるようにする */
  current_ctrl_stop();
  odometry_init();
  control_start();

  result_t result;
  memset(&result, 0, sizeof(result));
  float ideal_x_mm = 0.0f;   /* 目標の速さ・角速度を足していった、本当なら居るはずの位置と向き */
  float ideal_y_mm = 0.0f;
  float ideal_heading_rad = 0.0f;
  double current_error_sum = 0.0;
  long current_error_count = 0;

  int index = 0;
  start_segment(&scenario->segments[0]);
  int settle_ticks = 0;          /* 全部終わってから数えた 20kHz の回数 */
  long tick = 0;
  if (csv != NULL) {
    fprintf(csv, "t,v_target,v,w_target,w,i_L_target,i_L,i_R_target,i_R,duty_L,duty_R,pos_err_mm,heading_err_deg\n");
  }
  while (settle_ticks < 0.3f * CURRENT_CTRL_FREQ_HZ && tick < 20 * CURRENT_CTRL_FREQ_HZ) {
    sim_tick();
    tick = tick + 1;
    if (s_failsafe) {
      result.failsafe = true;
      break;
    }
    /* 区間が終わったら次へ。最後の区間が終わったら 0.3 秒そのまま止まる */
    bool all_done = scenario->segments[index].kind == SEGMENT_END;
    if (!all_done && trajectory_is_done()) {
      index = index + 1;
      if (scenario->segments[index].kind != SEGMENT_END) {
        start_segment(&scenario->segments[index]);
      }
    }
    if (all_done) {
      settle_ticks = settle_ticks + 1;
    }

    /* 目標どおりなら居るはずの位置(20kHz ごとに、今の目標の速さ・角速度で進める) */
    float target_speed = trajectory_get_speed_mm_s();
    float target_omega = trajectory_get_omega_deg_s();
    ideal_heading_rad = ideal_heading_rad + target_omega * DEG_TO_RAD * CURRENT_CTRL_PERIOD_S;
    ideal_x_mm = ideal_x_mm + target_speed * cosf(ideal_heading_rad) * CURRENT_CTRL_PERIOD_S;
    ideal_y_mm = ideal_y_mm + target_speed * sinf(ideal_heading_rad) * CURRENT_CTRL_PERIOD_S;

    float speed_mm_s = s_plant.speed_m_s * 1000.0f;
    float omega_dps = s_plant.omega_rad_s / DEG_TO_RAD;
    float dx = s_plant.x_m * 1000.0f - ideal_x_mm;
    float dy = s_plant.y_m * 1000.0f - ideal_y_mm;
    float position_error = sqrtf(dx * dx + dy * dy);
    float heading_error = (s_plant.heading_rad - ideal_heading_rad) / DEG_TO_RAD;
    keep_max(&result.max_speed_error_mm_s, target_speed - speed_mm_s);
    keep_max(&result.max_omega_error_dps, target_omega - omega_dps);
    keep_max(&result.max_position_error_mm, position_error);
    keep_max(&result.max_slip_mm_s, s_plant.left_slip_m_s * 1000.0f);
    keep_max(&result.max_slip_mm_s, s_plant.right_slip_m_s * 1000.0f);
    keep_max(&result.max_side_slip_mm_s, s_plant.side_speed_m_s * 1000.0f);
    bool sliding = fabsf(s_plant.left_slip_m_s) * 1000.0f > SLIDING_MM_S
                   || fabsf(s_plant.right_slip_m_s) * 1000.0f > SLIDING_MM_S
                   || fabsf(s_plant.side_speed_m_s) * 1000.0f > SLIDING_MM_S;
    if (sliding) {
      result.slide_ms = result.slide_ms + CURRENT_CTRL_PERIOD_S * 1000.0f;
    }
    if (current_ctrl_is_tripped()) {
      result.tripped = true;
    }
    keep_max(&result.max_current_mA, s_plant.left_current_a * 1000.0f);
    keep_max(&result.max_current_mA, s_plant.right_current_a * 1000.0f);
    keep_max(&result.max_duty, s_duty_left);
    keep_max(&result.max_duty, s_duty_right);
    float left_error = current_ctrl_get_left_target_mA() - s_plant.left_current_a * 1000.0f;
    float right_error = current_ctrl_get_right_target_mA() - s_plant.right_current_a * 1000.0f;
    current_error_sum = current_error_sum + left_error * left_error + right_error * right_error;
    current_error_count = current_error_count + 2;
    if (all_done && settle_ticks > 0.2f * CURRENT_CTRL_FREQ_HZ) {
      keep_max(&result.settle_wobble_dps, omega_dps);
    }
    result.end_position_error_mm = position_error;
    result.end_heading_error_deg = heading_error;
    if (csv != NULL && tick % (CURRENT_CTRL_FREQ_HZ / 1000) == 0) {
      fprintf(csv, "%.4f,%.1f,%.1f,%.1f,%.1f,%.0f,%.0f,%.0f,%.0f,%.3f,%.3f,%.3f,%.3f\n",
              tick * CURRENT_CTRL_PERIOD_S, target_speed, speed_mm_s, target_omega, omega_dps,
              current_ctrl_get_left_target_mA(), s_plant.left_current_a * 1000.0f,
              current_ctrl_get_right_target_mA(), s_plant.right_current_a * 1000.0f,
              s_duty_left, s_duty_right, position_error, heading_error);
    }
  }
  control_stop();
  result.current_rms_error_mA = (float)sqrt(current_error_sum / current_error_count);
  return result;
}

/* ---------------------------------------------------------------------------
 * main
 * ------------------------------------------------------------------------- */

static int s_fail_count = 0;

static void check(bool ok, const char *name, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s: %s\n", name, message);
  }
}

/* ---------------------------------------------------------------------------
 * タイヤが滑る場面(--slip)
 * ------------------------------------------------------------------------- */

#define GRIP_NORMAL 14900.0f        /* 吸引なしで滑り出す加速度 [mm/s²](μ 1.52 × 9810) */
#define GRIP_SUCTION_5V 47000.0f    /* 吸引 5V のとき。押しつける力が (機体 60.1g + 吸引 130g) ÷ 60.1g ≒ 3.2 倍(吸引の力は仮) */
#define NO_PATCH (-1.0f)            /* 滑りやすい所はない */

/* 滑る場面 1 つ */
typedef struct {
  const char *name;
  int scenario_index;        /* s_scenarios の何番目の動きか(0 から) */
  float grip_mm_s2;          /* 滑り出す加速度 [mm/s²] */
  float patch_start_mm;      /* ほこりのある所の始まり(NO_PATCH ならない) */
  float patch_length_mm;     /* ほこりのある所の長さ */
  float patch_left_ratio;    /* そこでの、左のタイヤのグリップの倍率 */
  float patch_right_ratio;
  bool must_finish;          /* true: 最後まで走れないといけない。false: フェイルセーフで止まってもよい */
  bool must_finish_with_guard;  /* 空転の抑えを入れたとき(--spin-guard)。意味は同じ */
} slip_case_t;

static const slip_case_t s_slip_cases[] = {
  /* ふつうの床。滑らないはず */
  {"ふつうの床: 探索の直進", 0, GRIP_NORMAL, NO_PATCH, 0.0f, 1.0f, 1.0f, true, true},
  {"ふつうの床: 探索のスラローム", 1, GRIP_NORMAL, NO_PATCH, 0.0f, 1.0f, 1.0f, true, true},
  {"ふつうの床: その場 180°", 2, GRIP_NORMAL, NO_PATCH, 0.0f, 1.0f, 1.0f, true, true},
  {"ふつうの床: 大回り 90°", 4, GRIP_NORMAL, NO_PATCH, 0.0f, 1.0f, 1.0f, true, true},
  {"吸引 5V: 最短の直進", 3, GRIP_SUCTION_5V, NO_PATCH, 0.0f, 1.0f, 1.0f, true, true},
  {"吸引 5V: 吸引探索のスラローム", 5, GRIP_SUCTION_5V, NO_PATCH, 0.0f, 1.0f, 1.0f, true, true},
  /* 片輪だけほこりを踏む(グリップが 1/10)。もう片方のタイヤで立て直せるはず */
  {"片輪ほこり 30mm: 探索の加速中", 0, GRIP_NORMAL, 10.0f, 30.0f, 0.1f, 1.0f, true, true},
  {"片輪ほこり 30mm: スラロームの途中", 1, GRIP_NORMAL, 110.0f, 30.0f, 0.1f, 1.0f, true, true},
  {"片輪ほこり 90mm: 最短の加速中", 3, GRIP_SUCTION_5V, 100.0f, 90.0f, 0.1f, 1.0f, true, true},
  {"片輪ほこり 90mm: 最短の減速中", 3, GRIP_SUCTION_5V, 1950.0f, 90.0f, 0.1f, 1.0f, true, true},
  /* 両輪とも滑る。止まってもよいが、電流が増えすぎてはいけない */
  {"両輪ほこり 30mm: スラロームの途中", 1, GRIP_NORMAL, 110.0f, 30.0f, 0.1f, 0.1f, false, true},
  {"グリップ 1/4 の床: 探索のスラローム", 1, 3600.0f, NO_PATCH, 0.0f, 1.0f, 1.0f, false, true},
  {"グリップ 1/4 の床: 大回り 90°", 4, 3600.0f, NO_PATCH, 0.0f, 1.0f, 1.0f, false, true},
  {"グリップ 1/10 の床: その場 180°", 2, 1500.0f, NO_PATCH, 0.0f, 1.0f, 1.0f, false, false},
  {"吸引が弱い(1/4): 最短の直進", 3, 11400.0f, NO_PATCH, 0.0f, 1.0f, 1.0f, false, true},
  {"吸引が弱い(1/4): 吸引探索スラローム", 5, 11400.0f, NO_PATCH, 0.0f, 1.0f, 1.0f, false, true},
};
#define SLIP_CASE_COUNT ((int)(sizeof(s_slip_cases) / sizeof(s_slip_cases[0])))

/* 滑る場面を 1 つ走らせて、表の 1 行を出し、確かめる */
static void run_slip_case(const slip_case_t *slip_case, bool spin_guard, FILE *csv)
{
  bool must_finish = slip_case->must_finish;
  if (spin_guard) {
    must_finish = slip_case->must_finish_with_guard;
  }
  s_grip_mm_s2 = slip_case->grip_mm_s2;
  s_patch_start_mm = slip_case->patch_start_mm;
  s_patch_length_mm = slip_case->patch_length_mm;
  s_patch_left_ratio = slip_case->patch_left_ratio;
  s_patch_right_ratio = slip_case->patch_right_ratio;
  result_t r = run_scenario(&s_scenarios[slip_case->scenario_index], csv);

  const char *end_text = "最後まで走った";
  if (r.failsafe) {
    end_text = "フェイルセーフ";
  }
  printf("%8.0f %8.0f %8.0f %8.1f %8.2f %7.0f %6.2f  %s  %s\n", r.max_slip_mm_s, r.max_side_slip_mm_s, r.slide_ms,
         r.end_position_error_mm, r.end_heading_error_deg, r.max_current_mA, r.max_duty, end_text, slip_case->name);

  const char *name = slip_case->name;
  check(!r.tripped, name, "電流の守り(5.5A)で止まらない");
  check(r.max_current_mA < CURRENT_LIMIT_MA * 1.05f, name, "電流は、上限(3A)を 5% より大きく超えない");
  if (must_finish) {
    check(!r.failsafe, name, "フェイルセーフで止まらない");
    check(fabsf(r.end_heading_error_deg) < 1.0f, name, "止まったときの向きのずれは 1° より小さい");
    check(r.settle_wobble_dps < 20.0f, name, "止まったあと、ゆれ続けない(角速度 20deg/s より小さい)");
  }
  if (slip_case->must_finish && slip_case->patch_start_mm < 0.0f) {  /* 表の「ふつうの床」「吸引 5V」の場面 */
    check(r.slide_ms < 0.1f, name, "ふつうの床では滑らない");
  }
}

/* 滑る場面を全部走らせる */
static void run_slip_cases(bool spin_guard, const char *csv_prefix)
{
  control_set_spin_guard(spin_guard);
  if (spin_guard) {
    printf("空転の抑え: 入\n");
  } else {
    printf("空転の抑え: 切\n");
  }
  printf("タイヤが滑る場面(空転・横滑りは、床とのずれの速さ。滑った時間は、ずれが %.0fmm/s より大きい時間)\n", SLIDING_MM_S);
  printf("空転mm/s 横滑mm/s 滑ったms 位置ずmm 向ずれdeg 電流mA   duty\n");
  for (int i = 0; i < SLIP_CASE_COUNT; i++) {
    FILE *csv = NULL;
    if (csv_prefix != NULL) {
      char path[256];
      snprintf(path, sizeof(path), "%s_slip_%d.csv", csv_prefix, i + 1);
      csv = fopen(path, "w");
    }
    run_slip_case(&s_slip_cases[i], spin_guard, csv);
    if (csv != NULL) {
      fclose(csv);
    }
  }
}

/* 失敗の数を表示して、main の返り値(0 なら成功)を返す */
static int print_check_result(void)
{
  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗 %d 件\n", s_fail_count);
  return 1;
}

int main(int argc, char *argv[])
{
  const char *csv_prefix = NULL;
  bool quiet = false;
  bool slip = false;
  bool spin_guard = false;
  for (int i = 1; i < argc; i++) {
    if (strcmp(argv[i], "--csv") == 0 && i + 1 < argc) {
      csv_prefix = argv[i + 1];
      i = i + 1;
    } else if (strcmp(argv[i], "--inductance-uH") == 0 && i + 1 < argc) {
      s_inductance_h = strtof(argv[i + 1], NULL) * 1e-6f;
      i = i + 1;
    } else if (strcmp(argv[i], "--friction-scale") == 0 && i + 1 < argc) {
      s_friction_n = s_friction_n * strtof(argv[i + 1], NULL);
      i = i + 1;
    } else if (strcmp(argv[i], "--mass-scale") == 0 && i + 1 < argc) {
      s_mass_scale = strtof(argv[i + 1], NULL);
      i = i + 1;
    } else if (strcmp(argv[i], "--gyro-delay-ms") == 0 && i + 1 < argc) {
      s_gyro_delay_s = strtof(argv[i + 1], NULL) / 1000.0f;
      i = i + 1;
    } else if (strcmp(argv[i], "--no-noise") == 0) {
      s_noise = false;
    } else if (strcmp(argv[i], "--quiet") == 0) {
      quiet = true;
    } else if (strcmp(argv[i], "--slip") == 0) {
      slip = true;
    } else if (strcmp(argv[i], "--spin-guard") == 0) {
      spin_guard = true;
    }
  }

  const char *noise_text = "あり";
  if (!s_noise) {
    noise_text = "なし";
  }
  printf("制御のシミュレーション: L %.0fµH、摩擦 %.3fN、重さ・慣性 ×%.2f、ジャイロの遅れ %.2fms、ゆれ %s\n",
         s_inductance_h * 1e6f, s_friction_n, s_mass_scale, s_gyro_delay_s * 1000.0f, noise_text);
  printf("係数: SPEED_KP %.2f SPEED_KI %.1f OMEGA_KP %.2f ANGLE_KI %.1f\n", SPEED_KP, SPEED_KI, OMEGA_KP, ANGLE_KI);
  control_set_spin_guard(spin_guard);
  if (slip) {
    run_slip_cases(spin_guard, csv_prefix);
    return print_check_result();
  }
  printf("%-30s %8s %8s %8s %8s %8s %7s %6s %8s %7s\n", "動き", "速さずれ", "角速ずれ", "位置ずれ", "終り位置", "終り向き",
         "電流max", "duty", "電流rms", "止揺れ");
  printf("%-30s %8s %8s %8s %8s %8s %7s %6s %8s %7s\n", "", "mm/s", "deg/s", "mm", "mm", "deg", "mA", "", "mA", "deg/s");

  double score = 0.0;  /* くらべるための数(小さいほどよい。tools/sim_sweep.py が読む) */
  for (int i = 0; i < SCENARIO_COUNT; i++) {
    FILE *csv = NULL;
    if (csv_prefix != NULL) {
      char path[256];
      snprintf(path, sizeof(path), "%s_%d.csv", csv_prefix, i + 1);
      csv = fopen(path, "w");
    }
    result_t r = run_scenario(&s_scenarios[i], csv);
    if (csv != NULL) {
      fclose(csv);
    }
    if (!quiet) {
      const char *failsafe_text = "";
      if (r.failsafe) {
        failsafe_text = "  フェイルセーフ";
      }
      printf("%d. %-27s %8.1f %8.1f %8.2f %8.2f %8.2f %7.0f %6.2f %8.1f %7.1f%s\n", i + 1, s_scenarios[i].name,
             r.max_speed_error_mm_s, r.max_omega_error_dps, r.max_position_error_mm, r.end_position_error_mm,
             r.end_heading_error_deg, r.max_current_mA, r.max_duty, r.current_rms_error_mA, r.settle_wobble_dps,
             failsafe_text);
    }
    score = score + r.max_position_error_mm + fabsf(r.end_heading_error_deg) * 5.0 + r.settle_wobble_dps * 0.2
            + r.current_rms_error_mA * 0.05 + r.max_speed_error_mm_s * 0.02 + r.max_omega_error_dps * 0.02;
    if (r.failsafe) {
      score = score + 1000.0;
    }

    /* 確かめ(make で走らせる。大きく外れていないかだけを見る) */
    const char *name = s_scenarios[i].name;
    check(!r.failsafe, name, "フェイルセーフで止まらない");
    check(r.end_position_error_mm < 3.0f, name, "止まったときの位置のずれは 3mm より小さい");
    check(fabsf(r.end_heading_error_deg) < 1.0f, name, "止まったときの向きのずれは 1° より小さい");
    check(r.settle_wobble_dps < 20.0f, name, "止まったあと、ゆれ続けない(角速度 20deg/s より小さい)");
    check(r.max_duty < 0.95f, name, "duty が上限(0.95)に張り付かない");
  }
  printf("SCORE %.2f\n", score);
  return print_check_result();
}
