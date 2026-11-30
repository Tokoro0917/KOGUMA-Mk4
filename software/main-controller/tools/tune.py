"""tune.py — 最短走行のターンの前距離・後距離を、走らせながら合わせる(2026-11-30。docs/ble.md の 5 章)

PC から `run turn_test <No.> turn.<ターン>.pre_mm=… post_mm=…` を送って 1 回走らせ、機体が止まったところで返す
出口のずれ(#BEGIN TURN_EXIT。docs/log.md の 5.1)から、次の前距離・後距離を計算して、また走らせる。
ずれが GOOD_MM より小さくなるか、決めた回数を走ったら終わる。走らせるたびに、人が機体を置いて、前センサに手をかざして離す。

使い方(software/main-controller で。つなぎ方は mouse.py と同じ。省くと無線):
    python tools/tune.py --port COM5 big90               ← 大回り 90° を合わせる(6 回まで)
    python tools/tune.py big180 --rounds 4                ← 無線で、4 回まで
    python tools/tune.py --port COM5 out45 --set 2        ← 組 2(turn.test_set)で
    python tools/tune.py --port COM5 big90 --save         ← 合ったら set と save で機体に残す
    python tools/tune.py --port COM5 fit                  ← 大回り 90°・180° を 2 回ずつ走らせて滑りの係数を決め、7 つのターンを計算する
    python tools/tune.py --port COM5 fit --all-sets       ← 組 1〜6 の全部を計算する(config/turn_params.h に貼る行も出す)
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

■ fit: 2 本からほかのターンを計算する(2026-11-30。ユーザー: 大回り 90° だけ合わせて、ほかも決めたい → 2 本で)
大回り 90° と 180° を、今の値のまま --repeat 回ずつ走らせて、出口のずれを平均する。足してある分(*_ADJUST_MM と
turn.*)の効き目を上の式で引き戻し、「何も足さないときのずれ」にしてから、tools/turn_slip.py で
2 つの滑り(空回りと横すべり)の係数を決める。その係数で、ほかのターンの出口のずれを計算し、それを打ち消す前距離・後距離を出す。
  - 4 つのずれ(2 本の前・横)を 2 つの係数で説明するので、合わない分(残り)が出る。残りが大きいときは、滑りの式が
    この機体に合っていないので、計算した値はあてにしない(1 本ずつ合わせる)
  - 斜めの上で止まるターン(in45・in135・v90)も計算できる(壁センサでは測れないので、ここが頼り)
  - コマンドの turn.* は、どの組にも同じだけ足される。組ごとに変えるときは、出てくる #define の行を config/turn_params.h に入れる
"""

import argparse
import asyncio
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mouse   # noqa: E402  同じフォルダの mouse.py(つなぎ方と、まとまりの保存を使う)
import turn_slip   # noqa: E402  同じフォルダの turn_slip.py(滑りの計算)

# 合わせられるターン: 名前 → (モード3 の No., 曲がる角度 [deg]、置き方)
TURNS = {
    'big90': (1, 90.0, 'スタート区画に北向き。(−2, 2) で西向きに止まる'),
    'big180': (2, 180.0, 'スタート区画に北向き。(−1, 0) で南向きに止まる'),
    'out45': (5, 45.0, '(0, 0) の南の辺のまん中に北東向き。(1, 2) で北向きに止まる'),
    'out135': (6, 135.0, '(0, 0) の南の辺のまん中に北東向き。(−1, 1) で西向きに止まる'),
}
DIAG_TURNS = ['in45', 'in135', 'v90']   # 斜めの上で止まる(合わせられない)
ALL_TURNS = ['big90', 'big180', 'in45', 'in135', 'out45', 'out135', 'v90']   # fit で計算するターン(コマンドの turn.<名前>)
FIT_MISS_WARN_MM = 1.5       # fit で、合わない分がこれより大きければ、計算した値はあてにしない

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


