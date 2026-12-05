/*
 * current_ctrl.c
 * 電流の制御(20kHz)。MK4 で足したもの(2026-11-28。docs/control.md の 4 章「電流」)
 *
 * ■ 流れ(20kHz ごと。sys/scheduler.c の 20kHz の処理から current_ctrl_update() が呼ばれる)
 *   1. 測った電流が CURRENT_TRIP_MA を CURRENT_TRIP_TICKS 回(1ms)続けて超えたら、すぐ止める(守り)
 *   2. 電流で回すとき: 1 つのタイヤごとに
 *        かけたい電圧 = R × 目標の電流(巻線の抵抗の分)
 *                     + Ke × モーターの角速度(逆起電力の分。タイヤの速さから求める)
 *                     + PI(目標の電流 − 測った電流)(ずれを直す分)
 *      電圧で回すとき: 決めた電圧
 *   3. duty = かけたい電圧 ÷ 電池の電圧(電池の電圧が下がっても、同じ電圧になる)。−DUTY_MAX〜DUTY_MAX に収める
 *   4. duty を TIM1 に書く(drv/motor.c)
 *
 * ■ 積分(I の項)
 * 巻線は温まると抵抗が増える(60°C 上がると約 1.23 倍)ので、R だけでは電流が足りなくなる。そのずれを積分で埋める。
 * duty が上限に張り付いているあいだは積分を増やさない(張り付きから戻るときに行きすぎないため)。
 *
 * ■ 電流の上限を下げる見張り(MK4。docs/control.md の 4 章。値は config/robot_params.h、どれも仮)
 *   - 電池の電流: 電池から出る電流 ≒ 左の duty × 左の電流 + 右の duty × 右の電流 + ファンの電流。
 *     これが BATTERY_CURRENT_LIMIT_MA を超えたら、左右の電流の上限を同じ割合で下げる(s_battery_scale)。
 *     超えなくなったら、少しずつ戻す
 *   - モーターの温度(I²t): 電流の 2 乗を MOTOR_HEAT_TAU_S で平均し、その平方根が MOTOR_HEAT_LIMIT_MA を超えたら、
 *     そのモーターの上限を 3A(CURRENT_LIMIT_MA)に下げる。MOTOR_HEAT_RELEASE_MA まで下がったら戻す
 *     (平方根を使わず、2 乗のまま比べる)
 *   - 回生: 電池の電圧が REGEN_LIMIT_V を超えたら、ブレーキ(タイヤの回る向きと逆の電流)を REGEN_BRAKE_LIMIT_MA までにする
 *     (減速で電池へ戻る電流で、電池の電圧が MP6551・DC-DC の上限 14V に近づかないように)
 *
 * ■ 係数(CURRENT_KP・CURRENT_KI)
 * インダクタンスがまだ測れていない(docs/control.md の 5 章)ので、控えめの仮の値。モード4 の電流のステップの応答で決める。
 *
 * ■ 割り込み
 * current_ctrl_set_*() は 4kHz の処理(ctrl/control.c)やメインの処理から呼ぶ。20kHz の処理はこれより優先度が高く、
 * 途中で割り込むことがある。左右の目標を書いているあいだに割り込まれても、片方が 50µs 古いだけなので困らない。
 * 動かし方(s_mode)は、値を全部書いてから最後に変える。
 *
 * ■ 止めたままにする印(2026-11-29 のコードの見直しで直した)
 *   - s_tripped: 電流の守り(5.5A)で止めた。current_ctrl_stop() では消えない
 *   - s_locked: フェイルセーフで止めた(sys/failsafe.c が current_ctrl_lock() を呼ぶ)
 * どちらかが立っているあいだは、current_ctrl_set_*() を呼んでもモーターは回らない。20kHz の処理も、毎回 OFF にする。
 * 消すのは current_ctrl_unlock() だけ(フェイルセーフを解除したとき。sys/failsafe.c の failsafe_clear())。
 * 前は current_ctrl_stop() で守りの印が消えたので、メインの処理から電圧をかけ続けるテスト(モード4・6)が、
 * 守りやフェイルセーフで止めた直後にまた回してしまっていた。
 */
#include "ctrl/current_ctrl.h"

#include "config/robot_params.h"
#include "drv/current.h"
#include "drv/fan.h"
#include "drv/motor.h"

