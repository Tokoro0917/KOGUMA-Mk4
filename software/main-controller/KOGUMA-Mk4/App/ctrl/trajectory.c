/*
 * trajectory.c
 * 目標の速さ・角速度を作る（台形加減速）
 * ToraNeko.Mk3 の App/ctrl/trajectory.c から。クラシックの探索の速さに合わせてコメントを直した（2026-11-28。
 * motor_accel_limit_mm_s2() は MK4 の電流の制御に合わせて別に直す）
 *
 * ■ 台形加減速
 * 速さを時間で書くと、台形の形になる動き方。
 *   1. 決めた加速度で、最高速まで速くする
 *   2. 最高速のまま進む
 *   3. 残りの量がちょうど止まれる（終わりの速さになれる）量になったら、同じ大きさの加速度で遅くする
 * 量が少なくて最高速まで届かないときは、2 がなく、三角形になる。
 * 直進（距離 [mm]・速さ [mm/s]）でも、その場旋回・スラローム（角度 [deg]・角速度 [deg/s]）でも、計算は同じなので、
 * 中では「量」「速さ」「加速度」とだけ呼んで、同じ計算を使う。
 * スラロームは、前に進む速さを一定（s_forward_speed_mm_s）にしたまま、角速度を台形にする。
 *
 * ■ 直進の加速度は速さで変わる（2026-11-11）
 * 直進で速くするときの加速度は、決めた加速度と「モーターが出せる加速度」の小さいほうにする
 * （trajectory_straight_accel_mm_s2()。式と値は config/ctrl_gains.h の ACCEL_LIMIT_VOLTAGE_V の説明）。
 * 速く走っているほど、モーターが出せる加速度は小さくなる。今の加速度（6000mm/s² くらい）では、決めた加速度のまま変わらない。
 * 遅くするとき（減速）は、決めた加速度のまま。その場旋回・スラロームの角加速度も、決めた値のまま。
 * 最短走行は、直進の終わりの速さを決めるときに、同じ考え方で「上げられる速さ」を出す（trajectory_reachable_speed_mm_s()）。
 *
 * ■ 減速の始めどき
 * 速さ v から終わりの速さ v_end まで、加速度 a で遅くするのに要る量は (v² − v_end²) ÷ (2a)。
 * 残りの量がこれ以下になったら減速する。減速中は、残りの量 r から速さを
 * v = √(v_end² + 2a × r) で決める（ちょうど残りの量で v_end になる速さ）。
 * 0.25ms ごとに少しずつ減らすより、ぴったり終わりの位置で止まれる。
 *
 * ■ 動きと動きのあいだに進んだ距離
 * 探索では、区画の入口に着いて動きが終わってから、次の動きを頼まれるまでに、壁の記録と行き先の計算で
 * 30〜40ms かかる（ToraNeko）。そのあいだも機体は終わりの速さ（探索の 500mm/s）で進み続けるので、15〜20mm ほど進んでしまう
 * （ToraNeko は 300mm/s で 10mm ほど。2026-10-24 の探索のログで、曲がり始めが毎回 10〜13mm 遅れ、壁に当たりかけて気づいた）。
 * そこで、動いていないあいだに進んだ距離（s_overrun_mm）も数えておき、次の直進の距離からその分を引く。
 *
 * ■ 旋回の向き・後ろへ進む直進
 * 右回り（角度がマイナス）のときは、中では + の量として計算し、取り出すときに - をかける。
 * 後ろへ進む直進（trajectory_start_straight_back()。2026-11-10）も同じで、中では + の量として計算し、
 * 速さ・加速度・距離を取り出すときに - をかける（s_direction が -1）。
 *
 * ■ 割り込み
 * trajectory_update() は制御周期の割り込み（ctrl/control.c）から呼ぶ。
 * trajectory_start_*()・trajectory_add_distance() はメインの処理から呼ぶ。値を書いているあいだも、割り込みは
 * trajectory_get_speed_mm_s() などで、動きの種類・向き・速さを組み合わせて読む。なので、書いているあいだは
 * 割り込みを止める（drv/irq.h）。止めないと、たとえばスラロームを始めるときに「種類はスラローム、速さは前の直進の
 * 速さ」の組み合わせを 1 周期だけ読み、1000deg/s で左に回せという目標になってしまう（ToraNeko の 2026-12-02 の直しから）。
 */
#include "ctrl/trajectory.h"

