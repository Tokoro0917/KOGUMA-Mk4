"""tune.py — 最短走行のターンの前距離・後距離を、走らせながら合わせる(2026-11-30。docs/ble.md の 5 章)

PC から `run turn_test <No.> turn.<ターン>.pre_mm=… post_mm=…` を送って 1 回走らせ、機体が止まったところで返す
出口のずれ(#BEGIN TURN_EXIT。docs/log.md の 5.1)から、次の前距離・後距離を計算して、また走らせる。
ずれが GOOD_MM より小さくなるか、決めた回数を走ったら終わる。走らせるたびに、人が機体を置いて、前センサに手をかざして離す。

使い方(software/main-controller で。つなぎ方は mouse.py と同じ。省くと無線):
    python tools/tune.py --port COM5 big90               ← 大回り 90° を合わせる(6 回まで)
    python tools/tune.py big180 --rounds 4                ← 無線で、4 回まで
    python tools/tune.py --port COM5 out45 --set 2        ← 組 2(turn.test_set)で
    python tools/tune.py --port COM5 big90 --save         ← 合ったら set と save で機体に残す
合わせられるのは、区画のまん中で止まるターン(big90・big180・out45・out135。止まる区画の左・右・前に壁を置く。
置き方は App/sys/turn_test.c の「置き方」)。斜めの上で止まるターン(in45・in135・v90)は、壁センサで測れないので合わせられない。

■ 前距離・後距離と、出口のずれ
左へ θ 曲がるターン(turn_test は左だけ)で、
  - 前距離を d 長くすると、ターンが入る向きに d 先で始まるので、出口のあとの道すじが、入る向きに d ずれる。
    出口の向きで見ると、前へ d × cosθ、左へ −d × sinθ(左に曲がるので、入る向きは出口の向きの右うしろ側)
  - 後距離を d 長くすると、前へ d
測ったずれは front_gap_mm(+ なら手前で止まった = 前へ足りない)と left_shift_mm(左へずれた)なので、
  前へ足りない分 = Δ前距離 × cosθ + Δ後距離 = front_gap_mm
  左へずれた分を戻す = −Δ前距離 × sinθ = −left_shift_mm
から、Δ前距離 = left_shift_mm ÷ sinθ、Δ後距離 = front_gap_mm − Δ前距離 × cosθ。
180° では sinθ = 0 なので、横のずれは前距離・後距離では直せない(ターンの大きさで決まる)。そのときは後距離だけを直す。
向きのずれ(wall_angle_deg)も前距離・後距離では直せないので、表に出すだけにする。

走らせた結果は logs/<日時>_tune_<ターン>.txt に残す(TURN_EXIT のまとまりも 1 つずつ logs/ に保存する)。
"""

import argparse
import asyncio
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mouse   # noqa: E402  同じフォルダの mouse.py(つなぎ方と、まとまりの保存を使う)

# 合わせられるターン: 名前 → (モード3 の No., 曲がる角度 [deg]、置き方)
TURNS = {
    'big90': (1, 90.0, 'スタート区画に北向き。(−2, 2) で西向きに止まる'),
    'big180': (2, 180.0, 'スタート区画に北向き。(−1, 0) で南向きに止まる'),
    'out45': (5, 45.0, '(0, 0) の南の辺のまん中に北東向き。(1, 2) で北向きに止まる'),
    'out135': (6, 135.0, '(0, 0) の南の辺のまん中に北東向き。(−1, 1) で西向きに止まる'),
}
DIAG_TURNS = ['in45', 'in135', 'v90']   # 斜めの上で止まる(合わせられない)

GOOD_MM = 1.0                # ずれがこれより小さくなったら終わる [mm]
OFFSET_MIN_MM = -30.0        # 機体が受ける値の範囲(App/sys/params.c の turn.*)
OFFSET_MAX_MM = 30.0
STATUS_EVERY_S = 3.0         # 走っているあいだ、この間隔で status を送って、フェイルセーフで止まっていないかを見る
BUSY_RETRY_S = 60.0          # 前の走りの後始末(ログの保存・送る)が終わるのを待つ長さ


def clamp(value, low, high):
    """value を low〜high に収める"""
    if value < low:
        return low
    if value > high:
        return high
    return value


async def send_and_wait(link, saver, text, wanted, timeout_s):
    """1 行送って、wanted か #ERR で始まる行が来るまで待つ。来た行(なければ None)を返す"""
    print('>', text)
    await link.send(text + '\n')
    return await mouse.receive(link, saver, timeout_s, wanted)


