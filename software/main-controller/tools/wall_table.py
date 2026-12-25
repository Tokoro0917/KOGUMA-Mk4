#!/usr/bin/env python3
"""
wall_table.py — 保存したセンサ値の記録(SENSOR)から、壁までの距離の表(App/ctrl/wall_dist.c)に貼る行を作る。
あわせて、新しい表に合わせた横の壁の補正の強さ(config/ctrl_gains.h)と、区画のまん中の値を出す。

ToraNeko.Mk3 の software/main-controller/tools/wall_table.py から(2026-11-29)。MK4 で足したのは、下の「■ 出るもの」の 2 と 3。

使い方(software/main-controller/ で):
    python tools/wall_table.py                       ← logs/ の *_sensor_*.txt を全部読む
    python tools/wall_table.py logs/*_sensor_*.txt   ← ファイルを選ぶとき(* は、この道具の中でも広げるので、
                                                       Windows の PowerShell・コマンドプロンプトでもそのまま使える)
    python tools/wall_table.py --check               ← 表を機体に入れたあと、合っているかを判定する(下の「■ 確かめ方」)

■ メモの書き方(python tools/mouse.py sensor "R 104mm" の "R 104mm"、またはビューアの「メモ」の欄に書く。
  ファイルの 1 行目の「# memo: …」になり、名前の最後にも付く(…_sensor_R-104mm.txt)。ビューアのメモは 2026-11-29 に ToraNeko から足した)
    R 104mm  … 右のセンサを、右の壁まで 104mm で測った
    L 80mm   … 左のセンサを、左の壁まで 80mm で測った
    F 104mm  … 前のセンサ(左前と右前の両方)を、前の壁まで 104mm で測った
    FL 104mm・FR 104mm … 左前だけ・右前だけ
    edge   … 家の迷路の区画の境目(前・左・右に壁。前の壁まで 174mm)で測った
    center … 家の迷路の区画のまん中(左・右に壁、前はあける)で測った
    front  … 家の迷路の区画のまん中(前・左・右に壁)で測った
  メモがこの形でないファイルは使わない。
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
     center で測った記録があれば、表から計算せずに、その値を出す。
     会場では、モード7 No.3 で測った値を使う(BRINGUP.md の 10 章)。
  4. edge・center・front で測った記録があれば、家の値(wall_ctrl.h の WALL_HOME_EDGE_*・
     WALL_HOME_CENTER_FRONT_*、wall_ctrl.c の *_WALL_CONTROL_MIN)。2026-12-24 に足した。
  5. 前壁合わせの合わせやすさ(2026-12-25)。区画のまん中(84mm)で、左前・右前の値が 1% 変わると、何 mm のずれに見えるか。
     近い所で値がほとんど変わらない(表が平らな)センサだと、値が少し変わっただけで、大きくずれて止まる。
     FRONT_ALIGN_LIMIT_MM より大きければ「注意」を出す。

■ 確かめ方(--check。2026-12-24)
  新しい表を機体に入れたあと、表を作るのに使っていない距離に置いて、メモを「check R 84mm」のように書いて測る。
  機体が出した距離(mm の列)と、置いた距離の差を出し、大きければ NG にする。1 つでも NG なら、終わりのコードを 1 にする。
  同じメモのファイルが何個かあれば、いちばん新しいもの(名前の順で最後)だけを見る。
"""
import glob
import os
import re
import sys

# メモの形:センサの名前、空白(なくてもよい)、距離、mm
MEMO_PATTERN = re.compile(r"^(FL|FR|F|L|R)\s*([0-9]+(?:\.[0-9]+)?)\s*mm$", re.IGNORECASE)

# 確かめ用のメモの形:check、センサの名前、距離(例: check R 84mm)
CHECK_PATTERN = re.compile(r"^check\s+(FL|FR|F|L|R)\s*([0-9]+(?:\.[0-9]+)?)\s*mm$", re.IGNORECASE)

# 家の迷路で、決まった所に置いて測るときのメモ
PLACE_MEMOS = ["edge", "center", "front"]

# --check で合っているとする差 [mm](目安)
CHECK_LIMIT_SIDE_MM = 2.0
CHECK_LIMIT_FRONT_MM = 5.0