#include <math.h>

#include "config/ctrl_gains.h"
#include "config/robot_params.h"
#include "drv/irq.h"

#define MIN_DISTANCE_MM 0.01f  /* 直進の距離のいちばん小さい値 [mm]（あいだに進んだ分を引いて 0 以下になったとき） */
#define DECEL_SHORT_RATIO 1.2f  /* 要る減速度が、決めた加速度のこれだけ倍を超えたら「止まりきれない」とする(ふつうの減速の終わりの丸めは数 % なので、それより大きく) */
#define DECEL_SHORT_MIN_STEPS 10.0f /* 止まりきれるかを見るのは、速さが「1 周期で落とす量」のこれだけ倍より大きいあいだだけ。
                                       減速の終わりの数周期は、速さが小さいので丸めで落とす量が大きく見え、止まりきれないと
                                       まちがえる(ターンの角度の終わり方が変わる。test_turn。2026-11-29) */
#define DECEL_SHORT_MAX_RATIO 3.0f  /* 止まりきれないときの減速度の上限(決めた加速度のこれだけ倍)。残りがほとんど 0 のとき(距離を
                                       MIN_DISTANCE_MM まで縮めたときなど)に、減速度が何百万 mm/s² にもなって、電流の先回りの分と
                                       ログが極端な値になるのを防ぐ。上限で止まりきれなければ、着いたときに終わりの速さにそろえる(2026-11-29) */
#define REACH_STEP_MM   1.0f   /* 上げられる速さを出すときに、1 回に進める距離 [mm]（trajectory_reachable_speed_mm_s()） */

/* 割り込みの中で書き換える（volatile の理由は sys/scheduler.c の先頭のコメント） */
static volatile bool s_running = false;    /* 動きの途中か */
static volatile trajectory_kind_t s_kind = TRAJECTORY_STRAIGHT;  /* 今の動きの種類 */
static volatile float s_forward_speed_mm_s = 0.0f;  /* スラロームのあいだの、前に進む速さ（一定） */
static volatile float s_direction = 1.0f;  /* 旋回の向き（左回り 1、右回り -1）。直進は前へ 1、後ろへ -1 */
static volatile float s_speed = 0.0f;      /* 今の目標の速さ（直進は mm/s、旋回は deg/s。いつも + ） */
static volatile float s_accel = 0.0f;      /* 今の目標の加速度（加速中 +、減速中 -、それ以外 0） */
static volatile float s_amount = 0.0f;     /* この動きで進んだ量（直進は mm、旋回は deg。いつも + ） */
static volatile float s_overrun_mm = 0.0f; /* 動きが終わってから、次の動きを始めるまでに進んだ距離 [mm] */
static volatile float s_short_decel = 0.0f;   /* 止まりきれないときの減速度(+。0 なら決めた加速度で減速する。update_speed()) */

/* 動きの決まり（trajectory_start_*() で決める） */
static volatile float s_goal_amount = 0.0f;
static volatile float s_max_speed = 0.0f;
static volatile float s_end_speed = 0.0f;
static volatile float s_accel_limit = 0.0f;

/* 止まっている状態にする（速さ 0、動いていない） */
void trajectory_reset(void)
{
  s_running = false;
  s_kind = TRAJECTORY_STRAIGHT;
  s_direction = 1.0f;
  s_forward_speed_mm_s = 0.0f;
  s_speed = 0.0f;
  s_accel = 0.0f;
  s_amount = 0.0f;
  s_short_decel = 0.0f;
  s_overrun_mm = 0.0f;
}

/* まっすぐ distance_mm 進む動きを始める。今の目標の速さから始め、最高速 max_speed_mm_s まで
 * accel_mm_s2 で速くし、終わりに end_speed_mm_s になるように遅くする */
void trajectory_start_straight(float distance_mm, float max_speed_mm_s, float end_speed_mm_s, float accel_mm_s2)
{
  irq_disable();      /* 書いているあいだは、割り込みを止める（先頭のコメントの「割り込み」） */
  s_running = false;
  s_speed = trajectory_get_speed_mm_s();  /* 今の、前に進む目標の速さから始める（その場旋回のあとは 0、スラロームのあとはその速さ） */
  s_kind = TRAJECTORY_STRAIGHT;
  /* 前の動きが終わってから進んでしまった分を引く。引きすぎて 0 以下になったら、すぐに終わるように少しだけにする */
  distance_mm = distance_mm - s_overrun_mm;
  s_overrun_mm = 0.0f;
  if (distance_mm < MIN_DISTANCE_MM) {
    distance_mm = MIN_DISTANCE_MM;
  }
  s_direction = 1.0f;
  s_goal_amount = distance_mm;
  s_max_speed = max_speed_mm_s;
  s_end_speed = end_speed_mm_s;
  s_accel_limit = accel_mm_s2;
  s_amount = 0.0f;
  s_short_decel = 0.0f;
  s_running = true;
  irq_enable();
}

