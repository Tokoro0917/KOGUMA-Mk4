"""wall_table.py — 壁センサの値から、壁までの距離の表(App/ctrl/wall_dist.c)に貼る行を作る(2026-11-30)

手順は docs/bringup.md の 8 章。
機体を決めた距離に置き、壁までの距離の表示(モード5 No.3)を出しながら、距離ごとに

    python tools/mouse.py --port COM5 listen --seconds 5 --save wall_R_64mm

のように、名前に「センサ(FL・L・R・FR)」と「距離 [mm]」を入れて logs/ に保存しておく。
ファイルの中の CAL,左前,左,右,右前,… の行から、名前のセンサの列だけを取り出して平均する。

使い方(software/main-controller で):
    python tools/wall_table.py                    ← logs/ の *_wall_*.txt を全部読む
    python tools/wall_table.py logs/20261201-*_wall_R_*.txt   ← ファイルを選ぶ

出るもの: センサごとに、距離・平均・いちばん小さい値・いちばん大きい値・行の数の表と、
wall_dist.c の表(#define …_POINT_COUNT、…_MM、…_VALUE)にそのまま貼れる 3 行。
同じセンサ・同じ距離のファイルが 2 つ以上あれば、まとめて平均する。
"""

import glob
import os
import re
import sys

LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs')   # software/main-controller/logs

# CAL の行の、何番目の数がどのセンサか(CAL,左前,左,右,右前,左前mm,左mm,右mm,右前mm。sys/sensor_view.c)
SENSOR_COLUMN = {'FL': 1, 'L': 2, 'R': 3, 'FR': 4}

# wall_dist.c の表の名前
SENSOR_TABLE_NAME = {'FL': 'FRONT_LEFT', 'L': 'LEFT', 'R': 'RIGHT', 'FR': 'FRONT_RIGHT'}

# 並べる順(wall_dist.c と同じ)
SENSOR_ORDER = ['FL', 'L', 'R', 'FR']

# ファイルの名前から、センサと距離を読む: 20261201-103000_wall_R_64mm.txt → ('R', 64.0)
NAME_PATTERN = re.compile(r'_wall_(FL|FR|L|R)_(\d+(?:\.\d+)?)mm')


def read_name(path):
    """ファイルの名前から (センサ, 距離 [mm]) を返す。名前の形が違えば None"""
    match = NAME_PATTERN.search(os.path.basename(path))
    if match is None:
        return None
    return match.group(1), float(match.group(2))


def read_values(path, sensor):
    """ファイルの CAL の行から、sensor の列の値を全部返す"""
    column = SENSOR_COLUMN[sensor]
    values = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            words = line.strip().split(',')
            if len(words) < 5 or words[0] != 'CAL':
                continue
            try:
                values.append(int(words[column]))
            except ValueError:
                pass        # 行が途中で切れているなど。使わない
    return values


def collect(paths):
    """ファイルを読んで、{センサ: {距離: [値, …]}} にまとめる"""
    data = {}
    for path in paths:
        name = read_name(path)
        if name is None:
            print(f'[使わない] 名前にセンサと距離がない: {path}')
            continue
        sensor, distance_mm = name
        values = read_values(path, sensor)
        if len(values) == 0:
            print(f'[使わない] CAL の行がない: {path}')
            continue
        data.setdefault(sensor, {}).setdefault(distance_mm, []).extend(values)
    return data


def format_number(number):
    """64.0 → '64'、64.5 → '64.5'(表を読みやすくする)"""
    if number == int(number):
        return str(int(number))
    return str(number)


def print_sensor(sensor, by_distance):
    """1 つのセンサの表を出す"""
    distances = sorted(by_distance.keys())
    averages = []
    print(f'---- {sensor} ----')
    print('  距離mm   平均   小   大   行の数')
    for distance_mm in distances:
        values = by_distance[distance_mm]
        average = round(sum(values) / len(values))
        averages.append(average)
        print(f'  {format_number(distance_mm):>6} {average:>6} {min(values):>4} {max(values):>4} {len(values):>6}')

    # wall_dist.c の決まり: 距離の近い順に、値は遠くなるほど小さく(同じ値が続いてもよい)
    for i in range(len(averages) - 1):
        if averages[i + 1] > averages[i]:
            print(f'  [注意] {format_number(distances[i + 1])}mm の値が {format_number(distances[i])}mm より大きい。'
                  'この表は使えないので、測り直す(板を抜いたか、機体が動いていないか)')

    table = SENSOR_TABLE_NAME[sensor]
    mm_text = ', '.join(format_number(d) for d in distances)
    value_text = ', '.join(str(v) for v in averages)
    print()
    print(f'#define {table}_POINT_COUNT {len(distances)}')
    print(f'static const float {table}_MM[{table}_POINT_COUNT] = {{{mm_text}}};')
    print(f'static const int32_t {table}_VALUE[{table}_POINT_COUNT] = {{{value_text}}};')
    print()


def main():
    patterns = sys.argv[1:]
    if len(patterns) == 0:
        patterns = [os.path.join(LOGS_DIR, '*_wall_*.txt')]
    # Windows のターミナルは * を広げないので、ここで広げる
    paths = []
    for pattern in patterns:
        paths.extend(sorted(glob.glob(pattern)))
    if len(paths) == 0:
        print('ファイルがない: ' + ' '.join(patterns))
        sys.exit(1)

    data = collect(paths)
    for sensor in SENSOR_ORDER:
        if sensor in data:
            print_sensor(sensor, data[sensor])


if __name__ == '__main__':
    main()
