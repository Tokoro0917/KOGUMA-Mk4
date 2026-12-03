#!/usr/bin/env python3
"""
wall_table.py — 保存したセンサ値の記録(SENSOR)から、壁までの距離の表(App/ctrl/wall_dist.c)に貼る行を作る。
あわせて、新しい表に合わせた横の壁の補正の強さ(config/ctrl_gains.h)と、区画のまん中の値を出す。

ToraNeko.Mk3 の software/main-controller/tools/wall_table.py から(2026-11-29)。MK4 で足したのは、下の「■ 出るもの」の 2 と 3。

使い方(software/main-controller/ で):
    python tools/wall_table.py                       ← logs/ の *_sensor_*.txt を全部読む
    python tools/wall_table.py logs/*_sensor_*.txt   ← ファイルを選ぶとき(* は、この道具の中でも広げるので、
                                                       Windows の PowerShell・コマンドプロンプトでもそのまま使える)

■ メモの書き方(python tools/mouse.py sensor "R 104mm" の "R 104mm"、またはビューアの「メモ」の欄に書く。
  ファイルの 1 行目の「# memo: …」になり、名前の最後にも付く(…_sensor_R-104mm.txt)。ビューアのメモは 2026-11-29 に ToraNeko から足した)
    R 104mm  … 右のセンサを、右の壁まで 104mm で測った
    L 80mm   … 左のセンサを、左の壁まで 80mm で測った
    F 104mm  … 前のセンサ(左前と右前の両方)を、前の壁まで 104mm で測った
    FL 104mm・FR 104mm … 左前だけ・右前だけ
  メモがこの形でないファイル(区画のまん中で測ったものなど)は使わない。
  同じセンサ・同じ距離のファイルが何個かあれば、平均する。

■ 出るもの
  1. センサごとに、wall_dist.c の「#define ○○_POINT_COUNT」と 2 つの表(距離・値)の行。
     そのまま wall_dist.c の同じ名前の行と置きかえる。
     距離が遠くなるほど値が小さくなっていないところがあれば、「注意」を出す(置き方や測り方を見直す)。
  2. 横の壁の補正の強さ(左と右の表がそろったとき)。
     補正は「センサの値の差」に WALL_KP などをかけて曲げるので、表の傾き(1mm 寄ったときの値の差)が変わると、
     1mm ずれたときに曲げる強さも変わってしまう。そこで、1mm あたりの強さが、シミュレーション(test/sim_maze.c)で
     走れている今の強さと同じになる値を出す(config/ctrl_gains.h の WALL_KP のコメント)。
  3. 区画のまん中(84mm)の値(左と右)。家の迷路の壁制御の目標(App/ctrl/wall_ctrl.h の WALL_HOME_CENTER_LEFT・RIGHT)の候補。
     会場では、モード7 No.3 で測った値を使う(BRINGUP.md の 10 章)。
"""
import glob
import os
import re
import sys

# メモの形:センサの名前、空白(なくてもよい)、距離、mm
MEMO_PATTERN = re.compile(r"^(FL|FR|F|L|R)\s*([0-9]+(?:\.[0-9]+)?)\s*mm$", re.IGNORECASE)

# wall_dist.c の表の名前(センサの名前 → 表の名前の頭)
TABLE_NAMES = {"FL": "FRONT_LEFT", "L": "LEFT", "R": "RIGHT", "FR": "FRONT_RIGHT"}

# 何も渡さないときに読むファイル(このファイルの 1 つ上の logs/)
DEFAULT_PATTERN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs', '*_sensor_*.txt')

# 区画のまん中にいるときの、横の壁までの距離 [mm](App/ctrl/wall_dist.h の WALL_DIST_CENTER_MM)
CENTER_MM = 84.0
# 傾きを求める幅 [mm]。まん中から、この分だけ近い所と遠い所の値の差を見る(78mm と 90mm)
SLOPE_HALF_WIDTH_MM = 6.0

