"""turn_slip.py — ターンの滑りの計算(2026-11-30)。tools/tune.py の fit が使う

大回り 90° と 180° を実機で走らせて測った出口のずれから、2 つの滑りの係数を決め、ほかのターン(組ごと)の
前距離・後距離に足す分を計算する。考え方は test/test_turn.c の「■ 2 つの滑りの表」:
  空回り(ToraNeko):  床の上の速さ = 速さ × (1 − 空回りの係数 × 横向きの加速度)        … 小さく回る(内側を走る)
  横すべり(KOGUMA): 進む向き = 機体の向き − 横すべりの係数 × 横向きの加速度 [rad]     … 外へふくらむ
  横向きの加速度 = 速さ × 角速度。どちらの係数も、ターンの速さ・形が違っても同じと考える。

ターンの形(組ごと・ターンごとの速さ・最高角速度・角加速度)は turn_slip_table.py(test/test_turn.c --slip-table が作る)。
スラロームは ctrl/trajectory.c と同じ手順で、ここで計算し直す(係数が大きいと、ずれが係数に比例しなくなるため)。
同じになっているかは `python3 turn_slip.py --check` で確かめる(表の確かめ用の答えと 0.05mm まで合うか。make test でも走る)。

ずれの向き(TURN_EXIT と同じ。docs/log.md の 5.1):
  gap   前のずれ [mm]。+ なら手前で止まる
  shift 横のずれ [mm]。+ なら左
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import turn_slip_table   # noqa: E402  同じフォルダの表

CTRL_PERIOD_S = 1.0 / 4000.0    # 制御周期 [s](App/config/robot_params.h の CTRL_PERIOD_S)
CHECK_LIMIT_MM = 0.05           # --check で、C の答えとのちがいをここまで許す [mm]
STEP_CREEP = 0.000001           # 係数を決めるときに、少しだけ動かす量(空回り)
STEP_SLIP = 0.000001            # 同じく(横すべり) [rad/(mm/s²)]
FIT_ROUNDS = 10                 # 係数を決めるときに、近づけ直す回数の上限


def find_turn(turn_set, key):
    """組 turn_set のターン key の表の行を返す(なければ None)"""
    for row in turn_slip_table.TURNS:
        if row['set'] == turn_set and row['key'] == key:
            return row
    return None


def simulate_arc(row, creep, slip):
    """スラロームを 1 回計算して、進んだ位置 (前 [mm], 左 [mm]) を返す(始めた向きで見る)。
    ctrl/trajectory.c の trajectory_start_slalom()・trajectory_update() と同じ手順で、角速度を台形に変える:
      1. 残りの角度で止まりきれなくなったら、残りの角度でちょうど 0 になる角速度にする(減速)
      2. そうでなく、最高角速度まで余裕があれば、角加速度ぶん速くする(加速)
      3. そうでなければ、最高角速度のまま
      4. 角速度ぶん角度を進め、決めた角度に着いたら終わり(角速度は 0)
    そのあと、test/test_turn.c の simulate_arc_with_slip() と同じに、滑りを入れて位置を足す"""
    goal_deg = row['angle_deg']
    speed_mm_s = row['speed_mm_s']
    max_omega_deg_s = row['omega_deg_s']
    alpha_deg_s2 = row['alpha_deg_s2']
    angle_deg = 0.0
    omega_deg_s = 0.0
    forward_mm = 0.0
    left_mm = 0.0
    while True:
        remaining_deg = goal_deg - angle_deg
        braking_deg = omega_deg_s * omega_deg_s / (2.0 * alpha_deg_s2)
        if remaining_deg <= braking_deg:
            omega_deg_s = math.sqrt(2.0 * alpha_deg_s2 * remaining_deg)
        elif omega_deg_s + alpha_deg_s2 * CTRL_PERIOD_S <= max_omega_deg_s:
            omega_deg_s = omega_deg_s + alpha_deg_s2 * CTRL_PERIOD_S
        else:
            omega_deg_s = max_omega_deg_s
        angle_deg = angle_deg + omega_deg_s * CTRL_PERIOD_S
        done = False
        if angle_deg >= goal_deg:
            angle_deg = goal_deg
            omega_deg_s = 0.0
            done = True
        lateral_accel_mm_s2 = speed_mm_s * math.radians(omega_deg_s)   # 横向きの加速度 = 速さ × 角速度
        ground_speed_mm_s = speed_mm_s * (1.0 - creep * lateral_accel_mm_s2)
        move_rad = math.radians(angle_deg) - slip * lateral_accel_mm_s2   # 左に曲がるので、外(右)へずれる
        forward_mm = forward_mm + ground_speed_mm_s * math.cos(move_rad) * CTRL_PERIOD_S
        left_mm = left_mm + ground_speed_mm_s * math.sin(move_rad) * CTRL_PERIOD_S
        if done:
            return forward_mm, left_mm


def exit_error(row, creep, slip):
    """滑りの係数 creep・slip のときの、出口のずれ (gap, shift) [mm] を返す(滑らないときとの差を、出口の向きで見る)"""
    base_forward_mm, base_left_mm = simulate_arc(row, 0.0, 0.0)
    forward_mm, left_mm = simulate_arc(row, creep, slip)
    angle_rad = math.radians(row['angle_deg'])
    delta_forward_mm = forward_mm - base_forward_mm
    delta_left_mm = left_mm - base_left_mm
    exit_forward_mm = delta_forward_mm * math.cos(angle_rad) + delta_left_mm * math.sin(angle_rad)
    exit_left_mm = -delta_forward_mm * math.sin(angle_rad) + delta_left_mm * math.cos(angle_rad)
    return -exit_forward_mm, exit_left_mm


def offsets_to_cancel(row, gap_mm, shift_mm):
    """出口のずれ (gap, shift) を打ち消す、前距離・後距離に足す分 (前, 後) [mm] を返す(tools/tune.py の先頭のコメントの式)。
    180° は、横のずれを前距離・後距離では直せないので、前距離は 0 にする"""
    angle_rad = math.radians(row['angle_deg'])
    pre_mm = 0.0
    if abs(math.sin(angle_rad)) > 0.1:
        pre_mm = shift_mm / math.sin(angle_rad)
    post_mm = gap_mm - pre_mm * math.cos(angle_rad)
    return pre_mm, post_mm


def solve_2x2(a11, a12, a22, b1, b2):
    """左右対称の 2 行 2 列の式 [a11 a12; a12 a22] [x; y] = [b1; b2] を解く。解けなければ (0, 0)"""
    determinant = a11 * a22 - a12 * a12
    if abs(determinant) < 1e-12:
        return 0.0, 0.0
    x = (a22 * b1 - a12 * b2) / determinant
    y = (a11 * b2 - a12 * b1) / determinant
    return x, y


def model_values(measurements, creep, slip):
    """measurements の 1 つずつについて、係数 creep・slip で計算したずれを返す(測ったものと同じ並び)"""
    values = []
    for item in measurements:
        gap_mm, shift_mm = exit_error(item['row'], creep, slip)
        if item['kind'] == 'gap':
            values.append(gap_mm)
        else:
            values.append(shift_mm)
    return values


def fit(measurements):
    """測ったずれに、いちばん合う 2 つの係数を決める(最小 2 乗。ガウス・ニュートン法)。
    measurements: [{'row': 表の行, 'kind': 'gap' か 'shift', 'value': 測ったずれ [mm](足した分を引き戻したもの)}, …]
    戻り値: (空回りの係数, 横すべりの係数, [計算 − 測った, …])
      1. 係数を少しだけ動かして、それぞれのずれがどれだけ変わるか(傾き)を求める
      2. 「計算 − 測った」の 2 乗の和が小さくなる向きに、係数を動かす(2 行 2 列の式を解く)
      3. 動かす量が小さくなるまで、1・2 をくり返す(係数が大きいと比例しないので、1 回では決まらない)"""
    creep = 0.0
    slip = 0.0
    for round_number in range(FIT_ROUNDS):
        now = model_values(measurements, creep, slip)
        moved_creep = model_values(measurements, creep + STEP_CREEP, slip)
        moved_slip = model_values(measurements, creep, slip + STEP_SLIP)
        a11 = 0.0
        a12 = 0.0
        a22 = 0.0
        b1 = 0.0
        b2 = 0.0
        for i in range(len(measurements)):
            slope_creep = (moved_creep[i] - now[i]) / STEP_CREEP
            slope_slip = (moved_slip[i] - now[i]) / STEP_SLIP
            miss_mm = measurements[i]['value'] - now[i]
            a11 = a11 + slope_creep * slope_creep
            a12 = a12 + slope_creep * slope_slip
            a22 = a22 + slope_slip * slope_slip
            b1 = b1 + slope_creep * miss_mm
            b2 = b2 + slope_slip * miss_mm
        step_creep, step_slip = solve_2x2(a11, a12, a22, b1, b2)
        creep = creep + step_creep
        slip = slip + step_slip
        if abs(step_creep) < STEP_CREEP * 0.001 and abs(step_slip) < STEP_SLIP * 0.001:
            break
    final = model_values(measurements, creep, slip)
    misses = []
    for i in range(len(measurements)):
        misses.append(final[i] - measurements[i]['value'])
    return creep, slip, misses


def check():
    """表の確かめ用の答え(本物の ctrl/trajectory.c で計算したもの)と、ここの計算が合うかを見る"""
    worst_mm = 0.0
    for row in turn_slip_table.TURNS:
        gap_mm, shift_mm = exit_error(row, turn_slip_table.CHECK_CREEP, turn_slip_table.CHECK_SLIP)
        miss_mm = max(abs(gap_mm - row['check_gap_mm']), abs(shift_mm - row['check_shift_mm']))
        if miss_mm > worst_mm:
            worst_mm = miss_mm
        if miss_mm > CHECK_LIMIT_MM:
            print(f'  失敗: 組 {row["set"]} {row["key"]}: Python {gap_mm:.3f}・{shift_mm:.3f}mm、C {row["check_gap_mm"]:.3f}・{row["check_shift_mm"]:.3f}mm')
    print(f'turn_slip.py: {len(turn_slip_table.TURNS)} 個のターンで、C(ctrl/trajectory.c)との差はいちばん大きくて {worst_mm:.3f}mm')
    if worst_mm > CHECK_LIMIT_MM:
        print('失敗あり(ctrl/trajectory.c のスラロームの手順と、ここの simulate_arc() がちがう)')
        return False
    print('すべて成功')
    return True


if __name__ == '__main__':
    if len(sys.argv) >= 2 and sys.argv[1] == '--check':
        if not check():
            sys.exit(1)
    else:
        print(__doc__)