async def measure_base(link, saver, name, turn_set, repeat, seconds):
    """ターン name を、今の値のまま repeat 回走らせ、出口のずれを平均する。足してある分の効き目を引き戻して、
    「何も足さないときのずれ」(gap, shift, 横の壁を見ていたか)を返す。うまく走れなければ None"""
    number, angle_deg, placement = TURNS[name]
    pre_mm, post_mm = await read_offsets(link, saver, name)
    row = turn_slip.find_turn(turn_set, name)
    print()
    print(f'==== {name}(組 {turn_set}、{row["speed_mm_s"]:.0f}mm/s)を {repeat} 回。置き方: {placement}。止まる区画の左・右・前に壁を置く ====')
    gaps = []
    shifts = []
    side_wall = True
    for round_number in range(1, repeat + 1):
        text = (f'run turn_test {number} turn.test_set={turn_set} '
                f'turn.{name}.pre_mm={pre_mm:.1f} turn.{name}.post_mm={post_mm:.1f}')
        if not await start_run(link, saver, text):
            return None
        print(f'{round_number} 回目: 機体を置いて、前センサに手をかざして離す')
        exit_values = await wait_exit(link, saver, seconds)
        if exit_values is None:
            return None
        if exit_values['wall_F'] < 0.5:
            print('  前の壁が見えていない。止まる区画の前に壁を置いて、もう一度')
            return None
        if exit_values['wall_L'] < 0.5 and exit_values['wall_R'] < 0.5:
            side_wall = False
        gaps.append(exit_values['front_gap_mm'])
        shifts.append(exit_values['left_shift_mm'])
        print(f'  前のずれ {exit_values["front_gap_mm"]:+.1f}mm・横のずれ {exit_values["left_shift_mm"]:+.1f}mm')
    gap_mm = sum(gaps) / len(gaps)
    shift_mm = sum(shifts) / len(shifts)
    # 足してある分(*_ADJUST_MM + turn.*)の効き目を引き戻す: 前距離 d は前へ d × cosθ・左へ −d × sinθ、後距離 d は前へ d
    total_pre_mm = row['pre_adjust_mm'] + pre_mm
    total_post_mm = row['post_adjust_mm'] + post_mm
    angle_rad = math.radians(angle_deg)
    base_gap_mm = gap_mm + total_pre_mm * math.cos(angle_rad) + total_post_mm
    base_shift_mm = shift_mm + total_pre_mm * math.sin(angle_rad)
    print(f'  平均: 前のずれ {gap_mm:+.2f}mm・横のずれ {shift_mm:+.2f}mm → 何も足さないとき 前 {base_gap_mm:+.2f}・横 {base_shift_mm:+.2f}mm')
    return {'row': row, 'gap': base_gap_mm, 'shift': base_shift_mm, 'side_wall': side_wall, 'gaps': gaps, 'shifts': shifts}


def predict_set(turn_set, creep, slip):
    """組 turn_set の 7 つのターンについて、計算した「何も足さないときのずれ」と、打ち消すのに要る分を返す"""
    results = []
    for key in ALL_TURNS:
        row = turn_slip.find_turn(turn_set, key)
        gap_mm, shift_mm = turn_slip.exit_error(row, creep, slip)
        total_pre_mm, total_post_mm = turn_slip.offsets_to_cancel(row, gap_mm, shift_mm)
        results.append({'row': row, 'gap': gap_mm, 'shift': shift_mm,
                        'total_pre': total_pre_mm, 'total_post': total_post_mm,
                        'command_pre': total_pre_mm - row['pre_adjust_mm'],
                        'command_post': total_post_mm - row['post_adjust_mm']})
    return results


def print_prediction(turn_set, results):
    """組 turn_set の計算の表を出す"""
    print()
    print(f'---- 組 {turn_set} の計算(足す分は、計算の前距離・後距離 *_PRE_MM・*_POST_MM に足す全部) ----')
    print('  ターン    速さ    ずれ 前    横  →  足す分 前    後   (コマンドの turn.* は *_ADJUST_MM を引いた分)')
    for result in results:
        row = result['row']
        print(f'  {row["key"]:<7} {row["speed_mm_s"]:5.0f} {result["gap"]:+8.1f} {result["shift"]:+6.1f}'
              f'      {result["total_pre"]:+6.1f} {result["total_post"]:+6.1f}'
              f'   ({result["command_pre"]:+.1f}・{result["command_post"]:+.1f})')
    big180 = results[1]
    print(f'  大回り 180° の横のずれ {big180["shift"]:+.1f}mm は前距離・後距離では直せない。'
          f'{big180["row"]["prefix"]}_WIDTH_ADJUST_MM を {big180["shift"]:+.1f}mm 変えて test_turn --calc で作り直す(Claude に頼む)')


