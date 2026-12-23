"""ホイール t24v10 を、スポークの向きを 3 つ変えて STEP に書き出す(2026-12-05、FEM の docs/calc/t24_wheel_detail.py で解くため)。
スポークの向きで FEM の値が変わる(真下がスポークか窓か)ので、3 つの向きを解いて悪い方を使う。
  phase18: 今の向き(真下が窓の真ん中)、phase_m18: 真下がスポーク、phase0: その間
使い方(リポジトリの一番上で): python3 mechanical/wheel/wheel_t24v10_phases.py 形のフォルダ"""
import os
import sys
import cadquery as cq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wheel_t24

PHASES = [
    ('phase18', 18.0),
    ('phase0', 0.0),
    ('phase_m18', -18.0),
]


def main(folder):
    os.makedirs(folder, exist_ok=True)
    for name, phase_deg in PHASES:
        w = dict(wheel_t24.W)
        w['phase_deg'] = phase_deg
        shape = wheel_t24.build(w)
        cq.exporters.export(shape, os.path.join(folder, name + '.step'))
        print(f'{name}.step(phase_deg {phase_deg}): 体積 {shape.val().Volume():.3f} mm³')


if __name__ == '__main__':
    main(sys.argv[1])
