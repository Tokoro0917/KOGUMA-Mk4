"""sim_plot.py — 制御のシミュレーション(test/sim_control.c)の --csv の結果をグラフにする(2026-11-29)

使い方(software/main-controller で):
    (cd test && make sim_control && ./sim_control --csv /tmp/sim)
    python3 tools/sim_plot.py /tmp/sim ../../docs/img/sim_control.png
動きごとに 1 段: 速さ(目標と本当)、角速度、左右の電流(目標と本当)、位置のずれ。
いるもの: matplotlib
"""
import csv
import glob
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

NAMES = ['1. 探索の直進', '2. 探索のスラローム', '3. その場 180°', '4. 最短の直進', '5. 大回り 90°',
         '6. 吸引探索のスラローム', '7. 外から押す', '8. 外から回す']


def read(path):
    """CSV を、列の名前 → 数の並び にする"""
    rows = list(csv.DictReader(open(path)))
    data = {}
    for key in rows[0].keys():
        data[key] = [float(r[key]) for r in rows]
    return data


def main():
    prefix = sys.argv[1]
    out = sys.argv[2]
    paths = sorted(glob.glob(prefix + '_*.csv'), key=lambda p: int(p.rsplit('_', 1)[1].split('.')[0]))
    plt.rcParams['font.family'] = ['Noto Sans CJK JP', 'IPAGothic', 'IPAexGothic', 'sans-serif']
    fig, axes = plt.subplots(len(paths), 4, figsize=(16, 2.4 * len(paths)))
    for row, path in enumerate(paths):
        d = read(path)
        t = d['t']
        name = NAMES[row] if row < len(NAMES) else path
        ax = axes[row][0]
        ax.plot(t, d['v_target'], label='目標')
        ax.plot(t, d['v'], label='本当', linestyle='--')
        ax.set_ylabel(name + '\n速さ [mm/s]')
        ax.legend(fontsize=7)
        ax = axes[row][1]
        ax.plot(t, d['w_target'], label='目標')
        ax.plot(t, d['w'], label='本当', linestyle='--')
        ax.set_ylabel('角速度 [deg/s]')
        ax = axes[row][2]
        ax.plot(t, d['i_L_target'], label='左 目標')
        ax.plot(t, d['i_L'], label='左', linestyle='--')
        ax.plot(t, d['i_R_target'], label='右 目標')
        ax.plot(t, d['i_R'], label='右', linestyle='--')
        ax.set_ylabel('電流 [mA]')
        ax.legend(fontsize=7)
        ax = axes[row][3]
        ax.plot(t, d['pos_err_mm'])
        ax.set_ylabel('位置のずれ [mm]')
        for ax in axes[row]:
            ax.grid(True, alpha=0.3)
    for ax in axes[-1]:
        ax.set_xlabel('時刻 [s]')
    fig.tight_layout()
    fig.savefig(out, dpi=90)
    print('書きました:', out)


if __name__ == '__main__':
    main()