#define PI_VALUE 3.14159265f
#ifndef CURRENT_KP  /* PC のシミュレーション(test/sim_control.c)が -D で値を替えて試せるように */
#define CURRENT_KP 0.0004f       /* 比例: 電流のずれ 1mA あたりの電圧 [V/mA](0.4 V/A。仮) */
#endif
#ifndef CURRENT_KI  /* PC のシミュレーション(test/sim_control.c)が -D で値を替えて試せるように */
#define CURRENT_KI 2.0f          /* 積分: ずれ 1mA が 1 秒続いたときの電圧 [V/(mA・s)](2000 V/(A・s)。仮) */
#endif
#define INTEGRAL_LIMIT_V 2.0f    /* 積分の分の電圧の上限 [V] */
#define DUTY_MAX 0.95f           /* duty の上限(drv/motor.c と同じ) */
#define BATTERY_MIN_V 5.0f       /* 電池の電圧がこれより低く読めたら回さない(まだ測れていない、など) */
#define BATTERY_FILTER_RATIO 0.05f     /* 電池の電流の見積もりのゆれを減らす割合(1 回で 5%。約 1ms) */
#define BATTERY_SCALE_MIN 0.2f         /* 電池の見張りで下げる割合の下限 */
#define BATTERY_SCALE_RECOVER 0.0005f  /* 超えなくなったら、1 回にこれだけ戻す(0.1 秒で 0 → 1) */
#define HEAT_RATIO (CURRENT_CTRL_PERIOD_S / MOTOR_HEAT_TAU_S)  /* 温まり方の平均で、1 回に新しい値に近づける割合 */

/* タイヤの速さ [mm/s] をモーターの軸の角速度 [rad/s] にする倍率(÷ タイヤの半径 [mm] × ギア比) */
#define WHEEL_MM_S_TO_MOTOR_RAD_S (GEAR_RATIO / (TIRE_DIAMETER_MM / 2.0f))

/* 1 つのタイヤの状態 */
typedef struct {
  float target_mA;      /* 目標の電流 */
  float voltage_v;      /* 電圧で回すときの電圧 */
  float wheel_mm_s;     /* タイヤの速さ */
  float integral_v;     /* 積分の分の電圧 */
  float duty;           /* 最後に出した duty */
  int over_ticks;       /* 電流が CURRENT_TRIP_MA を続けて超えた回数 */
  float heat_mA2;       /* 電流の 2 乗の平均 [mA²](温まり方の見張り) */
  bool heat_limited;    /* 温まりすぎて、上限を 3A に下げているか */
} wheel_state_t;

/* 割り込みの中で書き換える(volatile の理由は sys/scheduler.c の先頭のコメント) */
static volatile wheel_state_t s_left;
static volatile wheel_state_t s_right;
static volatile current_ctrl_mode_t s_mode = CURRENT_CTRL_OFF;
static volatile float s_limit_mA = CURRENT_LIMIT_MA;
static volatile bool s_tripped = false;   /* 守り(5.5A)で止めたら true(current_ctrl_unlock() で戻る) */
static volatile bool s_locked = false;    /* フェイルセーフで止めたら true(current_ctrl_unlock() で戻る) */
static volatile float s_battery_mA = 0.0f;     /* 電池から出る電流の見積もり [mA] */
static volatile float s_battery_scale = 1.0f;  /* 電池の見張りで、電流の上限にかける割合(1 なら下げていない) */
static volatile float s_battery_v = 12.0f;     /* この回の電池の電圧(回生の見張り用) */

/* value を −limit〜limit に収める */
static float clamp(float value, float limit)
{
  if (value > limit) {
    return limit;
  }
  if (value < -limit) {
    return -limit;
  }
  return value;
}

/* 1 つのタイヤの電流の目標を、上限(電池・温度の見張りで下げたもの)と回生の見張りで抑える */
static float limited_target_mA(volatile wheel_state_t *wheel)
{
  float limit_mA = s_limit_mA * s_battery_scale;
  if (wheel->heat_limited && limit_mA > CURRENT_LIMIT_MA) {
    limit_mA = CURRENT_LIMIT_MA;
  }
  float target_mA = clamp(wheel->target_mA, limit_mA);
  /* 回生: 電池の電圧が高いときは、タイヤの回る向きと逆の電流(ブレーキ)を小さくする */
  bool braking = target_mA * wheel->wheel_mm_s < 0.0f;
  if (s_battery_v > REGEN_LIMIT_V && braking) {
    target_mA = clamp(target_mA, REGEN_BRAKE_LIMIT_MA);
  }
  return target_mA;
}

