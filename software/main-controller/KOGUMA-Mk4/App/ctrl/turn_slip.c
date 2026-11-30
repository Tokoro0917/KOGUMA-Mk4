/*
 * turn_slip.c
 * ターンの途中の滑りで出口がずれる分を計算し、打ち消す前距離・後距離を出す(MK4 で足した。2026-11-30)
 *
 * 考え方は docs/control.md の「ターン中の滑り」、PC の計算 tools/turn_slip.py と同じ(test/test_turn.c で同じ答えになるかを確かめる)。
 * 滑りは 2 つの式で表す(どちらも、横向きの加速度 = 速さ × 角速度 に比例する):
 *   空回り(ToraNeko):  床の上の速さ = 速さ × (1 − creep × 横向きの加速度)              … 小さく回る(内側を走る)
 *   横すべり(KOGUMA): 進む向き = 機体の向き − slip × 横向きの加速度 [rad]                … 外へふくらむ
 * 係数 creep・slip は、PC の tools/tune.py fit が、大回り 90° と 180° の 2 本の出口のずれから決める(コマンドの slip.creep・slip.angle)。
 *
 * ■ 計算の流れ(turn_slip_offsets())
 *   1. スラロームの角速度を、ctrl/trajectory.c と同じ手順で、制御周期(0.25ms)ずつ台形に変えていく
 *      (trajectory.c は制御が使っている最中なので借りられない。手順だけ同じにして、ここで別に計算する)
 *   2. 1 周期ごとに、滑らないときの位置と、滑ったときの位置を、両方足していく
 *   3. 曲がり終わったら、2 つの位置の差を、出口の向きで見た「前のずれ」と「横のずれ」にする
 *   4. そのずれを打ち消す前距離・後距離を出す(左へ θ 曲がるとき、前距離を d 長くすると出口のあとの道すじは
 *      前へ d × cosθ・左へ −d × sinθ、後距離を d 長くすると前へ d ずれる。tools/tune.py の先頭のコメント)
 *      180° は横のずれを前距離・後距離では直せない(ターンの大きさで決まる)ので、前距離は 0 にして後距離だけ直す
 * 曲がる向きは左として計算する。右は左右を裏返すだけなので、同じ前距離・後距離を使える。
 *
 * ■ 遅く入ったターン(ターンの速さの k 倍で曲がる。ctrl/run.c の fast_turn())
 * 最高角速度 k 倍・角加速度 k² 倍で、同じ形を通る。横向きの加速度は k² 倍、かかる時間は 1/k 倍になるので、
 * 「ターンの速さのまま、係数を k² 倍にして曲がる」のとまったく同じずれになる。
 * ずれは係数に比例しない(速い組で滑りが大きいとき、k² 倍の見積もりでは 1mm 外れた。test/test_turn.c の [1f])ので、
 * 係数を TURN_SLIP_POINT_SCALES(0.25・0.5・0.75・1 倍)にしたときの足す分を先に計算して表にしておき
 * (turn_slip_make_table())、曲がるときに k² のところを、となりの 2 つの点を直線でつないで引く(turn_slip_from_table())。
 *
 * かかる時間: 1 回の計算は 1000〜2500 周期ぶん(1 周期に sinf・cosf が 4 回)。表は 1 つのターンで 4 回、7 つで 28 回の
 * 計算なので 100ms くらいかかる。走り出す前(ctrl/run.c の run_fast_set_turn_set())にまとめて作っておく。
 */
#include "ctrl/turn_slip.h"

#include <math.h>
#include <stdbool.h>

#include "config/robot_params.h"

#define DEG_TO_RAD (3.14159265f / 180.0f)

/* 表の点: 係数にかける倍率(= 速さの倍率 k の 2 乗)。小さい順。先頭のコメントの「■ 遅く入ったターン」 */
static const float TURN_SLIP_POINT_SCALES[TURN_SLIP_POINT_COUNT] = {0.25f, 0.5f, 0.75f, 1.0f};