def print_defines(results_by_set):
    """config/turn_params.h に貼る #define の行を出す(組 3・4 は、ほかの組と同じ名前を使うので、同じ名前は 1 回だけ)"""
    print()
    print('---- config/turn_params.h に貼る行(*_PRE_ADJUST_MM・*_POST_ADJUST_MM)----')
    printed = []
    for turn_set in sorted(results_by_set.keys()):
        for result in results_by_set[turn_set]:
            prefix = result['row']['prefix']
            if prefix in printed:
                continue
            printed.append(prefix)
            print(f'#define {prefix}_PRE_ADJUST_MM {result["total_pre"]:.1f}f')
            print(f'#define {prefix}_POST_ADJUST_MM {result["total_post"]:.1f}f')


def save_fit_summary(turn_set, measured, creep, slip, misses, results_by_set):
    """fit の結果を logs/<日時>_tune_fit.txt に残す"""
    os.makedirs(mouse.LOGS_DIR, exist_ok=True)
    path = os.path.join(mouse.LOGS_DIR, time.strftime('%Y%m%d-%H%M%S') + '_tune_fit.txt')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(f'# tune.py fit(組 {turn_set} で測った)。空回りの係数 {creep:.3e}、横すべりの係数 {slip:.3e} rad/(mm/s2)\n')
        f.write('measured_turn,gaps_mm,shifts_mm,base_gap_mm,base_shift_mm\n')
        for item in measured:
            gaps = ' '.join(f'{value:.1f}' for value in item['gaps'])
            shifts = ' '.join(f'{value:.1f}' for value in item['shifts'])
            f.write(f'{item["row"]["key"]},{gaps},{shifts},{item["gap"]:.2f},{item["shift"]:.2f}\n')
        f.write('miss_mm,' + ' '.join(f'{value:.2f}' for value in misses) + '\n')
        f.write('set,turn,speed_mm_s,gap_mm,shift_mm,total_pre_mm,total_post_mm,command_pre_mm,command_post_mm\n')
        for one_set in sorted(results_by_set.keys()):
            for result in results_by_set[one_set]:
                row = result['row']
                f.write(f'{one_set},{row["key"]},{row["speed_mm_s"]:.0f},{result["gap"]:.2f},{result["shift"]:.2f},'
                        f'{result["total_pre"]:.2f},{result["total_post"]:.2f},{result["command_pre"]:.2f},{result["command_post"]:.2f}\n')
    print(f'[保存しました] {os.path.relpath(path)}')


