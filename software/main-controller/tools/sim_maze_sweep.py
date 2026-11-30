"""sim_maze_sweep.py — 迷路をたくさん作り、迷路を通しで走るシミュレーション(test/sim_maze.c)を全部の組み合わせで走らせる(2026-11-29)

使い方(software/main-controller で。先に test/ で make sim_maze):
    python3 tools/sim_maze_sweep.py                       ← 迷路 10 個 × 探索 No.1・2・4・7 × 最短走行 No.1〜12
    python3 tools/sim_maze_sweep.py --mazes 20 --explore 1,2,3,4,5,6,7,8
    python3 tools/sim_maze_sweep.py --keep /tmp/mazes     ← 作った迷路のファイルを残す(失敗した迷路を ./sim_maze で見直すため)
    python3 tools/sim_maze_sweep.py --sim-args="--gyro-scale 1.01 --home-reference"   ← sim_maze にオプションを渡す

迷路は test/mazes/gen_maze.py の作り方(穴掘り + ループ)で、乱数の種とゴールの位置を変えて作る。
走りきれなかったもの(ぶつかった・フェイルセーフ・道がない・ゴールの外で止まった)を最後にまとめて出す。
1 つでもあれば、終わりのコードを 1 にする。
探索の判断のときの壁センサの値(壁なしのいちばん大きい値・壁ありのいちばん小さい値)を、全部の迷路で合わせて、
しきい値の案(2 つのまん中)も出す(壁までの距離の表を測り直したときに、ctrl/wall_ctrl.h のしきい値を決めるため。2026-11-29)。
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.path.join(HERE, '..', 'test')
SIM = os.path.join(TEST, 'sim_maze')

# ゴールの位置(左下 x, y, 幅, 高さ)。迷路ごとに順に使う
GOALS = [(7, 7, 2, 2), (7, 7, 2, 2), (3, 10, 3, 3), (10, 4, 2, 2), (12, 12, 3, 3)]


def load_gen_maze():
    """test/mazes/gen_maze.py を読み込む(同じ作り方で迷路を作るため)"""
    path = os.path.join(TEST, 'mazes', 'gen_maze.py')
    spec = importlib.util.spec_from_file_location('gen_maze', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_mazes(count, folder):
    """迷路を count 個作って folder に書き、ファイルの名前の並びを返す"""
    gen = load_gen_maze()
    paths = []
    for i in range(count):
        seed = 100 + i
        goal_x, goal_y, goal_w, goal_h = GOALS[i % len(GOALS)]
        loop_ratio = 0.05 + 0.05 * (i % 3)
        north, east, in_goal = gen.make_maze(seed, goal_x, goal_y, goal_w, goal_h, loop_ratio)
        path = os.path.join(folder, f'sweep_{seed}_g{goal_x}_{goal_y}.txt')
        with open(path, 'w') as f:
            f.write(gen.to_text(north, east, in_goal))
        paths.append(path)
    return paths


def run_one(maze, explore, fast, sim_args):
    """1 つの迷路・探索の No. で sim_maze を走らせ、(出力, 走りきれなかった行の並び) を返す"""
    command = [SIM, maze, '--explore', str(explore), '--fast', fast] + sim_args.split()
    result = subprocess.run(command, capture_output=True, text=True, cwd=TEST)
    bad = []
    for line in result.stdout.splitlines():
        failed = ('フェイルセーフ' in line or '道がない' in line or 'ゴールの外' in line or 'ぶつかった' in line)
        if failed and ('探索' in line or '最短' in line):
            bad.append(line.strip())
    return result.stdout, bad


SENSOR_NAMES = ['左前', '右前', '左', '右']


def add_sensor_ranges(output, ranges):
    """出力の「判断のときのセンサの値 … 左前 a〜b、右前 c〜d、左 e〜f、右 g〜h」を読み、ranges(名前 → [壁なしの最大, 壁ありの最小])に合わせる"""
    for line in output.splitlines():
        if '判断のときのセンサの値' not in line:
            continue
        for name in SENSOR_NAMES:
            match = re.search('[、:] ?' + name + r' (\d+)〜(\d+)', line)
            if match is None:
                continue
            no_wall_max = int(match.group(1))
            wall_min = int(match.group(2))
            if name not in ranges:
                ranges[name] = [no_wall_max, wall_min]
            if no_wall_max > ranges[name][0]:
                ranges[name][0] = no_wall_max
            if wall_min < ranges[name][1]:
                ranges[name][1] = wall_min


def print_sensor_ranges(ranges):
    """全部の迷路で合わせた、判断のときの壁センサの値の幅と、しきい値の案を出す"""
    if not ranges:
        return
    print('判断のときの壁センサの値(全部の迷路。壁なしのいちばん大きい値 〜 壁ありのいちばん小さい値 → しきい値の案):')
    for name in SENSOR_NAMES:
        if name not in ranges:
            continue
        no_wall_max, wall_min = ranges[name]
        print(f'  {name}: {no_wall_max} 〜 {wall_min} → {(no_wall_max + wall_min) // 2}(すきま {wall_min - no_wall_max})')


def smallest_clearance(output, name):
    """出力の「name … mm」(横の余裕・柱との余裕)のいちばん小さい値"""
    values = [float(v) for v in re.findall(name + r' (-?[0-9.]+) mm', output)]
    if not values:
        return None
    return min(values)


def main():
    parser = argparse.ArgumentParser(description='迷路をたくさん作り、sim_maze を全部の組み合わせで走らせる')
    parser.add_argument('--mazes', type=int, default=10, help='作る迷路の数')
    parser.add_argument('--explore', default='1,2,4,7', help='探索の No.(カンマで区切る)')
    parser.add_argument('--fast', default='1,2,3,4,5,6,7,8,9,10,11,12', help='最短走行の No.')
    parser.add_argument('--keep', help='作った迷路を残すフォルダ(省くと一時フォルダに作って消す)')
    parser.add_argument('--sim-args', default='', help='sim_maze に渡すオプション(--gyro-scale 1.01 など)')
    args = parser.parse_args()
    if not os.path.exists(SIM):
        sys.exit('先に test/ で make sim_maze')

    folder = args.keep
    temporary = None
    if folder is None:
        temporary = tempfile.TemporaryDirectory()
        folder = temporary.name
    os.makedirs(folder, exist_ok=True)
    mazes = make_mazes(args.mazes, folder)

    failures = []
    ranges = {}
    print(f'{"迷路":<28} {"探索":>4}  結果      横の余裕・柱との余裕のいちばん小さい値')
    smallest_post = None
    for maze in mazes:
        for explore in args.explore.split(','):
            output, bad = run_one(maze, explore, args.fast, args.sim_args)
            add_sensor_ranges(output, ranges)
            clearance = smallest_clearance(output, '横の余裕')
            post_gap = smallest_clearance(output, '柱との余裕')
            mark = 'OK'
            if bad:
                mark = f'失敗 {len(bad)}'
            clearance_text = '—'
            if clearance is not None and post_gap is not None:
                clearance_text = f'{clearance:.1f} mm・{post_gap:.1f} mm'
            if post_gap is not None and not bad and (smallest_post is None or post_gap < smallest_post):
                smallest_post = post_gap
            print(f'{os.path.basename(maze):<28} No.{explore:<2}  {mark:<8}  {clearance_text}')
            for line in bad:
                failures.append(f'{os.path.basename(maze)} 探索 No.{explore}: {line}')

    print()
    print_sensor_ranges(ranges)
    print()
    if failures:
        print(f'走りきれなかったもの {len(failures)} 件:')
        for line in failures:
            print('  ' + line)
        if args.keep is None:
            print('(迷路を残して見直すには --keep フォルダ を付ける)')
        return 1
    print(f'すべて走りきれた(柱との余裕のいちばん小さい値 {smallest_post:.1f} mm)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