# 前壁合わせで、値が 1% 変わったときのずれが、これより大きければ「注意」を出す [mm](目安。
# MK4 の仮の表は ToraNeko の表の距離を 2 倍にしたもので、左前 3.3mm・右前 3.7mm。ToraNeko は半分の 1.6mm・1.9mm)
FRONT_ALIGN_LIMIT_MM = 2.0

# 横の壁の補正にその壁を使う下限は、まん中の値の何割か(App/ctrl/wall_ctrl.c の LEFT_WALL_CONTROL_MIN の決め方)
CONTROL_MIN_RATIO = 0.7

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
    """ファイルの中の SENSOR を、(メモ, {センサの名前: 平均}, {センサの名前: 機体が出した距離}) の並びにして返す"""
    blocks = []
    memo = ""
    averages = None
    distances_mm = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = raw_line.strip()
            if line.startswith("# memo:"):
                memo = line[len("# memo:"):].strip()
            elif line.startswith("#BEGIN SENSOR"):
                averages = {}
                distances_mm = {}
            elif line.startswith("#END SENSOR"):
                if averages is not None:
                    blocks.append((memo, averages, distances_mm))
                averages = None
                memo = ""
            elif averages is not None:
                fields = line.split(",")
                if len(fields) >= 2 and fields[0] in TABLE_NAMES:
                    averages[fields[0]] = float(fields[1])
                    if len(fields) >= 5:
                        distances_mm[fields[0]] = float(fields[4])
    return blocks


def collect(paths):
    """全部のファイルから、{センサの名前: {距離: [平均, ...]}} を作る"""
    points = {name: {} for name in TABLE_NAMES}
    for path in paths:
        for memo, averages, _ in read_sensor_blocks(path):
            if memo.lower() in PLACE_MEMOS or CHECK_PATTERN.match(memo):
                continue  # 表には使わない(collect_places・check_table が使う)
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


def collect_places(paths):
    """edge・center・front で測った記録から、{メモ: {センサの名前: 平均}} を作る(何個かあれば平均する)"""
    samples = {place: {} for place in PLACE_MEMOS}
    for path in paths:
        for memo, averages, _ in read_sensor_blocks(path):
            place = memo.lower()
            if place not in PLACE_MEMOS:
                continue
            for name in averages:
                samples[place].setdefault(name, []).append(averages[name])
    places = {}
    for place in PLACE_MEMOS:
        places[place] = {}
        for name in samples[place]:
            values = samples[place][name]
            places[place][name] = sum(values) / len(values)
    return places


def print_place_results(places):
    """edge・center・front で測った値から、家の値(wall_ctrl.h・wall_ctrl.c)の行を出す"""
    edge = places["edge"]
    if len(edge) == len(TABLE_NAMES):
        print("/* ---- 区画の境目の値(App/ctrl/wall_ctrl.h。モード7 No.2 倍率合わせの基準)---- */")
        print(f"#define WALL_HOME_EDGE_FRONT_LEFT  {round(edge['FL'])}")
        print(f"#define WALL_HOME_EDGE_LEFT        {round(edge['L'])}")
        print(f"#define WALL_HOME_EDGE_RIGHT       {round(edge['R'])}")
        print(f"#define WALL_HOME_EDGE_FRONT_RIGHT {round(edge['FR'])}")
        print()
    center = places["center"]
    if "L" in center and "R" in center:
        print("/* ---- 区画のまん中の値(center で測ったもの。App/ctrl/wall_ctrl.h)---- */")
        print(f"#define WALL_HOME_CENTER_LEFT  {round(center['L'])}")
        print(f"#define WALL_HOME_CENTER_RIGHT {round(center['R'])}")
        print("/* 横の壁の補正に使う下限(まん中の値の 7 割。App/ctrl/wall_ctrl.c)*/")
        print(f"#define LEFT_WALL_CONTROL_MIN  {round(center['L'] * CONTROL_MIN_RATIO)}")
        print(f"#define RIGHT_WALL_CONTROL_MIN {round(center['R'] * CONTROL_MIN_RATIO)}")
        print()
    front = places["front"]
    if "FL" in front and "FR" in front:
        print("/* ---- 前壁合わせの目標(App/ctrl/wall_ctrl.h)---- */")
        print(f"#define WALL_HOME_CENTER_FRONT_LEFT  {round(front['FL'])}")
        print(f"#define WALL_HOME_CENTER_FRONT_RIGHT {round(front['FR'])}")
        print()