async def fit(args):
    """fit: 大回り 90°・180° を走らせて滑りの係数を決め、ほかのターンを計算する(先頭のコメントの「■ fit」)"""
    link = await mouse.open_link(args)
    saver = mouse.BlockSaver()
    measured = []
    for name in ['big90', 'big180']:
        result = await measure_base(link, saver, name, args.set, args.repeat, args.seconds)
        if result is None:
            await link.close()
            return
        measured.append(result)

    # 係数を決める(横の壁が見えなかったターンは、横のずれを使わない)
    items = []
    for result in measured:
        items.append({'row': result['row'], 'kind': 'gap', 'value': result['gap']})
        if result['side_wall']:
            items.append({'row': result['row'], 'kind': 'shift', 'value': result['shift']})
    creep, slip, misses = turn_slip.fit(items)
    print()
    print(f'空回りの係数 {creep:.3e}(横向きの加速度 1000mm/s² で {creep * 1000 * 100:+.2f}% 遅く)・'
          f'横すべりの係数 {slip:.3e} rad/(mm/s²)(1000mm/s² で外へ {math.degrees(slip * 1000):+.2f}°)')
    print('  合わない分(計算 − 測った):')
    worst_mm = 0.0
    for i in range(len(items)):
        print(f'    {items[i]["row"]["key"]} の {items[i]["kind"]}: {misses[i]:+.2f}mm')
        if abs(misses[i]) > worst_mm:
            worst_mm = abs(misses[i])
    if worst_mm > FIT_MISS_WARN_MM:
        print(f'  [注意] 合わない分が {worst_mm:.1f}mm ある。滑りの式がこの機体に合っていないかもしれないので、計算した値はあてにしない'
              '(置き方・壁を確かめて --repeat を増やすか、ターンを 1 つずつ tune.py <ターン> で合わせる)')

    sets = [args.set]
    if args.all_sets:
        sets = [1, 2, 3, 4, 5, 6]
    results_by_set = {}
    for one_set in sets:
        results_by_set[one_set] = predict_set(one_set, creep, slip)
        print_prediction(one_set, results_by_set[one_set])
    print_defines(results_by_set)
    save_fit_summary(args.set, measured, creep, slip, misses, results_by_set)

    print()
    print(f'組 {args.set} をコマンドで機体に残すときは(turn.* は、どの組にも同じだけ足される):')
    commands = []
    for result in results_by_set[args.set]:
        key = result['row']['key']
        pre_mm = clamp(result['command_pre'], OFFSET_MIN_MM, OFFSET_MAX_MM)
        post_mm = clamp(result['command_post'], OFFSET_MIN_MM, OFFSET_MAX_MM)
        if pre_mm != result['command_pre'] or post_mm != result['command_post']:
            print(f'  [注意] {key} は ±{OFFSET_MAX_MM:.0f}mm を超えるので、そこで止めた')
        commands.append(f'set turn.{key}.pre_mm {pre_mm:.1f}')
        commands.append(f'set turn.{key}.post_mm {post_mm:.1f}')
    for command in commands:
        print('  ' + command)
    print('  save')
    print('そのあと、測れるターン(big90・big180・out45・out135)を tune.py <ターン> で 1 回ずつ確かめる')
    if args.save and worst_mm <= FIT_MISS_WARN_MM:
        for command in commands:
            await send_and_wait(link, saver, command, '#OK set', 3.0)
        await send_and_wait(link, saver, 'save', '#OK save', 5.0)
    elif args.save:
        print('合わない分が大きいので、機体には残さない')
    await link.close()


def main():
    parser = argparse.ArgumentParser(description='最短走行のターンの前距離・後距離を合わせる')
    parser.add_argument('--ble', nargs='?', const='KOGUMA-MK4', default='KOGUMA-MK4', help='無線で(名前。初めは KOGUMA-MK4)')
    parser.add_argument('--port', help='有線で(COM5、/dev/ttyACM0 など)')
    parser.add_argument('--baud', type=int, default=1000000, help='有線の速さ(初めは 1000000)')
    parser.add_argument('turn', help='合わせるターン: ' + '・'.join(TURNS.keys()) + '。fit なら 2 本からほかを計算する')
    parser.add_argument('--set', type=int, default=1, help='組(turn.test_set。1〜6、初めは 1)')
    parser.add_argument('--rounds', type=int, default=6, help='走らせる回数の上限')
    parser.add_argument('--gain', type=float, default=1.0, help='計算した直す量にかける割合(ゆれるときは 0.5 などに)')
    parser.add_argument('--seconds', type=float, default=180.0, help='1 回で、置いて走り終わるまで待つ長さ(秒)')
    parser.add_argument('--save', action='store_true', help='ずれが小さくなったら set と save で機体に残す')
    parser.add_argument('--repeat', type=int, default=2, help='fit で、1 本を何回走らせて平均するか')
    parser.add_argument('--all-sets', action='store_true', help='fit で、組 1〜6 の全部を計算する')
    args = parser.parse_args()
    if args.turn == 'fit':
        asyncio.run(fit(args))
        return
    if args.turn in DIAG_TURNS:
        sys.exit(f'{args.turn} は斜めの上で止まるので、壁センサで測れない(合わせられない)。モード3 で走らせて、ログで見る')
    if args.turn not in TURNS:
        sys.exit(f'知らないターン: {args.turn}(' + '・'.join(TURNS.keys()) + ')')
    asyncio.run(tune(args))


if __name__ == '__main__':
    main()