/* 1 つのタイヤの、電流で回すときのかけたい電圧 [V] を決める(積分も進める) */
static float current_mode_voltage(volatile wheel_state_t *wheel, float measured_mA, float battery_v)
{
  float target_mA = limited_target_mA(wheel);
  float error_mA = target_mA - measured_mA;
  float motor_rad_s = wheel->wheel_mm_s * WHEEL_MM_S_TO_MOTOR_RAD_S;
  float feedforward_v = MOTOR_RESISTANCE_OHM * target_mA / 1000.0f + MOTOR_KE_V_PER_RAD_S * motor_rad_s;
  float voltage_v = feedforward_v + error_mA * CURRENT_KP + wheel->integral_v;

  /* duty が上限に張り付いていなければ、積分を進める */
  float max_v = battery_v * DUTY_MAX;
  if (voltage_v < max_v && voltage_v > -max_v) {
    wheel->integral_v = clamp(wheel->integral_v + error_mA * CURRENT_KI * CURRENT_CTRL_PERIOD_S, INTEGRAL_LIMIT_V);
  }
  return voltage_v;
}

/* 1 つのタイヤの duty を決める */
static float wheel_duty(volatile wheel_state_t *wheel, float measured_mA, float battery_v)
{
  float voltage_v = 0.0f;
  if (s_mode == CURRENT_CTRL_CURRENT) {
    voltage_v = current_mode_voltage(wheel, measured_mA, battery_v);
  } else if (s_mode == CURRENT_CTRL_VOLTAGE) {
    voltage_v = wheel->voltage_v;
  }
  float duty = clamp(voltage_v / battery_v, DUTY_MAX);
  wheel->duty = duty;
  return duty;
}

/* 測った電流が大きすぎる状態が続いたら true(1 つのタイヤ) */
static bool check_trip(volatile wheel_state_t *wheel, float measured_mA)
{
  if (measured_mA > CURRENT_TRIP_MA || measured_mA < -CURRENT_TRIP_MA) {
    wheel->over_ticks = wheel->over_ticks + 1;
  } else {
    wheel->over_ticks = 0;
  }
  if (wheel->over_ticks >= CURRENT_TRIP_TICKS) {
    return true;
  }
  return false;
}

/* 1 つのモーターの温まり方(電流の 2 乗の平均)を進め、上限を 3A に下げるか決める */
static void update_heat(volatile wheel_state_t *wheel, float measured_mA)
{
  wheel->heat_mA2 = wheel->heat_mA2 + (measured_mA * measured_mA - wheel->heat_mA2) * HEAT_RATIO;
  if (wheel->heat_mA2 > MOTOR_HEAT_LIMIT_MA * MOTOR_HEAT_LIMIT_MA) {
    wheel->heat_limited = true;
  } else if (wheel->heat_mA2 < MOTOR_HEAT_RELEASE_MA * MOTOR_HEAT_RELEASE_MA) {
    wheel->heat_limited = false;
  }
}

/* 電池から出る電流を見積もり、上限を超えていれば電流の上限を下げる割合(s_battery_scale)を小さくする。
 * duty は前の回に出したもの(その duty のあいだに流れた電流をいま測った) */
static void update_battery_limit(float left_mA, float right_mA)
{
  float now_mA = s_left.duty * left_mA + s_right.duty * right_mA + fan_get_current_mA();
  s_battery_mA = s_battery_mA + (now_mA - s_battery_mA) * BATTERY_FILTER_RATIO;
  if (s_battery_mA > BATTERY_CURRENT_LIMIT_MA) {
    float scale = s_battery_scale * BATTERY_CURRENT_LIMIT_MA / s_battery_mA;
    if (scale < BATTERY_SCALE_MIN) {
      scale = BATTERY_SCALE_MIN;
    }
    s_battery_scale = scale;
  } else if (s_battery_scale < 1.0f) {
    float scale = s_battery_scale + BATTERY_SCALE_RECOVER;
    if (scale > 1.0f) {
      scale = 1.0f;
    }
    s_battery_scale = scale;
  }
}

/* duty を 0 にして、MP6551 をスリープにする */
static void output_off(void)
{
  motor_stop();
  motor_enable(false);
  s_left.duty = 0.0f;
  s_right.duty = 0.0f;
}

/* 20kHz の処理から呼ぶ(割り込みの中。電流を読んだあと) */
void current_ctrl_update(void)
{
  float left_mA = current_get_left_mA();
  float right_mA = current_get_right_mA();
  bool left_trip = check_trip(&s_left, left_mA);
  bool right_trip = check_trip(&s_right, right_mA);
  if (left_trip || right_trip) {
    s_tripped = true;
  }
  if (s_tripped || s_locked) {
    s_mode = CURRENT_CTRL_OFF;  /* 止めたままにする(先頭のコメントの「止めたままにする印」) */
  }

  update_heat(&s_left, left_mA);
  update_heat(&s_right, right_mA);
  update_battery_limit(left_mA, right_mA);

  float battery_v = current_get_battery_v();
  s_battery_v = battery_v;
  if (s_mode == CURRENT_CTRL_OFF || battery_v < BATTERY_MIN_V) {
    output_off();
    return;
  }
  float left_duty = wheel_duty(&s_left, left_mA, battery_v);
  float right_duty = wheel_duty(&s_right, right_mA, battery_v);
  motor_set_duty(left_duty, right_duty);
}