async def read_offsets(link, saver, name):
    """get params で、今の前距離・後距離に足す分 [mm] を読む"""
    print('>', 'get params')
    await link.send('get params\n')
    pre_mm = 0.0
    post_mm = 0.0
    end = time.time() + 5.0
    while time.time() < end:
        line = await link.read_line(end - time.time())
        if line is None:
            break
        saver.add(line)
        if line.startswith(f'turn.{name}.pre_mm='):
            pre_mm = float(line.split('=')[1].split()[0])
        if line.startswith(f'turn.{name}.post_mm='):
            post_mm = float(line.split('=')[1].split()[0])
        if line.startswith('#OK get params'):
            return pre_mm, post_mm
    sys.exit('get params の返事がない')


async def start_run(link, saver, text):
    """run を送る。前の走りの後始末が終わっていなくて #ERR busy なら、少し待って送り直す"""
    end = time.time() + BUSY_RETRY_S
    while time.time() < end:
        reply = await send_and_wait(link, saver, text, '#OK run', 3.0)
        if reply is not None and reply.startswith('#OK run'):
            return True
        if reply is None or 'busy' not in reply:
            print(f'run が受け付けられない: {reply}')
            return False
        await asyncio.sleep(1.0)
    print('機体が忙しいまま(前の走りが終わらない)')
    return False


async def wait_exit(link, saver, timeout_s):
    """#BEGIN TURN_EXIT 〜 #END TURN_EXIT を待って、{列の名前: 値} を返す。
    フェイルセーフで止まったとき・来なかったときは None。ときどき status を送って、止まっていないかを見る"""
    end = time.time() + timeout_s
    next_status = time.time() + STATUS_EVERY_S
    block = None      # TURN_EXIT のまとまりの中なら、ここまでの行
    while time.time() < end:
        if time.time() >= next_status:
            await link.send('status\n')
            next_status = time.time() + STATUS_EVERY_S
        line = await link.read_line(0.5)
        if line is None:
            continue
        line = line.replace('\x11', '').replace('\x13', '')
        saver.add(line)
        if line.startswith('#BEGIN TURN_EXIT'):
            block = []
            continue
        if block is not None:
            if line.startswith('#END TURN_EXIT'):
                names = block[0].split(',')
                values = [float(word) for word in block[1].split(',')]
                return dict(zip(names, values))
            block.append(line)
            continue
        if line.startswith('#STATUS') and 'state=failsafe' in line:
            print(f'フェイルセーフで止まった: {line}')
            print('機体の SW2 を押して解除してから、もう一度動かす(置き方・壁・値を確かめる)')
            return None
        if line.startswith('#') and not line.startswith('#STATUS'):
            print(' ', line)
    print(f'{timeout_s:.0f} 秒待ったが、TURN_EXIT が来ない')
    return None


def next_offsets(angle_deg, exit_values, gain):
    """測ったずれから、前距離・後距離に足す分の変え方 (Δ前距離, Δ後距離) を返す(先頭のコメントの式)。
    横のずれを使えないとき(横の壁が見えない・180°)は、Δ前距離を 0 にする"""
    gap_mm = exit_values['front_gap_mm']
    shift_mm = exit_values['left_shift_mm']
    side_wall = exit_values['wall_L'] > 0.5 or exit_values['wall_R'] > 0.5
    sin_value = math.sin(math.radians(angle_deg))
    cos_value = math.cos(math.radians(angle_deg))
    delta_pre_mm = 0.0
    if side_wall and abs(sin_value) > 0.1:
        delta_pre_mm = shift_mm / sin_value
    delta_post_mm = gap_mm - delta_pre_mm * cos_value
    return delta_pre_mm * gain, delta_post_mm * gain


def is_good(angle_deg, exit_values):
    """前のずれと(直せるなら)横のずれが、GOOD_MM より小さいか"""
    if abs(exit_values['front_gap_mm']) >= GOOD_MM:
        return False
    side_wall = exit_values['wall_L'] > 0.5 or exit_values['wall_R'] > 0.5
    can_fix_side = side_wall and abs(math.sin(math.radians(angle_deg))) > 0.1
    if can_fix_side and abs(exit_values['left_shift_mm']) >= GOOD_MM:
        return False
    return True


def save_summary(name, rows):
    """走らせた結果の表を logs/<日時>_tune_<ターン>.txt に残す"""
    os.makedirs(mouse.LOGS_DIR, exist_ok=True)
    path = os.path.join(mouse.LOGS_DIR, time.strftime('%Y%m%d-%H%M%S') + f'_tune_{name}.txt')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('round,pre_mm,post_mm,front_gap_mm,left_shift_mm,wall_angle_deg,imu_angle_error_deg,wall_L,wall_R,wall_F\n')
        for row in rows:
            f.write(','.join(str(value) for value in row) + '\n')
    print(f'[保存しました] {os.path.relpath(path)}')