/* まっすぐ後ろへ distance_mm 下がる動きを始める（止まっているところから呼ぶ）。最高速 max_speed_mm_s まで accel_mm_s2 で
 * 速くし、終わりに止まる。中身は前へ進む直進と同じで、速さ・加速度・距離を取り出すときに - が付く（先頭のコメント） */
void trajectory_start_straight_back(float distance_mm, float max_speed_mm_s, float accel_mm_s2)
{
  irq_disable();      /* 書いているあいだは、割り込みを止める（先頭のコメントの「割り込み」） */
  s_running = false;
  s_kind = TRAJECTORY_STRAIGHT;
  s_overrun_mm = 0.0f;  /* 止まっているところから始めるので、進んでしまった分はない */
  if (distance_mm < MIN_DISTANCE_MM) {
    distance_mm = MIN_DISTANCE_MM;
  }
  s_direction = -1.0f;
  s_speed = 0.0f;
  s_goal_amount = distance_mm;
  s_max_speed = max_speed_mm_s;
  s_end_speed = 0.0f;
  s_accel_limit = accel_mm_s2;
  s_amount = 0.0f;
  s_short_decel = 0.0f;
  s_running = true;
  irq_enable();
}

/* その場で angle_deg 回る動きを始める（左回りが +）。止まったところから始め、最高の角速度 max_omega_deg_s まで
 * alpha_deg_s2 で速くし、終わりに止まる */
void trajectory_start_pivot(float angle_deg, float max_omega_deg_s, float alpha_deg_s2)
{
  irq_disable();      /* 書いているあいだは、割り込みを止める（先頭のコメントの「割り込み」） */
  s_running = false;
  s_kind = TRAJECTORY_PIVOT;
  s_forward_speed_mm_s = 0.0f;
  s_overrun_mm = 0.0f;  /* その場旋回は止まったところから始めるので、進んだ分はない */
  if (angle_deg >= 0.0f) {
    s_direction = 1.0f;
    s_goal_amount = angle_deg;
  } else {
    s_direction = -1.0f;
    s_goal_amount = -angle_deg;
  }
  s_speed = 0.0f;
  s_max_speed = max_omega_deg_s;
  s_end_speed = 0.0f;
  s_accel_limit = alpha_deg_s2;
  s_amount = 0.0f;
  s_short_decel = 0.0f;
  s_running = true;
  irq_enable();
}

/* 前に進む速さ speed_mm_s のまま、angle_deg 曲がる動きを始める（左回りが +）。角速度は 0 から始め、
 * 最高の角速度 max_omega_deg_s まで alpha_deg_s2 で速くし、曲がり終わりに 0 に戻す。曲がり終わったあとも、
 * 前に進む速さはそのまま（次の直進は、この速さから始まる） */
void trajectory_start_slalom(float angle_deg, float speed_mm_s, float max_omega_deg_s, float alpha_deg_s2)
{
  irq_disable();      /* 書いているあいだは、割り込みを止める（先頭のコメントの「割り込み」） */
  s_running = false;
  s_kind = TRAJECTORY_SLALOM;
  s_forward_speed_mm_s = speed_mm_s;
  s_overrun_mm = 0.0f;  /* スラロームの前は前距離の直進なので、あいだに進んだ分は、その直進で引いてある */
  if (angle_deg >= 0.0f) {
    s_direction = 1.0f;
    s_goal_amount = angle_deg;
  } else {
    s_direction = -1.0f;
    s_goal_amount = -angle_deg;
  }
  s_speed = 0.0f;
  s_max_speed = max_omega_deg_s;
  s_end_speed = 0.0f;
  s_accel_limit = alpha_deg_s2;
  s_amount = 0.0f;
  s_short_decel = 0.0f;
  s_running = true;
  irq_enable();
}