/* 角度 angle_deg のスラロームを、速さ speed_mm_s・最高角速度 max_omega_deg_s・角加速度 alpha_deg_s2 で曲がるとき、
 * 滑りの係数 creep・slip_rad_per_mm_s2 で出口がずれる分を打ち消すために、前距離・後距離に足す分 [mm] を *pre_mm・*post_mm に入れる
 * (流れは先頭のコメント)。係数が両方 0 なら、どちらも 0 */
void turn_slip_offsets(float angle_deg, float speed_mm_s, float max_omega_deg_s, float alpha_deg_s2,
                       float creep, float slip_rad_per_mm_s2, float *pre_mm, float *post_mm)
{
  *pre_mm = 0.0f;
  *post_mm = 0.0f;
  if ((creep == 0.0f && slip_rad_per_mm_s2 == 0.0f) || angle_deg <= 0.0f || alpha_deg_s2 <= 0.0f) {
    return;
  }

  float turned_deg = 0.0f;       /* ここまで曲がった角度 */
  float omega_deg_s = 0.0f;      /* 今の角速度 */
  float base_forward_mm = 0.0f;  /* 滑らないときの位置(始めた向きで見て、前・左) */
  float base_left_mm = 0.0f;
  float slip_forward_mm = 0.0f;  /* 滑ったときの位置 */
  float slip_left_mm = 0.0f;
  bool done = false;
  while (!done) {
    /* 1. 角速度を決める(ctrl/trajectory.c の update_speed() と同じ順) */
    float remaining_deg = angle_deg - turned_deg;
    float braking_deg = omega_deg_s * omega_deg_s / (2.0f * alpha_deg_s2);  /* 今の角速度から 0 にするのに要る角度 */
    if (remaining_deg <= braking_deg) {
      omega_deg_s = sqrtf(2.0f * alpha_deg_s2 * remaining_deg);  /* 減速: 残りの角度でちょうど 0 になる角速度 */
    } else if (omega_deg_s + alpha_deg_s2 * CTRL_PERIOD_S <= max_omega_deg_s) {
      omega_deg_s = omega_deg_s + alpha_deg_s2 * CTRL_PERIOD_S;  /* 加速 */
    } else {
      omega_deg_s = max_omega_deg_s;                              /* 最高角速度のまま */
    }
    turned_deg = turned_deg + omega_deg_s * CTRL_PERIOD_S;
    if (turned_deg >= angle_deg) {
      turned_deg = angle_deg;  /* 着いた(ctrl/trajectory.c の trajectory_update() と同じ) */
      omega_deg_s = 0.0f;
      done = true;
    }

    /* 2. 滑らないときと、滑ったときの位置を、1 周期ぶん進める */
    float angle_rad = turned_deg * DEG_TO_RAD;
    float lateral_accel_mm_s2 = speed_mm_s * omega_deg_s * DEG_TO_RAD;  /* 横向きの加速度 = 速さ × 角速度 */
    float ground_speed_mm_s = speed_mm_s * (1.0f - creep * lateral_accel_mm_s2);
    float move_rad = angle_rad - slip_rad_per_mm_s2 * lateral_accel_mm_s2;  /* 左に曲がるので、外(右)へずれる */
    base_forward_mm = base_forward_mm + speed_mm_s * cosf(angle_rad) * CTRL_PERIOD_S;
    base_left_mm = base_left_mm + speed_mm_s * sinf(angle_rad) * CTRL_PERIOD_S;
    slip_forward_mm = slip_forward_mm + ground_speed_mm_s * cosf(move_rad) * CTRL_PERIOD_S;
    slip_left_mm = slip_left_mm + ground_speed_mm_s * sinf(move_rad) * CTRL_PERIOD_S;
  }

  /* 3. 差を、出口の向き(angle_deg だけ回した向き)で見た前・左にする */
  float exit_rad = angle_deg * DEG_TO_RAD;
  float delta_forward_mm = slip_forward_mm - base_forward_mm;
  float delta_left_mm = slip_left_mm - base_left_mm;
  float exit_forward_mm = delta_forward_mm * cosf(exit_rad) + delta_left_mm * sinf(exit_rad);
  float exit_left_mm = -delta_forward_mm * sinf(exit_rad) + delta_left_mm * cosf(exit_rad);
  float gap_mm = -exit_forward_mm;  /* 前へ足りない分(+ なら手前で止まる。TURN_EXIT の front_gap_mm と同じ向き) */
  float shift_mm = exit_left_mm;    /* 左へずれた分(TURN_EXIT の left_shift_mm と同じ向き) */

  /* 4. 打ち消す前距離・後距離 */
  float sin_value = sinf(exit_rad);
  if (fabsf(sin_value) > 0.1f) {
    *pre_mm = shift_mm / sin_value;
  }
  *post_mm = gap_mm - *pre_mm * cosf(exit_rad);
}