# 今の値(2026-11-29。config/ctrl_gains.h)と、そのときの表(仮の表)の傾き。
# 仮の表で、78mm と 90mm の値の差を 12mm で割ると、左 28.75・右 8.75、合わせて 1mm あたり 37.5
REFERENCE_SLOPE_PER_MM = 37.5
REFERENCE_GAINS = [
    ("WALL_KP", 0.05),
    ("WALL_KD", 0.008),
    ("HEADING_RESET_WALL_ERROR_MAX", 200.0),
    ("HEADING_RESET_WALL_RATE_MAX", 1500.0),
]


def read_sensor_blocks(path):
    """ファイルの中の SENSOR を、(メモ, {センサの名前: 平均}) の並びにして返す"""
    blocks = []
    memo = ""
    averages = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = raw_line.strip()
            if line.startswith("# memo:"):
                memo = line[len("# memo:"):].strip()
            elif line.startswith("#BEGIN SENSOR"):
                averages = {}
            elif line.startswith("#END SENSOR"):
                if averages is not None:
                    blocks.append((memo, averages))
                averages = None
                memo = ""
            elif averages is not None:
                fields = line.split(",")
                if len(fields) >= 2 and fields[0] in TABLE_NAMES:
                    averages[fields[0]] = float(fields[1])
    return blocks


def collect(paths):
    """全部のファイルから、{センサの名前: {距離: [平均, ...]}} を作る"""
    points = {name: {} for name in TABLE_NAMES}
    for path in paths:
        for memo, averages in read_sensor_blocks(path):
            match = MEMO_PATTERN.match(memo)
            if not match:
                print(f"// 使わない(メモの形が違う): {path} [{memo}]", file=sys.stderr)
                continue
            target = match.group(1).upper()
            distance_mm = float(match.group(2))
            if target == "F":
                sensors = ["FL", "FR"]
            else:
                sensors = [target]
            for name in sensors:
                if name in averages:
                    points[name].setdefault(distance_mm, []).append(averages[name])
    return points


def make_table(distance_points):
    """{距離: [平均, ...]} から、距離の近い順の (距離の並び, 値の並び) を作る(値は平均して整数にする)"""
    distances = sorted(distance_points)
    values = []
    for distance in distances:
        samples = distance_points[distance]
        values.append(round(sum(samples) / len(samples)))
    return distances, values


def value_at(distances, values, distance_mm):
    """表を引いて、distance_mm での値を求める(表の点のあいだは直線でつなぐ。wall_dist.c と同じ考え方)。
    表の外なら None"""
    if distance_mm < distances[0] or distance_mm > distances[-1]:
        return None
    for i in range(len(distances) - 1):
        near_mm = distances[i]
        far_mm = distances[i + 1]
        if near_mm <= distance_mm <= far_mm:
            ratio = (distance_mm - near_mm) / (far_mm - near_mm)
            return values[i] + (values[i + 1] - values[i]) * ratio
    return None


def slope_per_mm(distances, values):
    """まん中の前後(78mm と 90mm)の値の差を、1mm あたりにして返す。表が足りなければ None"""
    near_value = value_at(distances, values, CENTER_MM - SLOPE_HALF_WIDTH_MM)
    far_value = value_at(distances, values, CENTER_MM + SLOPE_HALF_WIDTH_MM)
    if near_value is None or far_value is None:
        return None
    return (near_value - far_value) / (2.0 * SLOPE_HALF_WIDTH_MM)


def format_number(value):
    """52.0 は 52、52.5 は 52.5 と書く"""
    if value == int(value):
        return str(int(value))
    return str(value)


def format_c_float(value):
    """C の float の書き方にする(0.025 は 0.025f、200 は 200.0f。小数点がないと C では float にならない)"""
    text = f"{value:.4g}"
    if "." not in text and "e" not in text:
        text = text + ".0"
    return text + "f"


