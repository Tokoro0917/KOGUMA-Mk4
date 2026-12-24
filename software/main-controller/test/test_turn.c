/*
 * test_turn.c
 * 最短走行のターン（大回り・斜め）の前距離・後距離を、PC で計算して確かめる。実機がなくても動く
 * ToraNeko.Mk3 の software/main-controller/test/test_turn.c から。迷路の形をクラシック（1 区画 180mm、半区画 90mm）に直した（2026-11-28）
 *
 *   ./test_turn          config/turn_params.h の値で、どのターンも決めた位置・向きで終わるかを調べる（make で実行）
 *   ./test_turn --calc   ターンごとの速さ・角加速度（config/turn_params.h の値）から、各ターンの最高角速度・前距離・後距離を
 *                        計算して、config/turn_params.h に貼る行を出す（組 1〜5）
 *   ./test_turn --slip   実機で合わせた前距離・後距離（*_ADJUST_MM）が、「曲がっているあいだタイヤが空回りする」という
 *                        係数 1 つの式で説明できるかを調べる（下の「■ 空回りの式」）
 *   ./test_turn --slip-table  2 つの滑りの係数が、組ごと・ターンごとの出口のずれにどれだけ効くかの表を、Python の形で出す
 *                        （tools/turn_slip_table.py。tools/tune.py の fit が使う。下の「■ 2 つの滑りの表」。make turn_slip_table で書く）
 *
 * ■ 計算のしかた
 * ターンは「前距離（まっすぐ）→ スラローム（前に進む速さは一定、角速度は台形）→ 後距離（まっすぐ）」。
 * スラロームのあいだに進む位置は、本物の ctrl/trajectory.c を 0.5ms ずつ回して、目標の速さと角度から足していく
 * （探索の小回りの前距離・後距離 8.7・8.9mm と同じ計算。test_trajectory.c の [6]）。
 *
 * 終わりの位置（ターンを始めた位置と向きから見て、左へ何 mm・前へ何 mm）は、区画 CELL_MM（180mm）・半区画 HALF_CELL_MM（90mm）の
 * 迷路の形で決まる（config/run_params.h。下の TURN_* の表。左に曲がるとき。右はこれを左右に裏返したもの）。
 *   - 前距離 + スラローム + 後距離（後距離は曲がったあとの向き）で、ちょうどその位置になるように、前距離と後距離を決める
 *   - 最高角速度は、前距離と後距離の短いほうが TURN_MARGIN_MM になるように決める（大きいほど小さく回り、まっすぐが長くなる）
 *   - 大回り 180° だけは、横の位置がスラロームだけで決まるので、横がちょうど 1 区画（180mm）になる最高角速度にする
 *
 * ■ 空回りの式（--slip。ToraNeko で 2026-11-04 に作った。KOGUMA の Turn-Sim_KOGUMA の「滑りの式」と同じ考え方）
 * MK4 は、まだ実機で合わせていない（足した分がどれも 0）ので、合わせてから使う。
 * 実機は計算より内側を走り、前距離・後距離を足す必要があった（config/turn_params.h）。曲がっているあいだ、タイヤが床の上で
 * 少しずつ空回りして、機体が床の上を進む速さが、エンコーダで測った速さより遅くなる、と考える。角速度はジャイロで制御して
 * いるので計算どおり。速さだけ遅いので、小さく回る（半径 ＝ 速さ ÷ 角速度）。空回りの割合は、横向きの加速度
 * （速さ × 角速度）に比例するとする：
 *     床の上の速さ ＝ 速さ ×（1 − 係数 × 横向きの加速度）
 * 係数を少しずつ変えて、7 つのターンで実機で足した分に、いちばん合う係数を探す。
 * （KOGUMA の式は「外へ横すべりする」角度で、ToraNeko は内側を走るので合わない。--slip で KOGUMA の式は使わない）
 *
 * ■ 2 つの滑りの表（--slip-table。MK4 で足した。2026-11-30、ユーザー: 大回り 90° と 180° の 2 本から、ほかのターンも決めたい）
 * MK4 の機体が内側を走るか外へすべるかは、まだわからない。そこで、2 つの滑りを両方入れて、実機の 2 本で係数を決める:
 *   空回り（ToraNeko）：床の上の速さ ＝ 速さ ×（1 − 空回りの係数 × 横向きの加速度）       … 小さく回る（内側を走る）
 *   横すべり（KOGUMA）：進む向き ＝ 機体の向き − 横すべりの係数 × 横向きの加速度 [rad]   … 外へふくらむ（左に曲がるとき右へ）
 * どちらの係数も、機体とタイヤと床で決まる数で、ターンの速さ・形が違っても同じと考える。
 * 滑ると、出口の位置が、出口の向きで見て
 *   前のずれ（gap。+ なら手前で止まる。ターンのあとの TURN_EXIT の front_gap_mm と同じ向き）と
 *   横のずれ（shift。+ なら左。TURN_EXIT の left_shift_mm と同じ向き）
 * だけずれる。係数が大きいと、ずれは係数に比例しなくなる（2026-11-30 に確かめた: 大回り 90° で前のずれ 13mm くらいまでは
 * 比例の計算と 0.4mm 以内、37mm では 3mm ちがう）。そこで、ずれは毎回スラロームを計算し直して求める（tools/turn_slip.py。
 * 同じスラロームを Python で計算する）。この --slip-table は、そのための組ごと・ターンごとのターンの形の値と、
 * 確かめ用の答え（CHECK_CREEP・CHECK_SLIP を入れたときの、本物の ctrl/trajectory.c で計算したずれ）を出す。
 * tools/turn_slip.py は、大回り 90° と 180° の 4 つのずれから 2 つの係数を決め、ほかのターンの前距離・後距離を計算する。
 * 前距離・後距離の直線は滑らないので、ずれはスラロームの所だけで決まる（だから表には前距離・後距離が要らない）。
 */
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "config/robot_params.h"
#include "config/run_params.h"
#include "config/turn_params.h"
#include "ctrl/trajectory.h"
#include "ctrl/turn_slip.h"

/* 割り込みを止める・戻す（本物は App/drv/irq.c）。PC では割り込みがないので、何もしない */
void irq_disable(void)
{
}

void irq_enable(void)
{
}

/* 前距離・後距離の短いほうの長さ [mm]（--calc で最高角速度を決めるとき）。ToraNeko（ハーフ）の 3mm を、区画の大きさに合わせて 2 倍にした */
#define TURN_MARGIN_MM 6.0f
#define MAX_STEPS 100000      /* これだけ回しても終わらなければ失敗 */
#define PI_F 3.14159265f
#define SQRT2_F 1.41421356f

static int s_fail_count = 0;

/* ok が false なら失敗として数え、message を表示する */
static void check(bool ok, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s\n", message);
  }
}

/* ターンの形（左に曲がるとき） */
typedef struct {
  const char *name;      /* 表示する名前 */
  const char *prefix;    /* config/turn_params.h の名前の頭 */
  float angle_deg;       /* 曲がる角度 */
  float target_left_mm;  /* 終わりの位置：始めた位置から左へ */
  float target_forward_mm; /* 終わりの位置：始めた位置から前へ */
  float speed_mm_s;      /* そのターンを曲がる速さ（config/turn_params.h の *_SPEED_MM_S） */
  float alpha_deg_s2;    /* 角加速度（*_ALPHA_DEG_S2） */
  float straight_min_mm; /* 前距離・後距離の短いほう（ふつうは TURN_MARGIN_MM。斜め出 45° は OUT45_STRAIGHT_MIN_MM） */
} turn_shape_t;

/* 始めた位置は、大回り・斜め入りは区画のまん中、斜め出・V90 は壁の辺のまん中（斜めの通り道の上）。
 * 終わりの位置は、大回り・斜め出は区画のまん中、斜め入り・V90 は壁の辺のまん中 */