async def tune(args):
    number, angle_deg, placement = TURNS[args.turn]
    name = args.turn
    link = await mouse.open_link(args)
    saver = mouse.BlockSaver()
    pre_mm, post_mm = await read_offsets(link, saver, name)
    print(f'{name}: 今の値 前距離 {pre_mm:+.1f}mm・後距離 {post_mm:+.1f}mm に足している。組 {args.set}')
    print(f'置き方: {placement}。止まる区画の左・右・前に壁を置く')

    rows = []
    good = False
    for round_number in range(1, args.rounds + 1):
        print()
        print(f'---- {round_number} 回目: 前距離 {pre_mm:+.1f}mm・後距離 {post_mm:+.1f}mm ----')
        text = (f'run turn_test {number} turn.test_set={args.set} '
                f'turn.{name}.pre_mm={pre_mm:.1f} turn.{name}.post_mm={post_mm:.1f}')
        if not await start_run(link, saver, text):
            break
        print('機体を置いて、前センサに手をかざして離す(1 秒後に走り出す)')
        exit_values = await wait_exit(link, saver, args.seconds)
        if exit_values is None:
            break
        print(f'  前のずれ {exit_values["front_gap_mm"]:+.1f}mm(+ は手前)・横のずれ {exit_values["left_shift_mm"]:+.1f}mm(+ は左)・'
              f'向き {exit_values["wall_angle_deg"]:+.2f}°(壁)・{exit_values["imu_angle_error_deg"]:+.2f}°(ジャイロ)')
        if exit_values['wall_F'] < 0.5:
            print('  前の壁が見えていない。止まる区画の前に壁を置いて、もう一度')
            break
        rows.append([round_number, round(pre_mm, 1), round(post_mm, 1),
                     exit_values['front_gap_mm'], exit_values['left_shift_mm'],
                     exit_values['wall_angle_deg'], exit_values['imu_angle_error_deg'],
                     int(exit_values['wall_L']), int(exit_values['wall_R']), int(exit_values['wall_F'])])
        if is_good(angle_deg, exit_values):
            good = True
            print(f'  ずれが {GOOD_MM}mm より小さくなった')
            break
        delta_pre_mm, delta_post_mm = next_offsets(angle_deg, exit_values, args.gain)
        pre_mm = round(clamp(pre_mm + delta_pre_mm, OFFSET_MIN_MM, OFFSET_MAX_MM), 1)
        post_mm = round(clamp(post_mm + delta_post_mm, OFFSET_MIN_MM, OFFSET_MAX_MM), 1)
        print(f'  次は 前距離 {delta_pre_mm:+.1f}mm・後距離 {delta_post_mm:+.1f}mm 変える')

    if len(rows) > 0:
        save_summary(name, rows)
    if angle_deg == 180.0:
        print('180° の横のずれは、前距離・後距離では直せない(ターンの大きさで決まる)。表の left_shift_mm を Claude に渡す')
    print()
    print('機体に残すときは:')
    print(f'  set turn.{name}.pre_mm {pre_mm:.1f}')
    print(f'  set turn.{name}.post_mm {post_mm:.1f}')
    print('  save')
    if args.save and good:
        await send_and_wait(link, saver, f'set turn.{name}.pre_mm {pre_mm:.1f}', '#OK set', 3.0)
        await send_and_wait(link, saver, f'set turn.{name}.post_mm {post_mm:.1f}', '#OK set', 3.0)
        await send_and_wait(link, saver, 'save', '#OK save', 5.0)
    elif args.save:
        print('ずれが小さくならなかったので、機体には残さない')
    await link.close()


def main():
    parser = argparse.ArgumentParser(description='最短走行のターンの前距離・後距離を合わせる')
    parser.add_argument('--ble', nargs='?', const='KOGUMA-MK4', default='KOGUMA-MK4', help='無線で(名前。初めは KOGUMA-MK4)')
    parser.add_argument('--port', help='有線で(COM5、/dev/ttyACM0 など)')
    parser.add_argument('--baud', type=int, default=1000000, help='有線の速さ(初めは 1000000)')
    parser.add_argument('turn', help='合わせるターン: ' + '・'.join(TURNS.keys()))
    parser.add_argument('--set', type=int, default=1, help='組(turn.test_set。1〜6、初めは 1)')
    parser.add_argument('--rounds', type=int, default=6, help='走らせる回数の上限')
    parser.add_argument('--gain', type=float, default=1.0, help='計算した直す量にかける割合(ゆれるときは 0.5 などに)')
    parser.add_argument('--seconds', type=float, default=180.0, help='1 回で、置いて走り終わるまで待つ長さ(秒)')
    parser.add_argument('--save', action='store_true', help='ずれが小さくなったら set と save で機体に残す')
    args = parser.parse_args()
    if args.turn in DIAG_TURNS:
        sys.exit(f'{args.turn} は斜めの上で止まるので、壁センサで測れない(合わせられない)。モード3 で走らせて、ログで見る')
    if args.turn not in TURNS:
        sys.exit(f'知らないターン: {args.turn}(' + '・'.join(TURNS.keys()) + ')')
    asyncio.run(tune(args))


if __name__ == '__main__':
    main()