def print_table(name, distances, values):
    """1 つのセンサの表の行を出す"""
    table = TABLE_NAMES[name]
    print(f"/* ---- {name} の表(測った点 {len(distances)} 個) ---- */")
    print(f"#define {table}_POINT_COUNT {len(distances)}")
    distance_text = ", ".join(format_number(d) for d in distances)
    value_text = ", ".join(str(v) for v in values)
    print(f"static const float {table}_MM[{table}_POINT_COUNT] = {{{distance_text}}};")
    print(f"static const int32_t {table}_VALUE[{table}_POINT_COUNT] = {{{value_text}}};")
    for i in range(len(values) - 1):
        if values[i + 1] > values[i]:
            print(f"/* 注意: {format_number(distances[i + 1])}mm の値 {values[i + 1]} が、"
                  f"それより近い {format_number(distances[i])}mm の値 {values[i]} より大きい */")
    print()


def print_side_results(tables):
    """左と右の表から、横の壁の補正の強さと、区画のまん中の値を出す"""
    if "L" not in tables or "R" not in tables:
        print("/* 横の壁の補正の強さ: 左と右の両方の表がいる */")
        return
    left_distances, left_values = tables["L"]
    right_distances, right_values = tables["R"]
    left_slope = slope_per_mm(left_distances, left_values)
    right_slope = slope_per_mm(right_distances, right_values)
    if left_slope is None or right_slope is None:
        print(f"/* 横の壁の補正の強さ: 左と右の表に、{format_number(CENTER_MM - SLOPE_HALF_WIDTH_MM)}mm と "
              f"{format_number(CENTER_MM + SLOPE_HALF_WIDTH_MM)}mm をはさむ点がいる */")
        return
    slope = left_slope + right_slope
    print(f"/* ---- 横の壁の補正の強さ(config/ctrl_gains.h)---- */")
    print(f"/* まん中の前後で、1mm 寄ったときの値の差: 左 {left_slope:.2f} + 右 {right_slope:.2f} = {slope:.2f}"
          f"(今の値を決めたときの表では {REFERENCE_SLOPE_PER_MM}) */")
    if slope <= 0.0:
        print("/* 注意: 差が 0 以下なので、強さを求められない(表を見直す) */")
        return
    ratio = REFERENCE_SLOPE_PER_MM / slope
    print(f"/* 1mm あたりの強さを今とそろえるには、{REFERENCE_SLOPE_PER_MM} ÷ {slope:.2f} = {ratio:.3f} 倍にする */")
    for name, reference in REFERENCE_GAINS:
        print(f"#define {name} {format_c_float(reference * ratio)}  /* 今の値 {reference:g} の {ratio:.3f} 倍 */")
    print()
    left_center = value_at(left_distances, left_values, CENTER_MM)
    right_center = value_at(right_distances, right_values, CENTER_MM)
    print(f"/* ---- 区画のまん中({format_number(CENTER_MM)}mm)の値(App/ctrl/wall_ctrl.h の家の値の候補)---- */")
    print(f"#define WALL_HOME_CENTER_LEFT  {round(left_center)}")
    print(f"#define WALL_HOME_CENTER_RIGHT {round(right_center)}")
    print()


def expand_paths(arguments):
    """渡された名前の * を広げて、ファイルの名前の並びにする(何も渡さなければ logs/ の sensor のファイル全部)"""
    if len(arguments) == 0:
        arguments = [DEFAULT_PATTERN]
    paths = []
    for argument in arguments:
        if "*" in argument or "?" in argument:
            paths = paths + sorted(glob.glob(argument))
        else:
            paths.append(argument)
    return paths


def main():
    paths = expand_paths(sys.argv[1:])
    if len(paths) == 0:
        print("センサ値の記録のファイルがない(python tools/mouse.py sensor \"R 104mm\" で測って保存する)", file=sys.stderr)
        return 1
    points = collect(paths)
    tables = {}
    for name in ["FL", "L", "R", "FR"]:
        if len(points[name]) < 2:
            print(f"/* {name}: 測った点が {len(points[name])} 個しかないので、表を作らない(2 個以上いる) */\n")
            continue
        distances, values = make_table(points[name])
        tables[name] = (distances, values)
        print_table(name, distances, values)
    print_side_results(tables)
    return 0


if __name__ == "__main__":
    sys.exit(main())