/* 速さ speed から終わりの速さまで遅くするのに要る量 */
static float braking_amount(float speed)
{
  float end = s_end_speed;
  if (speed <= end) {
    return 0.0f;
  }
  return (speed * speed - end * end) / (2.0f * s_accel_limit);
}

/* 速さ speed_mm_s のときに、モーターが出せる直進の加速度 [mm/s²](config/ctrl_gains.h の「直進の加速度の上限」の説明)。
 * MK4 は電流で回すので、流せる電流から求める(ToraNeko は電圧から求めていた)。
 *   1. 速く回るほど逆起電力(Ke × モーターの角速度)が大きくなり、残りの電圧で流せる電流が減る
 *   2. 流せる電流は、電流の上限(CURRENT_LIMIT_MA)より大きくしない
 *   3. その ACCEL_LIMIT_RATIO の割合から摩擦の分を引いた電流で出せる加速度
 * 加速に回せる電流が残っていなければ 0 */
static float motor_accel_limit_mm_s2(float speed_mm_s)
{
  float motor_rad_s = speed_mm_s * GEAR_RATIO / (TIRE_DIAMETER_MM / 2.0f);
  float voltage_v = ACCEL_LIMIT_BATTERY_V * 0.95f - MOTOR_KE_V_PER_RAD_S * motor_rad_s;
  float current_mA = voltage_v / MOTOR_RESISTANCE_OHM * 1000.0f;
  if (current_mA > CURRENT_LIMIT_MA) {
    current_mA = CURRENT_LIMIT_MA;
  }
  float accel_current_mA = current_mA * ACCEL_LIMIT_RATIO - FF_FRICTION_MA - FF_SUCTION_FRICTION_MA;
  if (accel_current_mA <= 0.0f) {
    return 0.0f;
  }
  return accel_current_mA / FF_ACCEL_MA_PER_MM_S2;
}

/* 速さ speed_mm_s のときに、直進で速くする加速度 [mm/s²]。決めた加速度 accel_mm_s2 と、モーターが出せる加速度の小さいほう */
float trajectory_straight_accel_mm_s2(float speed_mm_s, float accel_mm_s2)
{
  float motor_mm_s2 = motor_accel_limit_mm_s2(speed_mm_s);
  if (motor_mm_s2 < accel_mm_s2) {
    return motor_mm_s2;
  }
  return accel_mm_s2;
}

/* 速さ start_mm_s から、決めた加速度 accel_mm_s2 で distance_mm の直進をしたときに、上げられる速さ [mm/s]
 * （max_speed_mm_s で頭打ち）。速いところで加速度が小さくなる分も入れる（sys/shortest.c が、直進の終わりの速さを決めるのに使う）。
 *   1. 加速度が変わらないとしたときの速さ √(start² + 2 × 加速度 × 距離) を出す。そこまでモーターの上限が効かなければ、それが答え
 *      （モーターの上限は速いほど小さいので、いちばん速いところで効かなければ、途中でも効かない。今の加速度では、いつもここで終わる）
 *   2. 効くなら、REACH_STEP_MM ずつ進めて足していく。1 回ぶんの終わりの速さのときの（小さいほうの）加速度を使うので、
 *      本当より少し遅めに出る（実際の走りが、頼んだ終わりの速さに届かないことがないように） */
float trajectory_reachable_speed_mm_s(float start_mm_s, float distance_mm, float accel_mm_s2, float max_speed_mm_s)
{
  /* 1. 加速度が変わらないとき */
  float constant_mm_s = sqrtf(start_mm_s * start_mm_s + 2.0f * accel_mm_s2 * distance_mm);
  if (constant_mm_s > max_speed_mm_s) {
    constant_mm_s = max_speed_mm_s;
  }
  if (motor_accel_limit_mm_s2(constant_mm_s) >= accel_mm_s2) {
    return constant_mm_s;
  }

  /* 2. 少しずつ進めて足していく（速さは 2 乗で持つ。1 回で「速さの 2 乗」が 2 × 加速度 × 距離 だけ増える） */
  float speed_mm2_s2 = start_mm_s * start_mm_s;
  float moved_mm = 0.0f;
  while (moved_mm < distance_mm) {
    float step_mm = REACH_STEP_MM;
    if (distance_mm - moved_mm < step_mm) {
      step_mm = distance_mm - moved_mm;
    }
    float speed_mm_s = sqrtf(speed_mm2_s2);
    float first_try_mm2_s2 = speed_mm2_s2 + 2.0f * trajectory_straight_accel_mm_s2(speed_mm_s, accel_mm_s2) * step_mm;
    float end_accel_mm_s2 = trajectory_straight_accel_mm_s2(sqrtf(first_try_mm2_s2), accel_mm_s2);
    speed_mm2_s2 = speed_mm2_s2 + 2.0f * end_accel_mm_s2 * step_mm;
    moved_mm = moved_mm + step_mm;
    if (speed_mm2_s2 >= max_speed_mm_s * max_speed_mm_s) {
      return max_speed_mm_s;
    }
  }
  return sqrtf(speed_mm2_s2);
}

