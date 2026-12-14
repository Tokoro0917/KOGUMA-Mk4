"""最短走行のターンの形を、速さごとに決める(2026-12-14、ユーザー「ターンの形を計算して」)。

勝つ相手(docs/spec.md の「勝つ相手」)と同じ速さ(大回り 90° 3.5 m/s など)で曲がれるかを、
  - 横向きの加速度(速さ × 角速度)が、滑らない限界(吸引の力で決まる)に収まるか
  - ターンの入りの外側のモーターの電流(角加速度で決まる)が、MP6551 の 5A に収まるか
  - 外側のモーターにかかる電圧が、電池の電圧に収まるか
で調べる。

ターンの形はファームウェア(ctrl/trajectory.c のスラローム、test/test_turn.c --calc)と同じ:
  前距離(まっすぐ)→ スラローム(速さは一定、角速度は台形: 角加速度 α で上げ、最高角速度で回り、α で下げる)→ 後距離
  終わりの位置・向きは迷路の形で決まる(test_turn.c の TURNS の表)。最高角速度は、前距離・後距離の短いほうが 6mm に
  なるように決める(大回り 180° は、横の幅がちょうど 180mm になるように。前距離・後距離は 21mm)。
角加速度 α を小さくすると(曲がり始めをゆるやかに長くすると)、入りの電流は下がるが、同じ所に収めるために最高角速度が
上がり、横向きの加速度が増える。この 2 つの釣り合いで α を選ぶ。

電流: 角加速度 α を出すには、外側の車輪を前へ・内側を後ろへ F = 有効慣性モーメント × α ÷ トレッド の力で押す。
  外側のモーターの電流 = F × タイヤの半径 ÷ (Kt × ギア比)。回る部品(車輪・ロータ)の慣性も入れる(t24_performance.py)。
  摩擦・ドライバの損失・電池の電圧の下がりは入れていない。

使い方(リポジトリの一番上で): python3 docs/calc/t24_turn_shape.py [--mass 0.0565] [--iz 270] [--suction 600] [--max]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t24_performance as tp

D2R = math.pi / 180
CELL = 180.0          # 1 区画 [mm]
HALF = 90.0
SQ2 = math.sqrt(2)
MARGIN_MM = 6.0       # 前距離・後距離の短いほう(test_turn.c の TURN_MARGIN_MM)
BIG180_STRAIGHT_MM = 21.0
I_MAX_A = 5.0         # MP6551 の上限
GRIP_USE = 0.8        # 滑らない限界のうち、使ってよい割合(余裕 2 割)
DUTY_MAX = 0.95       # 外側のモーターの電圧 ÷ 電池の電圧 の上限

# 名前、曲がる角度、終わりの位置(左へ、前へ)[mm]、相手の PRM0・PRM3 の速さ [m/s]
TURNS = [
    ('大回り 90°',   90,  CELL, CELL, 3.0, 3.5),
    ('大回り 180°',  180, CELL, 0.0, 2.8, 3.3),
    ('斜め入り 45°', 45,  HALF, CELL, 2.6, 3.2),
    ('斜め入り 135°', 135, CELL, HALF, 2.6, 3.2),
    ('斜め出 45°',   45,  HALF / SQ2, 3 * HALF / SQ2, 2.8, 3.4),
    ('斜め出 135°',  135, 3 * HALF / SQ2, HALF / SQ2, 2.6, 3.2),
    ('V90°',         90,  CELL / SQ2, CELL / SQ2, 2.4, 3.0),
]


def slalom(angle_deg, v_mm_s, w_deg_s, a_deg_s2, dt=5e-5):
    """スラロームで進む位置(前へ、左へ)[mm]。角速度は台形(角加速度 a で w まで上げ、回り、a で下げる)"""
    th_end = angle_deg * D2R
    w_max = w_deg_s * D2R
    a = a_deg_s2 * D2R
    t_ramp = w_max / a
    th_ramp = w_max * t_ramp / 2
    t_hold = (th_end - 2 * th_ramp) / w_max
    t_all = 2 * t_ramp + t_hold
    x = 0.0
    y = 0.0
    th = 0.0
    t = 0.0
    while t < t_all:
        if t < t_ramp:
            w = a * t
        elif t < t_ramp + t_hold:
            w = w_max
        else:
            w = w_max - a * (t - t_ramp - t_hold)
        th = th + w * dt
        x = x + v_mm_s * math.cos(th) * dt
        y = y + v_mm_s * math.sin(th) * dt
        t = t + dt
    return x, y


def straights(angle_deg, left_mm, fwd_mm, sx, sy):
    """終わりの位置に合う前距離 d1・後距離 d2 [mm](前距離は始めの向き、後距離は曲がったあとの向き)"""
    th = angle_deg * D2R
    # d1 × (1, 0) + d2 × (cos th, sin th) = (fwd − sx, left − sy)
    d2 = (left_mm - sy) / math.sin(th)
    d1 = fwd_mm - sx - d2 * math.cos(th)
    return d1, d2


def solve_shape(name, angle_deg, left_mm, fwd_mm, v_mm_s, a_deg_s2):
    """角加速度 a のとき、終わりの位置に収まる最高角速度・前距離・後距離。収まらなければ None"""
    w_top = math.sqrt(a_deg_s2 * angle_deg)      # これより上げると台形にならない(三角形)
    if angle_deg == 180:
        # 横の幅 = スラロームの横の位置。幅がちょうど left_mm になる最高角速度を探す(角速度が大きいほど幅は狭い)
        lo = 1.0
        hi = w_top
        for _ in range(30):
            mid = (lo + hi) / 2
            sx, sy = slalom(angle_deg, v_mm_s, mid, a_deg_s2)
            if sy > left_mm:
                lo = mid
            else:
                hi = mid
        sx, sy = slalom(angle_deg, v_mm_s, hi, a_deg_s2)
        if abs(sy - left_mm) > 0.5:
            return None
        return hi, BIG180_STRAIGHT_MM, BIG180_STRAIGHT_MM
    # 前距離・後距離の短いほうが MARGIN_MM になる最高角速度を探す(角速度が大きいほど小さく回り、まっすぐが長い)
    def shorter(w):
        sx, sy = slalom(angle_deg, v_mm_s, w, a_deg_s2)
        d1, d2 = straights(angle_deg, left_mm, fwd_mm, sx, sy)
        return min(d1, d2), d1, d2
    lo = 1.0
    hi = w_top
    if shorter(hi)[0] < MARGIN_MM:
        return None      # いちばん小さく回っても収まらない
    for _ in range(30):
        mid = (lo + hi) / 2
        if shorter(mid)[0] < MARGIN_MM:
            lo = mid
        else:
            hi = mid
    m, d1, d2 = shorter(hi)
    return hi, d1, d2


def evaluate(p, v, w_deg_s, a_deg_s2):
    """横向きの加速度 [m/s²]、外側のモーターの電流 [A]、外側の電圧の割合(入りで角加速度がいちばん大きく、角速度も最高になる所)"""
    dc = p['dc']
    w = w_deg_s * D2R
    a = a_deg_s2 * D2R
    lat = v * w
    force = p['Iz_eff'] * a / dc['T']
    i_out = force * dc['r'] / (dc['Kt'] * dc['G'])
    v_out = v + w * dc['T'] / 2
    duty = (i_out * dc['R'] + dc['Ke'] * dc['G'] * v_out / dc['r']) / dc['V']
    return lat, i_out, duty


def alpha_same_shape(v):
    """ファームウェアの決まり(config/turn_params.h): 角加速度 = 10000 × (速さ [m/s])² [deg/s²]。
    速さが変わっても、ターンの形(最高角速度 ÷ 速さ)が同じになる"""
    return 10000.0 * v * v


def alpha_current_limit(p):
    """外側のモーターの電流がちょうど I_MAX_A になる角加速度 [deg/s²](これより大きくできない)"""
    dc = p['dc']
    force = I_MAX_A * dc['Kt'] * dc['G'] / dc['r']
    a_rad = force * dc['T'] / p['Iz_eff']
    return a_rad / D2R


def shape(p, turn, v, a_deg, lat_max):
    """速さ v [m/s]・角加速度 a_deg のときのターンの形と、決まりに収まるか。形が作れなければ None
    (角加速度が大きいほど、曲がり始めが短くなり、最高角速度が下がって、横の加速度が小さくなる)"""
    name, ang, left, fwd, _, _ = turn
    s = solve_shape(name, ang, left, fwd, v * 1000, a_deg)
    if s is None:
        return None
    w, d1, d2 = s
    lat, i_out, duty = evaluate(p, v, w, a_deg)
    ok = i_out <= I_MAX_A + 1e-6 and duty <= DUTY_MAX and lat <= lat_max
    return dict(a=a_deg, w=w, d1=d1, d2=d2, lat=lat, i=i_out, duty=duty, ok=ok)


def max_speed(p, turn, lat_max, rule):
    """決まりに収まって曲がれるいちばん速い速さ [m/s](0.05 m/s 刻み)。rule は 'same'(同じ形)か 'limit'(5A いっぱい)"""
    v = 2.0
    last = None
    while v < 6.0:
        if rule == 'same':
            a_deg = alpha_same_shape(v)
        else:
            a_deg = alpha_current_limit(p)
        b = shape(p, turn, v, a_deg, lat_max)
        if b is None or not b['ok']:
            break
        last = (v, b)
        v = round(v + 0.05, 2)
    return last


def print_row(label, v, b, extra=''):
    """1 行を表の形で出す(extra は行の最後に足す文字)"""
    if b is None:
        print(f'{label} | {v:.2f} | 形が作れない')
        return
    mark = 'OK'
    if not b['ok']:
        mark = '× 超える'
    print(f'{label} | {v:.2f} | {b["a"]:.0f} | {b["w"]:.0f} | {b["d1"]:.1f} / {b["d2"]:.1f} | '
          f'{b["lat"]:.0f} | {b["i"]:.2f} | {b["duty"] * 100:.0f}% | {mark}{extra}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--mass', type=float, default=0.0565, help='機体の質量 [kg](2026-12-13 の見積もり 56.5g)')
    ap.add_argument('--iz', type=float, default=270, help='慣性モーメント [g·cm²]')
    ap.add_argument('--suction', type=float, default=600, help='吸引の力 [g]')
    ap.add_argument('--volt', type=float, default=11.1)
    ap.add_argument('--max', action='store_true', help='ターンごとに、曲がれるいちばん速い速さも出す(時間がかかる)')
    arg = ap.parse_args()

    tp.M['now'] = dict(m=arg.mass, Iz=arg.iz * 1e-7, r=0.012, G=71 / 13, T=0.0581, Jw=282e-9)
    p = tp.model('now', arg.volt)
    p['dc']['T'] = 0.0581
    grip = tp.grip(p, arg.suction)
    lat_max = grip * GRIP_USE
    print(f'機体 {arg.mass * 1000:.1f}g・{arg.iz:.0f} g·cm²(回る部品を入れて 有効 {p["Iz_eff"] * 1e7:.0f} g·cm²)、'
          f'吸引 {arg.suction:.0f}g、電池 {arg.volt}V')
    print(f'滑らない限界 {grip:.0f} m/s²(μ {tp.MU:.2f})、使ってよい横の加速度 {lat_max:.0f} m/s²(× {GRIP_USE})、'
          f'電流 {I_MAX_A}A まで、電圧 {DUTY_MAX * 100:.0f}% まで')
    a_lim = alpha_current_limit(p)
    print(f'電流 {I_MAX_A}A になる角加速度 {a_lim:.0f} deg/s²')
    head = 'ターン | 速さ m/s | 角加速度 deg/s² | 最高角速度 deg/s | 前距離 / 後距離 mm | 横の加速度 m/s² | 入りの電流 A | 電圧 | 判定'
    print()
    print('■ 相手の PRM3 の速さ、同じ形の決まり(角加速度 = 10000 × 速さ²、今のファームウェア)')
    print(head)
    for t in TURNS:
        v = t[5]
        print_row(t[0], v, shape(p, t, v, alpha_same_shape(v), lat_max))
    print()
    print(f'■ 相手の PRM3 の速さ、角加速度を電流 {I_MAX_A}A いっぱい({a_lim:.0f} deg/s²)にした形')
    print(head)
    for t in TURNS:
        v = t[5]
        print_row(t[0], v, shape(p, t, v, a_lim, lat_max))
    if arg.max:
        for rule, title in (('same', '同じ形の決まり'), ('limit', f'電流 {I_MAX_A}A いっぱいの角加速度')):
            print()
            print(f'■ ターンごとの、曲がれるいちばん速い速さ({title}。相手の PRM3 と比べる)')
            print(head + ' | 相手 PRM3')
            for t in TURNS:
                r = max_speed(p, t, lat_max, rule)
                if r is None:
                    print(f'{t[0]} | 2.0 m/s でも収まらない')
                    continue
                v, b = r
                print_row(t[0], v, b, f' | {t[5]:.1f}')