#define TURN_COUNT 7
static const turn_shape_t TURNS[TURN_COUNT] = {
  {"大回り 90°", "BIG90", 90.0f, CELL_MM, CELL_MM, BIG90_SPEED_MM_S, BIG90_ALPHA_DEG_S2, TURN_MARGIN_MM},
  /* 大回り 180° の幅は、実機で内側を走る分（BIG180_WIDTH_ADJUST_MM）だけ広く計算する（config/turn_params.h） */
  {"大回り 180°", "BIG180", 180.0f, CELL_MM + BIG180_WIDTH_ADJUST_MM, 0.0f, BIG180_SPEED_MM_S, BIG180_ALPHA_DEG_S2, BIG180_STRAIGHT_MIN_MM},
  {"斜め入り 45°", "IN45", 45.0f, HALF_CELL_MM, CELL_MM, IN45_SPEED_MM_S, IN45_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め入り 135°", "IN135", 135.0f, CELL_MM, HALF_CELL_MM, IN135_SPEED_MM_S, IN135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め出 45°", "OUT45", 45.0f, HALF_CELL_MM / SQRT2_F, 3.0f * HALF_CELL_MM / SQRT2_F, OUT45_SPEED_MM_S, OUT45_ALPHA_DEG_S2, OUT45_STRAIGHT_MIN_MM},
  {"斜め出 135°", "OUT135", 135.0f, 3.0f * HALF_CELL_MM / SQRT2_F, HALF_CELL_MM / SQRT2_F, OUT135_SPEED_MM_S, OUT135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"V90°", "V90", 90.0f, CELL_MM / SQRT2_F, CELL_MM / SQRT2_F, V90_SPEED_MM_S, V90_ALPHA_DEG_S2, TURN_MARGIN_MM},
};

/* 組 2（7 つとも 2000mm/s。config/turn_params.h の T2000_…）。形の決め方は組 1 と同じ */
static const turn_shape_t TURNS_2000[TURN_COUNT] = {
  {"大回り 90°", "T2000_BIG90", 90.0f, CELL_MM, CELL_MM, T2000_BIG90_SPEED_MM_S, T2000_BIG90_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"大回り 180°", "T2000_BIG180", 180.0f, CELL_MM + T2000_BIG180_WIDTH_ADJUST_MM, 0.0f, T2000_BIG180_SPEED_MM_S, T2000_BIG180_ALPHA_DEG_S2, BIG180_STRAIGHT_MIN_MM},
  {"斜め入り 45°", "T2000_IN45", 45.0f, HALF_CELL_MM, CELL_MM, T2000_IN45_SPEED_MM_S, T2000_IN45_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め入り 135°", "T2000_IN135", 135.0f, CELL_MM, HALF_CELL_MM, T2000_IN135_SPEED_MM_S, T2000_IN135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め出 45°", "T2000_OUT45", 45.0f, HALF_CELL_MM / SQRT2_F, 3.0f * HALF_CELL_MM / SQRT2_F, T2000_OUT45_SPEED_MM_S, T2000_OUT45_ALPHA_DEG_S2, T2000_OUT45_STRAIGHT_MIN_MM},
  {"斜め出 135°", "T2000_OUT135", 135.0f, 3.0f * HALF_CELL_MM / SQRT2_F, HALF_CELL_MM / SQRT2_F, T2000_OUT135_SPEED_MM_S, T2000_OUT135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"V90°", "T2000_V90", 90.0f, CELL_MM / SQRT2_F, CELL_MM / SQRT2_F, T2000_V90_SPEED_MM_S, T2000_V90_ALPHA_DEG_S2, TURN_MARGIN_MM},
};

/* 組 3（7 つとも 2400mm/s。config/turn_params.h の T2400_…）。形の決め方は組 1 と同じ */
static const turn_shape_t TURNS_2400[TURN_COUNT] = {
  {"大回り 90°", "T2400_BIG90", 90.0f, CELL_MM, CELL_MM, T2400_BIG90_SPEED_MM_S, T2400_BIG90_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"大回り 180°", "T2400_BIG180", 180.0f, CELL_MM + T2400_BIG180_WIDTH_ADJUST_MM, 0.0f, T2400_BIG180_SPEED_MM_S, T2400_BIG180_ALPHA_DEG_S2, BIG180_STRAIGHT_MIN_MM},
  {"斜め入り 45°", "T2400_IN45", 45.0f, HALF_CELL_MM, CELL_MM, T2400_IN45_SPEED_MM_S, T2400_IN45_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め入り 135°", "T2400_IN135", 135.0f, CELL_MM, HALF_CELL_MM, T2400_IN135_SPEED_MM_S, T2400_IN135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め出 45°", "T2400_OUT45", 45.0f, HALF_CELL_MM / SQRT2_F, 3.0f * HALF_CELL_MM / SQRT2_F, T2400_OUT45_SPEED_MM_S, T2400_OUT45_ALPHA_DEG_S2, T2400_OUT45_STRAIGHT_MIN_MM},
  {"斜め出 135°", "T2400_OUT135", 135.0f, 3.0f * HALF_CELL_MM / SQRT2_F, HALF_CELL_MM / SQRT2_F, T2400_OUT135_SPEED_MM_S, T2400_OUT135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"V90°", "T2400_V90", 90.0f, CELL_MM / SQRT2_F, CELL_MM / SQRT2_F, T2400_V90_SPEED_MM_S, T2400_V90_ALPHA_DEG_S2, TURN_MARGIN_MM},
};

/* 組 4（7 つとも 2800mm/s。config/turn_params.h の T2800_…）。形の決め方は組 1 と同じ */
static const turn_shape_t TURNS_2800[TURN_COUNT] = {
  {"大回り 90°", "T2800_BIG90", 90.0f, CELL_MM, CELL_MM, T2800_BIG90_SPEED_MM_S, T2800_BIG90_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"大回り 180°", "T2800_BIG180", 180.0f, CELL_MM + T2800_BIG180_WIDTH_ADJUST_MM, 0.0f, T2800_BIG180_SPEED_MM_S, T2800_BIG180_ALPHA_DEG_S2, BIG180_STRAIGHT_MIN_MM},
  {"斜め入り 45°", "T2800_IN45", 45.0f, HALF_CELL_MM, CELL_MM, T2800_IN45_SPEED_MM_S, T2800_IN45_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め入り 135°", "T2800_IN135", 135.0f, CELL_MM, HALF_CELL_MM, T2800_IN135_SPEED_MM_S, T2800_IN135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め出 45°", "T2800_OUT45", 45.0f, HALF_CELL_MM / SQRT2_F, 3.0f * HALF_CELL_MM / SQRT2_F, T2800_OUT45_SPEED_MM_S, T2800_OUT45_ALPHA_DEG_S2, T2800_OUT45_STRAIGHT_MIN_MM},
  {"斜め出 135°", "T2800_OUT135", 135.0f, 3.0f * HALF_CELL_MM / SQRT2_F, HALF_CELL_MM / SQRT2_F, T2800_OUT135_SPEED_MM_S, T2800_OUT135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"V90°", "T2800_V90", 90.0f, CELL_MM / SQRT2_F, CELL_MM / SQRT2_F, T2800_V90_SPEED_MM_S, T2800_V90_ALPHA_DEG_S2, TURN_MARGIN_MM},
};