/* 残りの量 remaining で、今の速さから終わりの速さにちょうど下げるのに要る減速度(+ の数)。
 * 速さ² の差 ÷ (2 × 残り)。残りが 0 以下のときは、決めた加速度にする(0 で割らないため) */
static float needed_decel(float remaining)
{
  if (remaining <= 0.0f) {
    return s_accel_limit;
  }
  float end = s_end_speed;
  return (s_speed * s_speed - end * end) / (2.0f * remaining);
}

/* 今の動きで、1 周期のあいだに速くする加速度。直進は速さで変わる（先頭のコメント）。旋回・スラロームは決めた値のまま */
static float accel_now(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return trajectory_straight_accel_mm_s2(s_speed, s_accel_limit);
  }
  return s_accel_limit;
}

/* 目標の速さを 1 周期ぶん進める（加速・そのまま・減速のどれかにする） */
static void update_speed(void)
{
  float remaining = s_goal_amount - s_amount;
  float accel = accel_now();             /* 速くするときの加速度 */
  float step = accel * CTRL_PERIOD_S;    /* 1 周期で速くする速さ */

  if (remaining <= braking_amount(s_speed)) {
    float end = s_end_speed;
    if (s_short_decel <= 0.0f) {
      /* 決めた加速度で止まりきれるかを見る。残りが短すぎる(短い動き・前の動きで進みすぎた・前壁や壁切れで距離を縮めた)と、
       * 下の「ちょうど終わりの速さになる速さ」の式では、速さを 1 回で大きく下げてしまう(加速度が無限大に近くなり、
       * 電流の先回りの分とも合わない)。1 周期で下げる量が、決めた加速度で下げる量の DECEL_SHORT_RATIO 倍を超えるときは、
       * 残りでちょうど終わりの速さになる減速度(決めたものより大きい。上限 DECEL_SHORT_MAX_RATIO 倍)で、なめらかに下げる。
       * 毎周期見るので、減速を始めたあとに距離を縮めたときも見直す。ただし減速の終わり(DECEL_SHORT_MIN_STEPS)は見ない(2026-11-29) */
      float normal_speed = sqrtf(end * end + 2.0f * s_accel_limit * remaining);
      float normal_drop = s_speed - normal_speed;
      float one_step = s_accel_limit * CTRL_PERIOD_S;   /* 決めた加速度で 1 周期に落とす量 */
      if (normal_drop > one_step * DECEL_SHORT_RATIO && s_speed > one_step * DECEL_SHORT_MIN_STEPS) {
        s_short_decel = needed_decel(remaining);
        if (s_short_decel > s_accel_limit * DECEL_SHORT_MAX_RATIO) {
          s_short_decel = s_accel_limit * DECEL_SHORT_MAX_RATIO;
        }
      }
    }
    if (s_short_decel > 0.0f) {
      s_speed = s_speed - s_short_decel * CTRL_PERIOD_S;
      if (s_speed < end) {
        s_speed = end;
      }
      s_accel = -s_short_decel;
    } else {
      /* 減速：残りの量でちょうど終わりの速さになる速さにする（決めた加速度のまま） */
      s_speed = sqrtf(end * end + 2.0f * s_accel_limit * remaining);
      s_accel = -s_accel_limit;
    }
  } else if (s_speed + step <= s_max_speed) {
    /* 加速 */
    s_speed = s_speed + step;
    s_accel = accel;
  } else {
    /* 最高速のまま */
    s_speed = s_max_speed;
    s_accel = 0.0f;
  }
}

