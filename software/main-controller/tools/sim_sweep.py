"""sim_sweep.py — 制御の係数を変えて、制御のシミュレーション(test/sim_control.c)を何回も作り直し、くらべる(2026-11-29)

使い方(software/main-controller で):
    python3 tools/sim_sweep.py                    ← 速さ・角速度の P の係数を、今の値の 0.5〜4 倍でくらべる
    python3 tools/sim_sweep.py --models           ← 1 つの係数(今の値)を、いろいろなモデル(重さ・摩擦・L)で走らせる

係数は、コンパイルのときに -D で入れ替える(config/ctrl_gains.h・ctrl/current_ctrl.c の #ifndef)。
I の係数(SPEED_KI・ANGLE_KI)は、P との比を今と同じにして一緒に変える。
SCORE は小さいほどよい(位置のずれ + 向きのずれ × 5 + 止まったあとのゆれ × 0.2 + 電流のずれ × 0.05
+ 速さ・角速度のずれ × 0.02、フェイルセーフは +1000)。
どのモデルでも悪くならない係数を選ぶ(本当の機体の値は、まだわからないため)。
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.path.join(HERE, '..', 'test')
APP = os.path.join(HERE, '..', 'KOGUMA-Mk4', 'App')
SOURCES = ['ctrl/control.c', 'ctrl/current_ctrl.c', 'ctrl/trajectory.c', 'ctrl/odometry.c']

# 今の値(config/ctrl_gains.h と同じ。変えたら、ここも直す)
SPEED_KP = 10.0
SPEED_KI = 100.0
OMEGA_KP = 3.2
ANGLE_KI = 160.0

# 係数がどのモデルでも大丈夫かを見るためのモデル(重さ・慣性の倍率、摩擦の倍率、インダクタンス [µH])
MODELS = [
    ('ふつう', ['--mass-scale', '1.0']),
    ('重い 1.3 倍', ['--mass-scale', '1.3']),
    ('軽い 0.8 倍', ['--mass-scale', '0.8']),
    ('摩擦 3 倍', ['--friction-scale', '3']),
    ('L 300µH', ['--inductance-uH', '300']),
    ('ジャイロの遅れ 1ms', ['--gyro-delay-ms', '1']),
]


def build(name, speed_kp, omega_kp):
    """係数を入れ替えて sim_control を作る。作ったファイルの名前を返す"""
    out = os.path.join('/tmp', f'sim_control_{name}')
    defines = [f'-DSPEED_KP={speed_kp}f', f'-DSPEED_KI={speed_kp * SPEED_KI / SPEED_KP}f',
               f'-DOMEGA_KP={omega_kp}f', f'-DANGLE_KI={omega_kp * ANGLE_KI / OMEGA_KP}f']
    command = ['cc', '-std=c11', '-O2', f'-I{APP}', '-o', out, os.path.join(TEST, 'sim_control.c')]
    command += [os.path.join(APP, s) for s in SOURCES] + defines + ['-lm']
    subprocess.run(command, check=True)
    return out


def run(program, model_args):
    """1 回走らせて、SCORE と、フェイルセーフ・確かめの失敗があったかを返す"""
    result = subprocess.run([program, '--quiet'] + model_args, capture_output=True, text=True)
    score = float(re.search(r'SCORE ([0-9.]+)', result.stdout).group(1))
    return score, result.returncode != 0


def sweep():
    """速さの P と角速度の P を、今の値の何倍かでくらべる"""
    scales = [0.5, 1.0, 2.0, 4.0, 8.0]
    print(f'SCORE({len(MODELS)} つのモデルの合計。× は確かめに失敗したモデルがある)')
    print('速さ P \\ 角速度 P ' + ''.join(f'{OMEGA_KP * s:>10.1f}' for s in scales))
    for speed_scale in scales:
        line = f'{SPEED_KP * speed_scale:>16.1f} '
        for omega_scale in scales:
            program = build('sweep', SPEED_KP * speed_scale, OMEGA_KP * omega_scale)
            total = 0.0
            failed = False
            for _name, args in MODELS:
                score, bad = run(program, args)
                total = total + score
                failed = failed or bad
            mark = '×' if failed else ' '
            line += f'{total:>9.1f}{mark}'
        print(line)


def models():
    """今の係数を、いろいろなモデルで走らせて、表を出す"""
    program = build('models', SPEED_KP, OMEGA_KP)
    for name, args in MODELS:
        print(f'===== {name}')
        result = subprocess.run([program] + args, capture_output=True, text=True)
        print(result.stdout)


def main():
    parser = argparse.ArgumentParser(description='制御の係数をくらべる')
    parser.add_argument('--models', action='store_true', help='今の係数を、いろいろなモデルで走らせる')
    args = parser.parse_args()
    if args.models:
        models()
    else:
        sweep()


if __name__ == '__main__':
    sys.exit(main())