def check_table(paths):
    """「check R 84mm」のメモの記録で、機体が出した距離と置いた距離をくらべる(--check)。
    全部合っていれば 0、NG があるか記録がなければ 1 を返す"""
    latest = {}   # (センサの名前, 置いた距離) → 機体が出した距離。あとのファイルで上書きするので、いちばん新しいものが残る
    for path in paths:
        for memo, _, distances_mm in read_sensor_blocks(path):
            match = CHECK_PATTERN.match(memo)
            if not match:
                continue
            target = match.group(1).upper()
            if target == "F":
                sensors = ["FL", "FR"]
            else:
                sensors = [target]
            for name in sensors:
                if name in distances_mm:
                    latest[(name, float(match.group(2)))] = distances_mm[name]
    if len(latest) == 0:
        print('確かめ用の記録がない(python tools/mouse.py sensor "check R 84mm" で測って保存する)', file=sys.stderr)
        return 1
    ng_count = 0
    print("センサ  置いた距離  機体の距離    差")
    for name, placed_mm in sorted(latest):
        difference_mm = latest[(name, placed_mm)] - placed_mm
        limit_mm = CHECK_LIMIT_SIDE_MM
        if name in ("FL", "FR"):
            limit_mm = CHECK_LIMIT_FRONT_MM
        result = "OK"
        if abs(difference_mm) > limit_mm:
            result = f"NG({limit_mm:g}mm より大きい)"
            ng_count = ng_count + 1
        print(f"{name:<6}{placed_mm:>8.1f}mm{latest[(name, placed_mm)]:>10.1f}mm{difference_mm:>+8.1f}mm  {result}")
    if ng_count > 0:
        print(f"{ng_count} 個 NG。置き方を見直して測り直す。それでも NG なら、その近くの距離の表の点を測り直す")
        return 1
    print("全部 OK")
    return 0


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


def print_side_results(tables, center_is_measured):
    """左と右の表から、横の壁の補正の強さと、区画のまん中の値を出す(center で測ってあれば、まん中の値は出さない)"""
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
    if center_is_measured:
        return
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


def print_front_results(tables):
    """左前と右前の表から、区画のまん中で値が 1% 変わったときに、何 mm のずれに見えるかを出す(先頭の「■ 出るもの」の 5)"""
    for name in ["FL", "FR"]:
        if name not in tables:
            continue
        distances, values = tables[name]
        slope = slope_per_mm(distances, values)
        if slope is None:
            continue
        if slope <= 0.0:
            print(f"/* 注意: 前壁合わせ {name}: まん中の前後で、近づいても値が大きくならない(表を見直す) */")
            continue
        one_percent = value_at(distances, values, CENTER_MM) * 0.01
        shift_mm = one_percent / slope
        print(f"/* 前壁合わせ {name}: まん中で値が 1% 変わると、{shift_mm:.1f}mm のずれに見える */")
        if shift_mm > FRONT_ALIGN_LIMIT_MM:
            print(f"/* 注意: {FRONT_ALIGN_LIMIT_MM:g}mm より大きい。値が少し変わっただけで、前壁合わせが大きくずれる */")
    print()


def main():
    arguments = sys.argv[1:]
    if "--help" in arguments or "-h" in arguments:
        print(__doc__)   # このファイルの先頭の説明を出す
        return 0
    check_only = "--check" in arguments
    if check_only:
        arguments.remove("--check")
    paths = expand_paths(arguments)
    if len(paths) == 0:
        print("センサ値の記録のファイルがない(python tools/mouse.py sensor \"R 104mm\" で測って保存する)", file=sys.stderr)
        return 1
    if check_only:
        return check_table(paths)
    points = collect(paths)
    places = collect_places(paths)
    tables = {}
    for name in ["FL", "L", "R", "FR"]:
        if len(points[name]) < 2:
            print(f"/* {name}: 測った点が {len(points[name])} 個しかないので、表を作らない(2 個以上いる) */\n")
            continue
        distances, values = make_table(points[name])
        tables[name] = (distances, values)
        print_table(name, distances, values)
    center_is_measured = "L" in places["center"] and "R" in places["center"]
    print_side_results(tables, center_is_measured)
    print_front_results(tables)
    print_place_results(places)
    return 0


if __name__ == "__main__":
    sys.exit(main())