/* 制御周期ごとに呼ぶ。目標の速さを決め、その速さで 1 周期ぶん進める。決めた量に着いたら終わる */
void trajectory_update(void)
{
  if (!s_running) {
    /* 動いていないあいだも、前に進む目標の速さが 0 でなければ、その分だけ進んだ距離を数えておく */
    s_overrun_mm = s_overrun_mm + trajectory_get_speed_mm_s() * CTRL_PERIOD_S;
    return;
  }
  update_speed();
  s_amount = s_amount + s_speed * CTRL_PERIOD_S;

  /* 加速度か最高速が 0 以下(値の入れ間違いなど)だと、いつまでも着かず、走る手順が待ち続ける。そのときは終わりにする */
  bool cannot_move = s_accel_limit <= 0.0f || s_max_speed <= 0.0f;
  if (s_amount >= s_goal_amount || cannot_move) {
    /* 着いた。このあとは、終わりの速さのまま（止まるなら 0 のまま） */
    s_amount = s_goal_amount;
    s_speed = s_end_speed;
    s_accel = 0.0f;
    s_running = false;
  }
}

/* 今の動きが終わったか */
bool trajectory_is_done(void)
{
  if (s_running) {
    return false;
  }
  return true;
}

/* 今の（最後に始めた）動きの種類 */
trajectory_kind_t trajectory_get_kind(void)
{
  return s_kind;
}

/* 今の目標の、前に進む速さ [mm/s]（その場旋回は 0、スラロームは一定の速さ。後ろへ進む直進は -） */
float trajectory_get_speed_mm_s(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return s_direction * s_speed;
  }
  if (s_kind == TRAJECTORY_SLALOM) {
    return s_forward_speed_mm_s;
  }
  return 0.0f;
}

/* 今の目標の、前に進む加速度 [mm/s²]（直進のときだけ。ほかは 0。後ろへ進む直進では - をかける） */
float trajectory_get_accel_mm_s2(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return s_direction * s_accel;
  }
  return 0.0f;
}

/* 直進の、今の動きで進んだ距離 [mm]（旋回・スラロームのあいだは 0。後ろへ進む直進は -） */
float trajectory_get_distance_mm(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return s_direction * s_amount;
  }
  return 0.0f;
}

/* 旋回・スラロームの、今の目標の角速度 [deg/s]（左回りが +。直進のあいだは 0） */
float trajectory_get_omega_deg_s(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return 0.0f;
  }
  return s_direction * s_speed;
}

/* 旋回・スラロームの、今の目標の角加速度 [deg/s²]（左回りに速くなる向きが +。直進のあいだは 0） */
float trajectory_get_alpha_deg_s2(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return 0.0f;
  }
  return s_direction * s_accel;
}

/* 旋回・スラロームの、今の動きで回った角度 [deg]（左回りが +。直進のあいだは 0） */
/* 今の直進の進む距離を delta_mm だけ長くする（− なら短くする）。壁切れ（ctrl/run.c）で、位置のずれを直すのに使う。
 * もう進んだ量より短くはしない。本当に変えた量 [mm] を返す（短くしきれなかったときは、頼んだ量より少ない。直進でないときは 0）。
 * メインの処理から呼ぶ。割り込みが進んだ量（s_amount）を、読んでから書くまでに書きかえないように、割り込みを止める */
float trajectory_add_distance(float delta_mm)
{
  float changed_mm = 0.0f;
  irq_disable();
  if (s_kind == TRAJECTORY_STRAIGHT && s_running) {
    float goal = s_goal_amount + delta_mm;
    if (goal < s_amount + MIN_DISTANCE_MM) {
      goal = s_amount + MIN_DISTANCE_MM;
    }
    changed_mm = goal - s_goal_amount;
    s_goal_amount = goal;
    /* 「止まりきれないときの減速度」を決め直す(距離が延びたら、もう要らないこともある。update_speed() が次の周期で見直す。2026-11-29) */
    s_short_decel = 0.0f;
  }
  irq_enable();
  return changed_mm;
}

/* 今の動きが終わってから、まだ次の動きを頼まれていないあいだに進んだ距離 [mm]（次の直進から引く分）。
 * 前壁補正（ctrl/run.c）が、センサを読んだときの位置を知るのに使う */
float trajectory_get_overrun_mm(void)
{
  return s_overrun_mm;
}

float trajectory_get_angle_deg(void)
{
  if (s_kind == TRAJECTORY_STRAIGHT) {
    return 0.0f;
  }
  return s_direction * s_amount;
}