/* 組 5（7 つとも 3200mm/s。config/turn_params.h の T3200_…）。形の決め方は組 1 と同じ */
static const turn_shape_t TURNS_3200[TURN_COUNT] = {
  {"大回り 90°", "T3200_BIG90", 90.0f, CELL_MM, CELL_MM, T3200_BIG90_SPEED_MM_S, T3200_BIG90_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"大回り 180°", "T3200_BIG180", 180.0f, CELL_MM + T3200_BIG180_WIDTH_ADJUST_MM, 0.0f, T3200_BIG180_SPEED_MM_S, T3200_BIG180_ALPHA_DEG_S2, BIG180_STRAIGHT_MIN_MM},
  {"斜め入り 45°", "T3200_IN45", 45.0f, HALF_CELL_MM, CELL_MM, T3200_IN45_SPEED_MM_S, T3200_IN45_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め入り 135°", "T3200_IN135", 135.0f, CELL_MM, HALF_CELL_MM, T3200_IN135_SPEED_MM_S, T3200_IN135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"斜め出 45°", "T3200_OUT45", 45.0f, HALF_CELL_MM / SQRT2_F, 3.0f * HALF_CELL_MM / SQRT2_F, T3200_OUT45_SPEED_MM_S, T3200_OUT45_ALPHA_DEG_S2, T3200_OUT45_STRAIGHT_MIN_MM},
  {"斜め出 135°", "T3200_OUT135", 135.0f, 3.0f * HALF_CELL_MM / SQRT2_F, HALF_CELL_MM / SQRT2_F, T3200_OUT135_SPEED_MM_S, T3200_OUT135_ALPHA_DEG_S2, TURN_MARGIN_MM},
  {"V90°", "T3200_V90", 90.0f, CELL_MM / SQRT2_F, CELL_MM / SQRT2_F, T3200_V90_SPEED_MM_S, T3200_V90_ALPHA_DEG_S2, TURN_MARGIN_MM},
};

/* スラロームだけで進む位置（始めた向きから見て、左へ・前へ） */
typedef struct {
  float left_mm;
  float forward_mm;
} arc_t;

/* trajectory.c でスラロームを 1 回走らせて、進んだ位置を足していく（先頭のコメントの「■ 2 つの滑りの表」）。
 * creep_per_mm_s2 は空回りの係数、slip_rad_per_mm_s2 は横すべりの係数（どちらも 0 なら滑らない） */
static arc_t simulate_arc_with_slip(float angle_deg, float speed_mm_s, float omega_deg_s, float alpha_deg_s2,
                                    float creep_per_mm_s2, float slip_rad_per_mm_s2)
{
  arc_t arc = {0.0f, 0.0f};
  trajectory_reset();
  trajectory_start_slalom(angle_deg, speed_mm_s, omega_deg_s, alpha_deg_s2);
  int steps = 0;
  do {
    trajectory_update();
    float angle_rad = trajectory_get_angle_deg() * PI_F / 180.0f;
    float omega_rad_s = fabsf(trajectory_get_omega_deg_s()) * PI_F / 180.0f;
    float lateral_accel_mm_s2 = trajectory_get_speed_mm_s() * omega_rad_s;  /* 横向きの加速度 = 速さ × 角速度 */
    float ground_speed_mm_s = trajectory_get_speed_mm_s() * (1.0f - creep_per_mm_s2 * lateral_accel_mm_s2);
    float move_angle_rad = angle_rad - slip_rad_per_mm_s2 * lateral_accel_mm_s2;  /* 左に曲がるので、外（右）へずれる */
    arc.forward_mm = arc.forward_mm + ground_speed_mm_s * cosf(move_angle_rad) * CTRL_PERIOD_S;
    arc.left_mm = arc.left_mm + ground_speed_mm_s * sinf(move_angle_rad) * CTRL_PERIOD_S;
    steps = steps + 1;
  } while (!trajectory_is_done() && steps < MAX_STEPS);
  return arc;
}

/* trajectory.c でスラロームを 1 回走らせて、進んだ位置を足していく。
 * creep_per_mm_s2 は空回りの係数（先頭のコメントの「■ 空回りの式」。0 なら空回りしない） */
static arc_t simulate_arc_with_creep(float angle_deg, float speed_mm_s, float omega_deg_s, float alpha_deg_s2,
                                     float creep_per_mm_s2)
{
  return simulate_arc_with_slip(angle_deg, speed_mm_s, omega_deg_s, alpha_deg_s2, creep_per_mm_s2, 0.0f);
}

/* 空回りしないとして、スラロームで進む位置を求める（--calc と、ふつうのテストで使う） */
static arc_t simulate_arc(float angle_deg, float speed_mm_s, float omega_deg_s, float alpha_deg_s2)
{
  return simulate_arc_with_creep(angle_deg, speed_mm_s, omega_deg_s, alpha_deg_s2, 0.0f);
}

/* スラロームで進む位置から、前距離と後距離を決める。
 *   左：スラロームの左 + 後距離 × sin(角度) = 目標の左
 *   前：前距離 + スラロームの前 + 後距離 × cos(角度) = 目標の前
 * 大回り 180° は sin(角度) が 0 なので、前距離を決めた長さにし、後距離は、前の位置がちょうど目標になる長さにする
 * （曲がり終わりの減速が、曲がり始めの加速より少し長くかかるので、スラロームだけで 0.3〜1mm 前へずれる。速いほど大きい。
 * 2026-12-24 まではそのままにしていたが、2000mm/s から上では 0.5mm を超えるので、後距離で打ち消す） */
static void solve_pre_post(const turn_shape_t *turn, arc_t arc, float *pre_mm, float *post_mm)
{
  float angle_rad = turn->angle_deg * PI_F / 180.0f;
  float sin_value = sinf(angle_rad);
  if (fabsf(sin_value) < 0.01f) {
    *pre_mm = turn->straight_min_mm;
    *post_mm = turn->straight_min_mm + arc.forward_mm - turn->target_forward_mm;
    return;
  }
  *post_mm = (turn->target_left_mm - arc.left_mm) / sin_value;
  *pre_mm = turn->target_forward_mm - arc.forward_mm - *post_mm * cosf(angle_rad);
}

/* 最高角速度 omega_deg_s で曲がったときの「決め手の値」。--calc は、これが 0 になる最高角速度を探す。
 *   大回り 180°：スラロームの左 − 目標の幅（1 区画 180mm + BIG180_WIDTH_ADJUST_MM。角速度を上げると小さく回り、減る）
 *   ほか：前距離と後距離の短いほう − TURN_MARGIN_MM（角速度を上げると増える） */
static float omega_criterion(const turn_shape_t *turn, float omega_deg_s)
{
  arc_t arc = simulate_arc(turn->angle_deg, turn->speed_mm_s, omega_deg_s, turn->alpha_deg_s2);
  if (turn->angle_deg > 179.0f) {
    return turn->target_left_mm - arc.left_mm;  /* 角速度を上げると増えるように、引く順を逆にする */
  }
  float pre_mm;
  float post_mm;
  solve_pre_post(turn, arc, &pre_mm, &post_mm);
  float shorter_mm = pre_mm;
  if (post_mm < shorter_mm) {
    shorter_mm = post_mm;
  }
  return shorter_mm - turn->straight_min_mm;
}

/* --calc の 1 組ぶん：組 turns（count 個）の各ターンの最高角速度・前距離・後距離を計算して、config/turn_params.h に貼る行を出す */
static void calculate_set(const turn_shape_t turns[], int count, const char *title)
{
  printf("/* ---- %s ---- */\n", title);
  printf("/* 前距離・後距離の短いほう %.1fmm で計算（斜め出 45° は OUT45_STRAIGHT_MIN_MM。test/test_turn.c --calc） */\n",
         TURN_MARGIN_MM);
  for (int i = 0; i < count; i++) {
    const turn_shape_t *turn = &turns[i];
    /* 角速度を半分ずつ狭めて、決め手の値が 0 になるところを探す（二分法） */
    float low_deg_s = 100.0f;
    float high_deg_s = 5000.0f;
    if (omega_criterion(turn, high_deg_s) < 0.0f || omega_criterion(turn, low_deg_s) > 0.0f) {
      printf("/* %s：角速度 100〜5000deg/s では決められない（角加速度を変える） */\n", turn->name);
      continue;
    }
    for (int n = 0; n < 40; n++) {
      float middle_deg_s = (low_deg_s + high_deg_s) / 2.0f;
      if (omega_criterion(turn, middle_deg_s) < 0.0f) {
        low_deg_s = middle_deg_s;
      } else {
        high_deg_s = middle_deg_s;
      }
    }
    float omega_deg_s = roundf(high_deg_s * 10.0f) / 10.0f;  /* 貼る値（0.1 まで）に丸めてから、前距離・後距離を計算する */
    arc_t arc = simulate_arc(turn->angle_deg, turn->speed_mm_s, omega_deg_s, turn->alpha_deg_s2);
    float pre_mm;
    float post_mm;
    solve_pre_post(turn, arc, &pre_mm, &post_mm);
    printf("/* %s（%.0fmm/s、角加速度 %.0fdeg/s²。横向きの加速度はいちばん大きいとき %.0fmm/s²） */\n", turn->name,
           turn->speed_mm_s, turn->alpha_deg_s2, turn->speed_mm_s * omega_deg_s * PI_F / 180.0f);
    printf("#define %s_OMEGA_DEG_S %.1ff\n", turn->prefix, omega_deg_s);
    printf("#define %s_PRE_MM %.1ff\n", turn->prefix, pre_mm);
    printf("#define %s_POST_MM %.1ff\n", turn->prefix, post_mm);
  }
}

/* --calc：組 1〜5 を計算して、config/turn_params.h に貼る行を出す */
static int calculate(void)
{
  calculate_set(TURNS, TURN_COUNT, "組 1（7 つとも 1000mm/s）");
  calculate_set(TURNS_2000, TURN_COUNT, "組 2（7 つとも 2000mm/s）");
  calculate_set(TURNS_2400, TURN_COUNT, "組 3（7 つとも 2400mm/s）");
  calculate_set(TURNS_2800, TURN_COUNT, "組 4（7 つとも 2800mm/s）");
  calculate_set(TURNS_3200, TURN_COUNT, "組 5（7 つとも 3200mm/s）");
  return 0;
}

/* ---------------------------------------------------------------------------
 * 柱とのすきま(2026-11-29。test/sim_maze.c で、大回り 180° が柱に当たったのを見て足した)
 * 前距離 → スラローム → 後距離の理想の通り道を 1 周期ずつたどり、機体の四角と、まわりの柱(12mm 角)の
 * いちばん近いすきまを求める。柱の並び(始めた位置と向きから見て、前へ・左へ):
 *   - 区画のまん中から始めるターン(大回り・斜め入り): 柱は (±90 + 180i, ±90 + 180j)
 *   - 壁の辺のまん中から斜めに始めるターン(斜め出・V90): 壁の辺に沿った向きを X・Y とすると、柱は (X, Y) = (180i, 90 + 180j)。
 *     機体はこの辺を 45° で横切っているので、前へ = (X + Y)/√2、左へ = (−X + Y)/√2
 * 壁は見ていない(通り道の区画には、ターンの決まりで壁がない。外側の壁までの余裕は sim_maze で見る)
 * ------------------------------------------------------------------------- */

#define BODY_FRONT_MM 42.0f        /* 機体の四角(タイヤの軸から前へ。test/sim_maze.c と同じ) */
#define BODY_BACK_MM 49.0f
#define BODY_HALF_WIDTH_MM 33.3f
#define POST_HALF_MM 6.0f          /* 柱の半分の大きさ */
#define POST_GAP_MIN_MM 10.0f      /* 理想の通り道で、柱とのすきまがこれより小さければ失敗(実機は制御のずれで内側・外側へ数 mm ずれる) */

/* 機体から見た点 (forward, left) と、機体の四角とのあいだの距離(中なら 0) */
static float distance_to_body(float forward_mm, float left_mm)
{
  float out_forward = 0.0f;
  if (forward_mm > BODY_FRONT_MM) {
    out_forward = forward_mm - BODY_FRONT_MM;
  } else if (forward_mm < -BODY_BACK_MM) {
    out_forward = -BODY_BACK_MM - forward_mm;
  }
  float out_left = 0.0f;
  if (left_mm > BODY_HALF_WIDTH_MM) {
    out_left = left_mm - BODY_HALF_WIDTH_MM;
  } else if (left_mm < -BODY_HALF_WIDTH_MM) {
    out_left = -BODY_HALF_WIDTH_MM - left_mm;
  }
  return sqrtf(out_forward * out_forward + out_left * out_left);
}

/* 機体が (x, y)・向き heading_rad(始めた位置・向きから見て。x が前、y が左)にいるとき、まわりの柱とのいちばん近いすきま */
static float post_gap_at(float x_mm, float y_mm, float heading_rad, bool diagonal_start)
{
  float smallest = 1000.0f;
  for (int i = -3; i <= 3; i++) {
    for (int j = -3; j <= 3; j++) {
      float post_forward = 0.0f;
      float post_left = 0.0f;
      if (diagonal_start) {
        float post_x = i * CELL_MM;
        float post_y = HALF_CELL_MM + j * CELL_MM;
        post_forward = (post_x + post_y) / SQRT2_F;
        post_left = (-post_x + post_y) / SQRT2_F;
      } else {
        post_forward = HALF_CELL_MM + i * CELL_MM;
        post_left = HALF_CELL_MM + j * CELL_MM;
      }
      /* 柱の中心を、機体から見た位置に直す(機体の位置を引いて、向きの分だけ逆に回す) */
      float dx = post_forward - x_mm;
      float dy = post_left - y_mm;
      float body_forward = dx * cosf(heading_rad) + dy * sinf(heading_rad);
      float body_left = -dx * sinf(heading_rad) + dy * cosf(heading_rad);
      float gap = distance_to_body(body_forward, body_left) - POST_HALF_MM;
      if (gap < smallest) {
        smallest = gap;
      }
    }
  }
  return smallest;
}

/* ターンを前距離 → スラローム → 後距離の順にたどり、柱とのいちばん近いすきま [mm] を返す */
static float turn_post_gap(const turn_shape_t *turn, float omega_deg_s, float pre_mm, float post_mm, bool diagonal_start)
{
  float smallest = 1000.0f;
  float step_mm = 1.0f;
  /* 1. 前距離(まっすぐ前へ) */
  for (float s = 0.0f; s <= pre_mm; s = s + step_mm) {
    float gap = post_gap_at(s, 0.0f, 0.0f, diagonal_start);
    if (gap < smallest) {
      smallest = gap;
    }
  }
  /* 2. スラローム(trajectory.c で 1 周期ずつ) */
  float x_mm = pre_mm;
  float y_mm = 0.0f;
  trajectory_reset();
  trajectory_start_slalom(turn->angle_deg, turn->speed_mm_s, omega_deg_s, turn->alpha_deg_s2);
  int steps = 0;
  do {
    trajectory_update();
    float heading_rad = trajectory_get_angle_deg() * PI_F / 180.0f;
    x_mm = x_mm + trajectory_get_speed_mm_s() * cosf(heading_rad) * CTRL_PERIOD_S;
    y_mm = y_mm + trajectory_get_speed_mm_s() * sinf(heading_rad) * CTRL_PERIOD_S;
    float gap = post_gap_at(x_mm, y_mm, heading_rad, diagonal_start);
    if (gap < smallest) {
      smallest = gap;
    }
    steps = steps + 1;
  } while (!trajectory_is_done() && steps < MAX_STEPS);
  /* 3. 後距離(曲がり終わった向きにまっすぐ) */
  float end_heading_rad = turn->angle_deg * PI_F / 180.0f;
  for (float s = 0.0f; s <= post_mm; s = s + step_mm) {
    float gap = post_gap_at(x_mm + s * cosf(end_heading_rad), y_mm + s * sinf(end_heading_rad), end_heading_rad,
                            diagonal_start);
    if (gap < smallest) {
      smallest = gap;
    }
  }
  return smallest;
}

/* config/turn_params.h の値で、ターンが決めた位置・向きで終わるかを調べる（ずれ 0.5mm まで） */
static void check_turn(const turn_shape_t *turn, float omega_deg_s, float pre_mm, float post_mm)
{
  arc_t arc = simulate_arc(turn->angle_deg, turn->speed_mm_s, omega_deg_s, turn->alpha_deg_s2);
  float angle_rad = turn->angle_deg * PI_F / 180.0f;
  float end_left_mm = arc.left_mm + post_mm * sinf(angle_rad);
  float end_forward_mm = pre_mm + arc.forward_mm + post_mm * cosf(angle_rad);
  float error_left_mm = end_left_mm - turn->target_left_mm;
  float error_forward_mm = end_forward_mm - turn->target_forward_mm;
  printf("  %-16s 最高 %6.1fdeg/s、前 %5.1fmm、後 %5.1fmm → 左 %6.1f・前 %6.1fmm（目標 %5.1f・%5.1f）\n",
         turn->name, omega_deg_s, pre_mm, post_mm, end_left_mm, end_forward_mm,
         turn->target_left_mm, turn->target_forward_mm);
  check(fabsf(error_left_mm) < 0.5f && fabsf(error_forward_mm) < 0.5f, "決めた位置で終わる（±0.5mm）");
  check(pre_mm >= 0.0f && post_mm >= 0.0f, "前距離・後距離が 0 以上");
  /* 斜め出・V90 は、壁の辺のまん中から斜めに始まる(柱の並びが違う) */
  bool diagonal_start = strstr(turn->name, "斜め出") != NULL || strstr(turn->name, "V90") != NULL;
  float gap_mm = turn_post_gap(turn, omega_deg_s, pre_mm, post_mm, diagonal_start);
  printf("  %-16s 柱とのすきま(理想の通り道) %.1f mm\n", "", gap_mm);
  check(gap_mm >= POST_GAP_MIN_MM, "理想の通り道で、柱から 10mm 以上離れている(制御のずれの分の余裕)");
  check(fabsf(trajectory_get_angle_deg() - turn->angle_deg) < 0.01f, "ちょうど決めた角度だけ曲がる");
}

/* 速さを k 倍、最高角速度を k 倍、角加速度を k² 倍にしても、同じ位置で終わるか（遅く入ったターン。ctrl/run.c の fast_turn()） */
static void check_slow_turn(const turn_shape_t *turn, float omega_deg_s, float ratio)
{
  arc_t normal = simulate_arc(turn->angle_deg, turn->speed_mm_s, omega_deg_s, turn->alpha_deg_s2);
  arc_t slow = simulate_arc(turn->angle_deg, turn->speed_mm_s * ratio, omega_deg_s * ratio,
                            turn->alpha_deg_s2 * ratio * ratio);
  printf("  %-16s 速さ %.1f 倍：左 %6.2f → %6.2f、前 %6.2f → %6.2f mm\n", turn->name, ratio,
         normal.left_mm, slow.left_mm, normal.forward_mm, slow.forward_mm);
  /* 1 周期（0.25ms）ごとに足していくので、速いほど 1 回で進む量が大きく、差も大きくなる。許す差は「0.25mm + 1 周期に進む距離」
   * にする（1000mm/s で 0.5mm、2000mm/s で 0.75mm、3200mm/s で 1.05mm。2026-12-24 に、2000mm/s から上の組を足したときに ±0.5mm から変えた） */
  float limit_mm = 0.25f + turn->speed_mm_s * CTRL_PERIOD_S;
  check(fabsf(normal.left_mm - slow.left_mm) < limit_mm && fabsf(normal.forward_mm - slow.forward_mm) < limit_mm,
        "遅く曲がっても、スラロームで進む位置が同じ（±（0.25mm + 1 周期に進む距離））");
}

/* ---------------------------------------------------------------------------
 * --slip：空回りの式（先頭のコメントの「■ 空回りの式」）
 * ------------------------------------------------------------------------- */

/* 実機で合わせたターン（大回り 180° のほか）の、config/turn_params.h の値 */
typedef struct {
  const turn_shape_t *shape;  /* ターンの形（TURNS の 1 つ） */
  float omega_deg_s;          /* 最高角速度（*_OMEGA_DEG_S） */
  float pre_mm;               /* 計算の前距離（*_PRE_MM） */
  float post_mm;              /* 計算の後距離（*_POST_MM） */
  float pre_adjust_mm;        /* 実機で足した前距離（*_PRE_ADJUST_MM） */
  float post_adjust_mm;       /* 実機で足した後距離（*_POST_ADJUST_MM） */
} tuned_turn_t;

#define TUNED_COUNT 6
static const tuned_turn_t TUNED[TUNED_COUNT] = {
  {&TURNS[0], BIG90_OMEGA_DEG_S, BIG90_PRE_MM, BIG90_POST_MM, BIG90_PRE_ADJUST_MM, BIG90_POST_ADJUST_MM},
  {&TURNS[2], IN45_OMEGA_DEG_S, IN45_PRE_MM, IN45_POST_MM, IN45_PRE_ADJUST_MM, IN45_POST_ADJUST_MM},
  {&TURNS[3], IN135_OMEGA_DEG_S, IN135_PRE_MM, IN135_POST_MM, IN135_PRE_ADJUST_MM, IN135_POST_ADJUST_MM},
  {&TURNS[4], OUT45_OMEGA_DEG_S, OUT45_PRE_MM, OUT45_POST_MM, OUT45_PRE_ADJUST_MM, OUT45_POST_ADJUST_MM},
  {&TURNS[5], OUT135_OMEGA_DEG_S, OUT135_PRE_MM, OUT135_POST_MM, OUT135_PRE_ADJUST_MM, OUT135_POST_ADJUST_MM},
  {&TURNS[6], V90_OMEGA_DEG_S, V90_PRE_MM, V90_POST_MM, V90_PRE_ADJUST_MM, V90_POST_ADJUST_MM},
};

/* 大回り 180° の実測（ToraNeko は 2026-11-04 に、最高角速度 781.0deg/s・600mm/s で曲がったら、幅が 90mm ではなく 82mm だった）。
 * MK4 はまだ測っていないので、今の最高角速度で、幅がちょうど 1 区画（180mm）だったとしておく。実機で測ったら書き換える */
#define BIG180_MEASURED_OMEGA_DEG_S BIG180_OMEGA_DEG_S
#define BIG180_MEASURED_WIDTH_MM    CELL_MM

/* 空回りの係数 creep_per_mm_s2 で、速さ ratio 倍（最高角速度 ratio 倍、角加速度 ratio² 倍）で曲がるとき、
 * 決めた位置で終わるために、計算の前距離・後距離に足す分 [mm] を求める */
static void predicted_adjust(const tuned_turn_t *tuned, float creep_per_mm_s2, float ratio,
                             float *pre_adjust_mm, float *post_adjust_mm)
{
  const turn_shape_t *shape = tuned->shape;
  arc_t arc = simulate_arc_with_creep(shape->angle_deg, shape->speed_mm_s * ratio, tuned->omega_deg_s * ratio,
                                      shape->alpha_deg_s2 * ratio * ratio, creep_per_mm_s2);
  float pre_mm;
  float post_mm;
  solve_pre_post(shape, arc, &pre_mm, &post_mm);
  *pre_adjust_mm = pre_mm - tuned->pre_mm;
  *post_adjust_mm = post_mm - tuned->post_mm;
}

/* 空回りの係数 creep_per_mm_s2 で計算した値が、実機の値からどれだけずれるか（ずれ [mm] の 2 乗の合計）。
 * 6 つのターンの前距離・後距離に足した分と、大回り 180° の幅 */
static float slip_error(float creep_per_mm_s2)
{
  float total = 0.0f;
  for (int i = 0; i < TUNED_COUNT; i++) {
    float pre_adjust_mm;
    float post_adjust_mm;
    predicted_adjust(&TUNED[i], creep_per_mm_s2, 1.0f, &pre_adjust_mm, &post_adjust_mm);
    float pre_error_mm = pre_adjust_mm - TUNED[i].pre_adjust_mm;
    float post_error_mm = post_adjust_mm - TUNED[i].post_adjust_mm;
    total = total + pre_error_mm * pre_error_mm + post_error_mm * post_error_mm;
  }
  arc_t arc = simulate_arc_with_creep(180.0f, BIG180_SPEED_MM_S, BIG180_MEASURED_OMEGA_DEG_S, BIG180_ALPHA_DEG_S2,
                                      creep_per_mm_s2);
  float width_error_mm = arc.left_mm - BIG180_MEASURED_WIDTH_MM;
  total = total + width_error_mm * width_error_mm;
  return total;
}

/* 13 個の実測値（6 つのターンの前・後と、大回り 180° の幅）に対する、ずれの大きさの目安 [mm]（2 乗平均の平方根） */
static float slip_rms_mm(float creep_per_mm_s2)
{
  return sqrtf(slip_error(creep_per_mm_s2) / 13.0f);
}

/* 係数を 0 から少しずつ増やして、実機の値にいちばん合う係数を探す */
static float find_best_creep(void)
{
  float best_creep = 0.0f;
  float best_error = slip_error(0.0f);
  for (int i = 1; i <= 250; i++) {
    float creep = i * 0.0000002f;  /* 1000mm/s² あたり 0.02% ずつ */
    float error = slip_error(creep);
    if (error < best_error) {
      best_error = error;
      best_creep = creep;
    }
  }
  return best_creep;
}

/* 速さごとに、決めた位置で終わるために足す分を表にして出す（最短走行で、決めた速さより遅く曲がるとき用） */
static void print_adjust_by_speed(float creep_per_mm_s2)
{
  printf("[3] 速さごとの、足す分の計算 [mm]（前／後。決めた速さの 1.0・0.87・0.75・0.5 倍）\n");
  for (int i = 0; i < TUNED_COUNT; i++) {
    printf("  %-16s", TUNED[i].shape->name);
    float ratios[4] = {1.0f, 0.866f, 0.75f, 0.5f};
    for (int j = 0; j < 4; j++) {
      float pre_adjust_mm;
      float post_adjust_mm;
      predicted_adjust(&TUNED[i], creep_per_mm_s2, ratios[j], &pre_adjust_mm, &post_adjust_mm);
      printf("  %4.0fmm/s %4.1f／%4.1f", TUNED[i].shape->speed_mm_s * ratios[j], pre_adjust_mm, post_adjust_mm);
    }
    printf("\n");
  }
}

/* --slip：空回りの式で、実機で合わせた値を説明できるかを調べて、表を出す */
static int slip(void)
{
  float creep = find_best_creep();
  printf("[1] いちばん合う空回りの係数：%.2e（横向きの加速度 1000mm/s² あたり、速さが %.2f%% 遅くなる）\n",
         creep, creep * 1000.0f * 100.0f);
  printf("    ずれの目安（2 乗平均）：空回りなし %.1fmm → この係数 %.1fmm\n", slip_rms_mm(0.0f), slip_rms_mm(creep));

  printf("[2] 実機で足した分と、式で計算した足す分 [mm]\n");
  for (int i = 0; i < TUNED_COUNT; i++) {
    float pre_adjust_mm;
    float post_adjust_mm;
    predicted_adjust(&TUNED[i], creep, 1.0f, &pre_adjust_mm, &post_adjust_mm);
    printf("  %-16s %4.0fmm/s  前：実機 %4.1f・式 %4.1f   後：実機 %4.1f・式 %4.1f\n", TUNED[i].shape->name,
           TUNED[i].shape->speed_mm_s, TUNED[i].pre_adjust_mm, pre_adjust_mm, TUNED[i].post_adjust_mm, post_adjust_mm);
  }
  arc_t measured = simulate_arc_with_creep(180.0f, BIG180_SPEED_MM_S, BIG180_MEASURED_OMEGA_DEG_S, BIG180_ALPHA_DEG_S2,
                                           creep);
  arc_t now = simulate_arc_with_creep(180.0f, BIG180_SPEED_MM_S, BIG180_OMEGA_DEG_S, BIG180_ALPHA_DEG_S2, creep);
  printf("  大回り 180°      幅：最高 %.1fdeg/s のとき 実機 %.0f・式 %.1f、今の最高 %.1fdeg/s では式 %.1f（目標 180）\n",
         BIG180_MEASURED_OMEGA_DEG_S, BIG180_MEASURED_WIDTH_MM, measured.left_mm, BIG180_OMEGA_DEG_S, now.left_mm);

  print_adjust_by_speed(creep);
  return 0;
}

/* ---------------------------------------------------------------------------
 * --slip-table：2 つの滑りの表（先頭のコメントの「■ 2 つの滑りの表」）
 * ------------------------------------------------------------------------- */

#define CHECK_CREEP 0.000002f   /* 確かめ用に入れる空回りの係数（横向きの加速度 1000mm/s² で 0.2% 遅くなる。組 5 の約 118000mm/s² で 24%） */
#define CHECK_SLIP  -0.000001f  /* 確かめ用に入れる横すべりの係数 [rad/(mm/s²)]（組 5 の約 118000mm/s² で内へ 6.8°。符号も確かめるため −） */

/* 表の 1 行：組 set のターン（tools/tune.py の名前 key）の形と、その組の最高角速度・実機で足した分 */
typedef struct {
  int set;
  const char *key;            /* tools/tune.py・コマンドの turn.<key>.pre_mm の名前 */
  const turn_shape_t *shape;  /* 形（TURNS・TURNS_2000 などの 1 つ） */
  float omega_deg_s;          /* 最高角速度（*_OMEGA_DEG_S） */
  float pre_adjust_mm;        /* 実機で足した前距離・後距離（*_PRE_ADJUST_MM・*_POST_ADJUST_MM） */
  float post_adjust_mm;
} slip_entry_t;

/* 組ごとに、どのターンがどの値を使うか（ctrl/run.c の fast_turn_values_set1〜5 と同じ） */
#define SLIP_ENTRY_COUNT 35
static const slip_entry_t SLIP_ENTRIES[SLIP_ENTRY_COUNT] = {
  {1, "big90", &TURNS[0], BIG90_OMEGA_DEG_S, BIG90_PRE_ADJUST_MM, BIG90_POST_ADJUST_MM},
  {1, "big180", &TURNS[1], BIG180_OMEGA_DEG_S, BIG180_PRE_ADJUST_MM, BIG180_POST_ADJUST_MM},
  {1, "in45", &TURNS[2], IN45_OMEGA_DEG_S, IN45_PRE_ADJUST_MM, IN45_POST_ADJUST_MM},
  {1, "in135", &TURNS[3], IN135_OMEGA_DEG_S, IN135_PRE_ADJUST_MM, IN135_POST_ADJUST_MM},
  {1, "out45", &TURNS[4], OUT45_OMEGA_DEG_S, OUT45_PRE_ADJUST_MM, OUT45_POST_ADJUST_MM},
  {1, "out135", &TURNS[5], OUT135_OMEGA_DEG_S, OUT135_PRE_ADJUST_MM, OUT135_POST_ADJUST_MM},
  {1, "v90", &TURNS[6], V90_OMEGA_DEG_S, V90_PRE_ADJUST_MM, V90_POST_ADJUST_MM},
  {2, "big90", &TURNS_2000[0], T2000_BIG90_OMEGA_DEG_S, T2000_BIG90_PRE_ADJUST_MM, T2000_BIG90_POST_ADJUST_MM},
  {2, "big180", &TURNS_2000[1], T2000_BIG180_OMEGA_DEG_S, T2000_BIG180_PRE_ADJUST_MM, T2000_BIG180_POST_ADJUST_MM},
  {2, "in45", &TURNS_2000[2], T2000_IN45_OMEGA_DEG_S, T2000_IN45_PRE_ADJUST_MM, T2000_IN45_POST_ADJUST_MM},
  {2, "in135", &TURNS_2000[3], T2000_IN135_OMEGA_DEG_S, T2000_IN135_PRE_ADJUST_MM, T2000_IN135_POST_ADJUST_MM},
  {2, "out45", &TURNS_2000[4], T2000_OUT45_OMEGA_DEG_S, T2000_OUT45_PRE_ADJUST_MM, T2000_OUT45_POST_ADJUST_MM},
  {2, "out135", &TURNS_2000[5], T2000_OUT135_OMEGA_DEG_S, T2000_OUT135_PRE_ADJUST_MM, T2000_OUT135_POST_ADJUST_MM},
  {2, "v90", &TURNS_2000[6], T2000_V90_OMEGA_DEG_S, T2000_V90_PRE_ADJUST_MM, T2000_V90_POST_ADJUST_MM},
  {3, "big90", &TURNS_2400[0], T2400_BIG90_OMEGA_DEG_S, T2400_BIG90_PRE_ADJUST_MM, T2400_BIG90_POST_ADJUST_MM},
  {3, "big180", &TURNS_2400[1], T2400_BIG180_OMEGA_DEG_S, T2400_BIG180_PRE_ADJUST_MM, T2400_BIG180_POST_ADJUST_MM},
  {3, "in45", &TURNS_2400[2], T2400_IN45_OMEGA_DEG_S, T2400_IN45_PRE_ADJUST_MM, T2400_IN45_POST_ADJUST_MM},
  {3, "in135", &TURNS_2400[3], T2400_IN135_OMEGA_DEG_S, T2400_IN135_PRE_ADJUST_MM, T2400_IN135_POST_ADJUST_MM},
  {3, "out45", &TURNS_2400[4], T2400_OUT45_OMEGA_DEG_S, T2400_OUT45_PRE_ADJUST_MM, T2400_OUT45_POST_ADJUST_MM},
  {3, "out135", &TURNS_2400[5], T2400_OUT135_OMEGA_DEG_S, T2400_OUT135_PRE_ADJUST_MM, T2400_OUT135_POST_ADJUST_MM},
  {3, "v90", &TURNS_2400[6], T2400_V90_OMEGA_DEG_S, T2400_V90_PRE_ADJUST_MM, T2400_V90_POST_ADJUST_MM},
  {4, "big90", &TURNS_2800[0], T2800_BIG90_OMEGA_DEG_S, T2800_BIG90_PRE_ADJUST_MM, T2800_BIG90_POST_ADJUST_MM},
  {4, "big180", &TURNS_2800[1], T2800_BIG180_OMEGA_DEG_S, T2800_BIG180_PRE_ADJUST_MM, T2800_BIG180_POST_ADJUST_MM},
  {4, "in45", &TURNS_2800[2], T2800_IN45_OMEGA_DEG_S, T2800_IN45_PRE_ADJUST_MM, T2800_IN45_POST_ADJUST_MM},
  {4, "in135", &TURNS_2800[3], T2800_IN135_OMEGA_DEG_S, T2800_IN135_PRE_ADJUST_MM, T2800_IN135_POST_ADJUST_MM},
  {4, "out45", &TURNS_2800[4], T2800_OUT45_OMEGA_DEG_S, T2800_OUT45_PRE_ADJUST_MM, T2800_OUT45_POST_ADJUST_MM},
  {4, "out135", &TURNS_2800[5], T2800_OUT135_OMEGA_DEG_S, T2800_OUT135_PRE_ADJUST_MM, T2800_OUT135_POST_ADJUST_MM},
  {4, "v90", &TURNS_2800[6], T2800_V90_OMEGA_DEG_S, T2800_V90_PRE_ADJUST_MM, T2800_V90_POST_ADJUST_MM},
  {5, "big90", &TURNS_3200[0], T3200_BIG90_OMEGA_DEG_S, T3200_BIG90_PRE_ADJUST_MM, T3200_BIG90_POST_ADJUST_MM},
  {5, "big180", &TURNS_3200[1], T3200_BIG180_OMEGA_DEG_S, T3200_BIG180_PRE_ADJUST_MM, T3200_BIG180_POST_ADJUST_MM},
  {5, "in45", &TURNS_3200[2], T3200_IN45_OMEGA_DEG_S, T3200_IN45_PRE_ADJUST_MM, T3200_IN45_POST_ADJUST_MM},
  {5, "in135", &TURNS_3200[3], T3200_IN135_OMEGA_DEG_S, T3200_IN135_PRE_ADJUST_MM, T3200_IN135_POST_ADJUST_MM},
  {5, "out45", &TURNS_3200[4], T3200_OUT45_OMEGA_DEG_S, T3200_OUT45_PRE_ADJUST_MM, T3200_OUT45_POST_ADJUST_MM},
  {5, "out135", &TURNS_3200[5], T3200_OUT135_OMEGA_DEG_S, T3200_OUT135_PRE_ADJUST_MM, T3200_OUT135_POST_ADJUST_MM},
  {5, "v90", &TURNS_3200[6], T3200_V90_OMEGA_DEG_S, T3200_V90_PRE_ADJUST_MM, T3200_V90_POST_ADJUST_MM},
};

/* 滑ったスラローム arc と、滑らないスラローム base の差を、出口の向きで見た前のずれ（+ なら手前）と横のずれ（+ なら左）にする。
 * 差は始めた向き（前・左）で出るので、曲がった角度 angle_deg だけ回して、出口の向きの前・左にする */
static void exit_error(arc_t arc, arc_t base, float angle_deg, float *gap_mm, float *shift_mm)
{
  float angle_rad = angle_deg * PI_F / 180.0f;
  float forward_mm = arc.forward_mm - base.forward_mm;
  float left_mm = arc.left_mm - base.left_mm;
  float exit_forward_mm = forward_mm * cosf(angle_rad) + left_mm * sinf(angle_rad);
  float exit_left_mm = -forward_mm * sinf(angle_rad) + left_mm * cosf(angle_rad);
  *gap_mm = -exit_forward_mm;  /* 前へ足りない分。TURN_EXIT の front_gap_mm と同じ向き */
  *shift_mm = exit_left_mm;
}

/* --slip-table：表を Python の形で出す（tools/turn_slip_table.py にそのまま書く）。
 * ターンの形の値と、確かめ用の答え（CHECK_CREEP・CHECK_SLIP を入れたときの出口のずれ）を出す。
 * tools/turn_slip.py は、同じスラロームを Python で計算し直して、この答えと合うかを確かめる（make test） */
static int slip_table(void)
{
  printf("\"\"\"turn_slip_table.py — 組ごと・ターンごとのターンの形と、滑りの計算の確かめ用の答え\n\n");
  printf("test/test_turn.c --slip-table が作った（手で直さない）。config/turn_params.h を変えたら、test/ で\n");
  printf("make turn_slip_table を走らせて作り直す（make test は、作り直し忘れを見つけると失敗する）。\n");
  printf("使うのは tools/turn_slip.py（中身の意味は test/test_turn.c の「■ 2 つの滑りの表」）。\n");
  printf("\"\"\"\n\n");
  printf("CHECK_CREEP = %.6f   # 確かめ用に入れた空回りの係数\n", CHECK_CREEP);
  printf("CHECK_SLIP = %.6f    # 確かめ用に入れた横すべりの係数 [rad/(mm/s²)]\n\n", CHECK_SLIP);
  printf("# 組 set のターン key: config/turn_params.h の名前の頭、角度 [deg]、速さ [mm/s]、最高角速度 [deg/s]、角加速度 [deg/s²]、\n");
  printf("# 実機で足した前距離・後距離（*_ADJUST_MM）、確かめ用の係数を入れたときの前のずれ・横のずれ [mm]（本物の ctrl/trajectory.c で計算）\n");
  printf("TURNS = [\n");
  for (int i = 0; i < SLIP_ENTRY_COUNT; i++) {
    const slip_entry_t *entry = &SLIP_ENTRIES[i];
    const turn_shape_t *shape = entry->shape;
    arc_t base = simulate_arc_with_slip(shape->angle_deg, shape->speed_mm_s, entry->omega_deg_s, shape->alpha_deg_s2, 0.0f, 0.0f);
    arc_t slipped = simulate_arc_with_slip(shape->angle_deg, shape->speed_mm_s, entry->omega_deg_s, shape->alpha_deg_s2,
                                           CHECK_CREEP, CHECK_SLIP);
    float check_gap_mm;
    float check_shift_mm;
    exit_error(slipped, base, shape->angle_deg, &check_gap_mm, &check_shift_mm);
    printf("    {'set': %d, 'key': '%s', 'prefix': '%s', 'angle_deg': %.1f, 'speed_mm_s': %.1f,\n",
           entry->set, entry->key, shape->prefix, shape->angle_deg, shape->speed_mm_s);
    printf("     'omega_deg_s': %.2f, 'alpha_deg_s2': %.1f, 'pre_adjust_mm': %.2f, 'post_adjust_mm': %.2f,\n",
           entry->omega_deg_s, shape->alpha_deg_s2, entry->pre_adjust_mm, entry->post_adjust_mm);
    printf("     'check_gap_mm': %.3f, 'check_shift_mm': %.3f},\n", check_gap_mm, check_shift_mm);
  }
  printf("]\n");
  return 0;
}

/* 本物の ctrl/trajectory.c で、速さ ratio 倍(最高角速度 ratio 倍・角加速度 ratio² 倍)・滑りの係数 creep・slip で曲がったときの
 * 出口のずれを打ち消す、前距離・後距離に足す分を求める(ctrl/turn_slip.c の 4 と同じ式) */
static void exact_slip_offsets(const slip_entry_t *entry, float ratio, float creep, float slip, float *pre_mm, float *post_mm)
{
  const turn_shape_t *shape = entry->shape;
  float speed_mm_s = shape->speed_mm_s * ratio;
  float omega_deg_s = entry->omega_deg_s * ratio;
  float alpha_deg_s2 = shape->alpha_deg_s2 * ratio * ratio;
  arc_t base = simulate_arc_with_slip(shape->angle_deg, speed_mm_s, omega_deg_s, alpha_deg_s2, 0.0f, 0.0f);
  arc_t slipped = simulate_arc_with_slip(shape->angle_deg, speed_mm_s, omega_deg_s, alpha_deg_s2, creep, slip);
  float gap_mm;
  float shift_mm;
  exit_error(slipped, base, shape->angle_deg, &gap_mm, &shift_mm);
  float angle_rad = shape->angle_deg * PI_F / 180.0f;
  *pre_mm = 0.0f;
  if (fabsf(sinf(angle_rad)) > 0.1f) {
    *pre_mm = shift_mm / sinf(angle_rad);
  }
  *post_mm = gap_mm - *pre_mm * cosf(angle_rad);
}

/* 機体の ctrl/turn_slip.c が、本物の ctrl/trajectory.c を使った計算と同じ前距離・後距離を出すか(35 個、±0.05mm) */
static void check_firmware_slip(void)
{
  float worst_mm = 0.0f;
  for (int i = 0; i < SLIP_ENTRY_COUNT; i++) {
    const slip_entry_t *entry = &SLIP_ENTRIES[i];
    float exact_pre_mm;
    float exact_post_mm;
    float pre_mm;
    float post_mm;
    exact_slip_offsets(entry, 1.0f, CHECK_CREEP, CHECK_SLIP, &exact_pre_mm, &exact_post_mm);
    turn_slip_offsets(entry->shape->angle_deg, entry->shape->speed_mm_s, entry->omega_deg_s, entry->shape->alpha_deg_s2,
                      CHECK_CREEP, CHECK_SLIP, &pre_mm, &post_mm);
    float miss_mm = fabsf(pre_mm - exact_pre_mm);
    if (fabsf(post_mm - exact_post_mm) > miss_mm) {
      miss_mm = fabsf(post_mm - exact_post_mm);
    }
    if (miss_mm > worst_mm) {
      worst_mm = miss_mm;
    }
  }
  printf("  35 個のターンで、ctrl/turn_slip.c と ctrl/trajectory.c の計算の差はいちばん大きくて %.3fmm\n", worst_mm);
  check(worst_mm < 0.05f, "ctrl/turn_slip.c は ctrl/trajectory.c と同じ前距離・後距離を出す(±0.05mm)");
}

/* 遅く入ったターン(速さ ratio 倍)で、機体が表から引く足す分(ctrl/turn_slip.c の turn_slip_from_table())が合うか */
static void check_slow_slip(const slip_entry_t *entry, float ratio)
{
  float exact_pre_mm;
  float exact_post_mm;
  exact_slip_offsets(entry, ratio, CHECK_CREEP, CHECK_SLIP, &exact_pre_mm, &exact_post_mm);
  turn_slip_table_t table;
  turn_slip_make_table(entry->shape->angle_deg, entry->shape->speed_mm_s, entry->omega_deg_s, entry->shape->alpha_deg_s2,
                       CHECK_CREEP, CHECK_SLIP, &table);
  float table_pre_mm;
  float table_post_mm;
  turn_slip_from_table(&table, ratio, &table_pre_mm, &table_post_mm);
  printf("  組 %d %-7s 速さ %.2f 倍：前 %6.2f（表 %6.2f）・後 %6.2f（表 %6.2f）mm\n", entry->set, entry->key, ratio,
         exact_pre_mm, table_pre_mm, exact_post_mm, table_post_mm);
  check(fabsf(exact_pre_mm - table_pre_mm) < 0.2f && fabsf(exact_post_mm - table_post_mm) < 0.2f,
        "遅く入ったターンの滑りの分を、表から引ける(±0.2mm)");
}

int main(int argc, char *argv[])
{
  if (argc >= 2 && strcmp(argv[1], "--slip-table") == 0) {
    return slip_table();
  }
  if (argc >= 2 && strcmp(argv[1], "--calc") == 0) {
    return calculate();
  }
  if (argc >= 2 && strcmp(argv[1], "--slip") == 0) {
    return slip();
  }

  printf("[1] 最短走行のターン（config/turn_params.h の値。ターンごとの速さで）\n");
  check_turn(&TURNS[0], BIG90_OMEGA_DEG_S, BIG90_PRE_MM, BIG90_POST_MM);
  check_turn(&TURNS[1], BIG180_OMEGA_DEG_S, BIG180_PRE_MM, BIG180_POST_MM);
  check_turn(&TURNS[2], IN45_OMEGA_DEG_S, IN45_PRE_MM, IN45_POST_MM);
  check_turn(&TURNS[3], IN135_OMEGA_DEG_S, IN135_PRE_MM, IN135_POST_MM);
  check_turn(&TURNS[4], OUT45_OMEGA_DEG_S, OUT45_PRE_MM, OUT45_POST_MM);
  check_turn(&TURNS[5], OUT135_OMEGA_DEG_S, OUT135_PRE_MM, OUT135_POST_MM);
  check_turn(&TURNS[6], V90_OMEGA_DEG_S, V90_PRE_MM, V90_POST_MM);

  printf("[1b] 組 2（7 つとも 2000mm/s。config/turn_params.h の T2000_…）\n");
  check_turn(&TURNS_2000[0], T2000_BIG90_OMEGA_DEG_S, T2000_BIG90_PRE_MM, T2000_BIG90_POST_MM);
  check_turn(&TURNS_2000[1], T2000_BIG180_OMEGA_DEG_S, T2000_BIG180_PRE_MM, T2000_BIG180_POST_MM);
  check_turn(&TURNS_2000[2], T2000_IN45_OMEGA_DEG_S, T2000_IN45_PRE_MM, T2000_IN45_POST_MM);
  check_turn(&TURNS_2000[3], T2000_IN135_OMEGA_DEG_S, T2000_IN135_PRE_MM, T2000_IN135_POST_MM);
  check_turn(&TURNS_2000[4], T2000_OUT45_OMEGA_DEG_S, T2000_OUT45_PRE_MM, T2000_OUT45_POST_MM);
  check_turn(&TURNS_2000[5], T2000_OUT135_OMEGA_DEG_S, T2000_OUT135_PRE_MM, T2000_OUT135_POST_MM);
  check_turn(&TURNS_2000[6], T2000_V90_OMEGA_DEG_S, T2000_V90_PRE_MM, T2000_V90_POST_MM);

  printf("[1c] 組 3（7 つとも 2400mm/s。config/turn_params.h の T2400_…）\n");
  check_turn(&TURNS_2400[0], T2400_BIG90_OMEGA_DEG_S, T2400_BIG90_PRE_MM, T2400_BIG90_POST_MM);
  check_turn(&TURNS_2400[1], T2400_BIG180_OMEGA_DEG_S, T2400_BIG180_PRE_MM, T2400_BIG180_POST_MM);
  check_turn(&TURNS_2400[2], T2400_IN45_OMEGA_DEG_S, T2400_IN45_PRE_MM, T2400_IN45_POST_MM);
  check_turn(&TURNS_2400[3], T2400_IN135_OMEGA_DEG_S, T2400_IN135_PRE_MM, T2400_IN135_POST_MM);
  check_turn(&TURNS_2400[4], T2400_OUT45_OMEGA_DEG_S, T2400_OUT45_PRE_MM, T2400_OUT45_POST_MM);
  check_turn(&TURNS_2400[5], T2400_OUT135_OMEGA_DEG_S, T2400_OUT135_PRE_MM, T2400_OUT135_POST_MM);
  check_turn(&TURNS_2400[6], T2400_V90_OMEGA_DEG_S, T2400_V90_PRE_MM, T2400_V90_POST_MM);

  printf("[1d] 組 4（7 つとも 2800mm/s。config/turn_params.h の T2800_…）\n");
  check_turn(&TURNS_2800[0], T2800_BIG90_OMEGA_DEG_S, T2800_BIG90_PRE_MM, T2800_BIG90_POST_MM);
  check_turn(&TURNS_2800[1], T2800_BIG180_OMEGA_DEG_S, T2800_BIG180_PRE_MM, T2800_BIG180_POST_MM);
  check_turn(&TURNS_2800[2], T2800_IN45_OMEGA_DEG_S, T2800_IN45_PRE_MM, T2800_IN45_POST_MM);
  check_turn(&TURNS_2800[3], T2800_IN135_OMEGA_DEG_S, T2800_IN135_PRE_MM, T2800_IN135_POST_MM);
  check_turn(&TURNS_2800[4], T2800_OUT45_OMEGA_DEG_S, T2800_OUT45_PRE_MM, T2800_OUT45_POST_MM);
  check_turn(&TURNS_2800[5], T2800_OUT135_OMEGA_DEG_S, T2800_OUT135_PRE_MM, T2800_OUT135_POST_MM);
  check_turn(&TURNS_2800[6], T2800_V90_OMEGA_DEG_S, T2800_V90_PRE_MM, T2800_V90_POST_MM);

  printf("[1e] 組 5（7 つとも 3200mm/s。config/turn_params.h の T3200_…）\n");
  check_turn(&TURNS_3200[0], T3200_BIG90_OMEGA_DEG_S, T3200_BIG90_PRE_MM, T3200_BIG90_POST_MM);
  check_turn(&TURNS_3200[1], T3200_BIG180_OMEGA_DEG_S, T3200_BIG180_PRE_MM, T3200_BIG180_POST_MM);
  check_turn(&TURNS_3200[2], T3200_IN45_OMEGA_DEG_S, T3200_IN45_PRE_MM, T3200_IN45_POST_MM);
  check_turn(&TURNS_3200[3], T3200_IN135_OMEGA_DEG_S, T3200_IN135_PRE_MM, T3200_IN135_POST_MM);
  check_turn(&TURNS_3200[4], T3200_OUT45_OMEGA_DEG_S, T3200_OUT45_PRE_MM, T3200_OUT45_POST_MM);
  check_turn(&TURNS_3200[5], T3200_OUT135_OMEGA_DEG_S, T3200_OUT135_PRE_MM, T3200_OUT135_POST_MM);
  check_turn(&TURNS_3200[6], T3200_V90_OMEGA_DEG_S, T3200_V90_PRE_MM, T3200_V90_POST_MM);

  printf("[1f] 機体の滑りの計算（ctrl/turn_slip.c。空回り %.0e・横すべり %.0e を入れて）\n", CHECK_CREEP, CHECK_SLIP);
  check_firmware_slip();
  check_slow_slip(&SLIP_ENTRIES[0], 0.75f);
  check_slow_slip(&SLIP_ENTRIES[0], 0.5f);
  check_slow_slip(&SLIP_ENTRIES[1], 0.5f);
  check_slow_slip(&SLIP_ENTRIES[3], 0.6f);
  check_slow_slip(&SLIP_ENTRIES[28], 0.5f);
  check_slow_slip(&SLIP_ENTRIES[28], 0.3f);
  check_slow_slip(&SLIP_ENTRIES[34], 0.8f);
  check_slow_slip(&SLIP_ENTRIES[28], 1.0f);

  printf("[2] 遅く入ったターン（速さ k 倍、最高角速度 k 倍、角加速度 k² 倍）\n");
  check_slow_turn(&TURNS[0], BIG90_OMEGA_DEG_S, 0.5f);
  check_slow_turn(&TURNS[2], IN45_OMEGA_DEG_S, 0.4f);
  check_slow_turn(&TURNS[3], IN135_OMEGA_DEG_S, 0.6f);
  check_slow_turn(&TURNS_2000[0], T2000_BIG90_OMEGA_DEG_S, 0.5f);
  check_slow_turn(&TURNS_3200[0], T3200_BIG90_OMEGA_DEG_S, 0.5f);

  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗 %d 件\n", s_fail_count);
  return 1;
}
