"""sim_maze_plot.py — 迷路を通しで走るシミュレーション(test/sim_maze.c)の --csv の跡を、迷路の上に描く(2026-11-29)

使い方(software/main-controller で):
    (cd test && make sim_maze && ./sim_maze mazes/maze16_center2x2.txt --csv /tmp/run --fast 1,4)
    python3 tools/sim_maze_plot.py test/mazes/maze16_center2x2.txt /tmp/run ../../docs/img/sim_maze.png
/tmp/run_explore.csv(探索)と /tmp/run_fast*.csv(最短走行)を、1 つずつ別の絵に並べて描く。
跡の色は速さ(遅い = 青、速い = 赤)。
いるもの: matplotlib
"""
import csv
import glob
import logging
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

logging.getLogger('matplotlib.font_manager').setLevel(logging.ERROR)  # 入っていない字体の知らせを出さない

CELL_MM = 180.0
SIZE = 16


def read_maze(path):
    """迷路のファイル(test/mazes/*.txt)を読み、壁の線の並び [(x1, y1, x2, y2), …] [mm] を返す"""
    lines = open(path).read().splitlines()
    walls = []
    for row in range(2 * SIZE + 1):
        text = lines[row]
        if row % 2 == 0:
            # 横の壁の行: o---o の '-' の所
            y = (SIZE - row // 2) * CELL_MM
            for x in range(SIZE):
                if text[4 * x + 2] == '-':
                    walls.append((x * CELL_MM, y, (x + 1) * CELL_MM, y))
        else:
            # 縦の壁の行: | の所
            y = (SIZE - 1 - row // 2) * CELL_MM
            for x in range(SIZE + 1):
                if 4 * x < len(text) and text[4 * x] == '|':
                    walls.append((x * CELL_MM, y, x * CELL_MM, y + CELL_MM))
    return walls


def read_run(path):
    """跡の CSV を読み、x・y・v の並びを返す"""
    rows = list(csv.DictReader(open(path)))
    x = [float(r['x']) for r in rows]
    y = [float(r['y']) for r in rows]
    v = [float(r['v']) for r in rows]
    return x, y, v


def main():
    maze_path = sys.argv[1]
    prefix = sys.argv[2]
    out = sys.argv[3]
    walls = read_maze(maze_path)
    paths = sorted(glob.glob(prefix + '_*.csv'))
    plt.rcParams['font.family'] = ['Noto Sans CJK JP', 'IPAGothic', 'IPAexGothic', 'sans-serif']
    fig, axes = plt.subplots(1, len(paths), figsize=(6 * len(paths), 6.4))
    if len(paths) == 1:
        axes = [axes]
    for ax, path in zip(axes, paths):
        for x1, y1, x2, y2 in walls:
            ax.plot([x1, x2], [y1, y2], color='black', linewidth=1.5)
        x, y, v = read_run(path)
        points = ax.scatter(x, y, c=v, s=1, cmap='coolwarm')
        fig.colorbar(points, ax=ax, label='速さ [mm/s]', fraction=0.04)
        name = path[len(prefix) + 1:-4]
        title = '探索(往復)'
        if name.startswith('fast'):
            title = '最短走行 No.' + name[4:]
        ax.set_title(title)
        ax.set_aspect('equal')
        ax.set_xlim(-20, SIZE * CELL_MM + 20)
        ax.set_ylim(-20, SIZE * CELL_MM + 20)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(out, dpi=80)
    print('書きました:', out)


if __name__ == '__main__':
    main()