/* 積分を 0 にする */
static void reset_integral(void)
{
  s_left.integral_v = 0.0f;
  s_right.integral_v = 0.0f;
}

/* 守り・フェイルセーフで止めたままにしているとき true(先頭のコメントの「止めたままにする印」) */
static bool is_held_off(void)
{
  if (s_tripped || s_locked) {
    return true;
  }
  return false;
}

/* 左右の電流の目標 [mA] を決めて、電流で回す(+ が機体の前に進む向き)。
 * 止めたままにしているときは、目標だけ覚えて回さない */
void current_ctrl_set_target_mA(float left_mA, float right_mA)
{
  s_left.target_mA = left_mA;
  s_right.target_mA = right_mA;
  if (s_mode != CURRENT_CTRL_CURRENT && !is_held_off()) {
    reset_integral();
    /* 先に s_mode を変えてから MP6551 を起こす。逆の順だと、そのあいだに 20kHz の処理が入ったとき
     * 「OFF なのでスリープにする」をしてしまい、s_mode は CURRENT なのに MP6551 は寝たままになる */
    s_mode = CURRENT_CTRL_CURRENT;
    motor_enable(true);
  }
}

/* 左右にかける電圧 [V] を決めて、電圧で回す(電流の制御はしない。守りは効く) */
void current_ctrl_set_voltage(float left_v, float right_v)
{
  s_left.voltage_v = left_v;
  s_right.voltage_v = right_v;
  if (s_mode != CURRENT_CTRL_VOLTAGE && !is_held_off()) {
    s_mode = CURRENT_CTRL_VOLTAGE;  /* 先に s_mode を変える(current_ctrl_set_target_mA と同じわけ) */
    motor_enable(true);
  }
}

/* 止める(duty 0、MP6551 はスリープ)。守りで止めた印は消さない(消すのは current_ctrl_unlock()) */
void current_ctrl_stop(void)
{
  s_mode = CURRENT_CTRL_OFF;
  s_left.target_mA = 0.0f;
  s_right.target_mA = 0.0f;
  s_left.voltage_v = 0.0f;
  s_right.voltage_v = 0.0f;
  reset_integral();
  output_off();
}

/* 止めて、current_ctrl_unlock() までは回さないようにする(フェイルセーフで止めたとき。sys/failsafe.c) */
void current_ctrl_lock(void)
{
  s_locked = true;
  current_ctrl_stop();
}

/* 止めたままにする印(守り・フェイルセーフ)を消す。また回せるようになる(フェイルセーフを解除したとき) */
void current_ctrl_unlock(void)
{
  s_tripped = false;
  s_locked = false;
}

/* 電流の目標の上限 [mA] を決める(CURRENT_LIMIT_MAX_MA より大きくはしない) */
void current_ctrl_set_limit_mA(float limit_mA)
{
  if (limit_mA > CURRENT_LIMIT_MAX_MA) {
    limit_mA = CURRENT_LIMIT_MAX_MA;
  }
  if (limit_mA < 0.0f) {
    limit_mA = 0.0f;
  }
  s_limit_mA = limit_mA;
}

current_ctrl_mode_t current_ctrl_get_mode(void)
{
  return s_mode;
}

/* 守り(電流が大きすぎた)で止めたら true */
bool current_ctrl_is_tripped(void)
{
  return s_tripped;
}

float current_ctrl_get_left_target_mA(void)
{
  return s_left.target_mA;
}

float current_ctrl_get_right_target_mA(void)
{
  return s_right.target_mA;
}

float current_ctrl_get_left_duty(void)
{
  return s_left.duty;
}

float current_ctrl_get_right_duty(void)
{
  return s_right.duty;
}

/* 左右のタイヤの速さ [mm/s] を入れる(4kHz の処理から) */
void current_ctrl_set_wheel_speed(float left_mm_s, float right_mm_s)
{
  s_left.wheel_mm_s = left_mm_s;
  s_right.wheel_mm_s = right_mm_s;
}

/* 電池から出る電流の見積もり [mA](ログ・動作確認用) */
float current_ctrl_get_battery_mA(void)
{
  return s_battery_mA;
}

/* 電池の見張りで、電流の上限を下げているか */
bool current_ctrl_is_battery_limited(void)
{
  if (s_battery_scale < 0.999f) {
    return true;
  }
  return false;
}

/* 温度の見張りで、どちらかのモーターの上限を 3A に下げているか */
bool current_ctrl_is_heat_limited(void)
{
  if (s_left.heat_limited || s_right.heat_limited) {
    return true;
  }
  return false;
}