/* ターンの速さで曲がるときの形の値から、遅く入ったときの分を引くための表を作る(先頭のコメントの「■ 遅く入ったターン」)。
 * 係数を TURN_SLIP_POINT_SCALES 倍したときの、前距離・後距離に足す分を、点ごとに計算する */
void turn_slip_make_table(float angle_deg, float speed_mm_s, float max_omega_deg_s, float alpha_deg_s2,
                          float creep, float slip_rad_per_mm_s2, turn_slip_table_t *table)
{
  for (int i = 0; i < TURN_SLIP_POINT_COUNT; i++) {
    float scale = TURN_SLIP_POINT_SCALES[i];
    turn_slip_offsets(angle_deg, speed_mm_s, max_omega_deg_s, alpha_deg_s2, creep * scale, slip_rad_per_mm_s2 * scale,
                      &table->pre_mm[i], &table->post_mm[i]);
  }
}

/* 表から、ターンの速さの ratio 倍で曲がるときの、前距離・後距離に足す分を引く。
 *   1. ratio の 2 乗(係数にかける倍率)を求める。1 より大きければ 1 にする(ターンの速さより速くは曲がらない)
 *   2. その倍率をはさむ 2 つの点を探し、あいだを直線でつなぐ(いちばん小さい点より下は、倍率 0 で 0 の点とつなぐ) */
void turn_slip_from_table(const turn_slip_table_t *table, float ratio, float *pre_mm, float *post_mm)
{
  float scale = ratio * ratio;
  if (scale > 1.0f) {
    scale = 1.0f;
  }
  *pre_mm = 0.0f;
  *post_mm = 0.0f;
  if (scale <= 0.0f) {
    return;
  }
  float lower_scale = 0.0f;  /* はさむ点の小さいほう(初めは、倍率 0 で足す分 0 の点) */
  float lower_pre_mm = 0.0f;
  float lower_post_mm = 0.0f;
  for (int i = 0; i < TURN_SLIP_POINT_COUNT; i++) {
    float upper_scale = TURN_SLIP_POINT_SCALES[i];
    if (scale <= upper_scale) {
      float ratio_in = (scale - lower_scale) / (upper_scale - lower_scale);  /* 2 つの点のあいだの、どこにいるか(0〜1) */
      *pre_mm = lower_pre_mm + (table->pre_mm[i] - lower_pre_mm) * ratio_in;
      *post_mm = lower_post_mm + (table->post_mm[i] - lower_post_mm) * ratio_in;
      return;
    }
    lower_scale = upper_scale;
    lower_pre_mm = table->pre_mm[i];
    lower_post_mm = table->post_mm[i];
  }
  *pre_mm = lower_pre_mm;  /* ここには来ない(倍率は 1 まで、いちばん大きい点は 1) */
  *post_mm = lower_post_mm;
}
