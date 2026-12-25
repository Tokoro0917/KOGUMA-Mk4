#!/usr/bin/env python3
"""
check_bringup_commands.py — BRINGUP.md に書いた PC の命令(python tools/….py …)を、にせの機体(tools/fake_mouse.py)を相手に
全部打ってみる(2026-11-29)。命令の書き間違い(オプションの名前のまちがいなど)を、基板が届く前に見つけるため。

使い方(software/main-controller/test で。pyserial がいる: pip install pyserial):
    make test_output && python3 check_bringup_commands.py
(test_output は、にせの機体が返す探索の判断のログ(get explore)の見本を、本物のコードで作るのに使う)

することと、置きかえ:
  - tools/fake_mouse.py を TCP の 5000 番で動かし、--port COM5 を --port socket://localhost:5000 にする
  - listen の --seconds は 1 にする(待ち時間を短くする)
  - fw.py で書くファイル(KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin)は、試し用のファイルにする(ビルドしていなくても試せる)
  - --ble(無線)の命令は、にせの機体ではつなげないので飛ばす
  - 保存する場所は一時フォルダ(環境変数 KOGUMA_LOGS_DIR。本物の logs/ にファイルを増やさない)。wall_table.py にもそこを渡す
どの命令も、終わりのコードが 0 で、Python のエラー(Traceback)が出なければ成功。1 つでも失敗があれば、終わりのコードを 1 にする。
"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, '..')                       # software/main-controller(BRINGUP.md の命令は、ここで打つ)
BRINGUP = os.path.join(MAIN, 'BRINGUP.md')
FAKE_PORT = 'socket://localhost:5000'


def read_commands():
    """BRINGUP.md から、`python tools/….py …` の命令を、書いてある順に全部取り出す(同じものは 1 回だけ)"""
    text = open(BRINGUP, encoding='utf-8').read()
    commands = []
    for match in re.finditer(r'`(python tools/[a-z_]+\.py[^`]*)`', text):
        command = match.group(1)
        if command not in commands:
            commands.append(command)
    return commands


def wait_for_fake(timeout_s):
    """にせの機体が 5000 番で待ち始めるまで待つ"""
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            with socket.create_connection(('localhost', 5000), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def rewrite(command, logs_dir, bin_path):
    """BRINGUP.md の命令を、にせの機体で打てる形にする。飛ばすときは None"""
    if '--ble' in command:
        return None
    command = command.replace('--port COM5', '--port ' + FAKE_PORT)
    command = re.sub(r'listen --seconds \d+', 'listen --seconds 1', command)
    command = command.replace('KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin', bin_path)
    if command.strip() in ('python tools/wall_table.py', 'python tools/wall_table.py --check'):
        command = command + ' ' + os.path.join(logs_dir, '*_sensor_*.txt')
    return command.replace('python ', sys.executable + ' -B ', 1)


def main():
    commands = read_commands()
    failed = 0
    with tempfile.TemporaryDirectory() as folder:
        logs_dir = os.path.join(folder, 'logs')
        os.makedirs(logs_dir)
        bin_path = os.path.join(folder, 'app.bin')
        with open(bin_path, 'wb') as f:
            f.write(os.urandom(20000))
        env = dict(os.environ)
        env['KOGUMA_LOGS_DIR'] = logs_dir
        samples_path = os.path.join(folder, 'samples.txt')
        subprocess.run([os.path.join(HERE, 'test_output'), '--samples', samples_path], check=True,
                       stdout=subprocess.DEVNULL)
        fake = subprocess.Popen([sys.executable, '-B', 'tools/fake_mouse.py', '--samples', samples_path], cwd=MAIN,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not wait_for_fake(10.0):
                print('失敗: にせの機体が動かない')
                return 1
            for command in commands:
                runnable = rewrite(command, logs_dir, bin_path)
                if runnable is None:
                    print(f'飛ばす(無線): {command}')
                    continue
                result = subprocess.run(runnable, shell=True, cwd=MAIN, env=env, capture_output=True, text=True,
                                        timeout=120)
                ok = result.returncode == 0 and 'Traceback' not in result.stderr
                if ok:
                    print(f'成功: {command}')
                else:
                    failed = failed + 1
                    print(f'失敗: {command}(終わりのコード {result.returncode})')
                    print('  ' + (result.stdout + result.stderr).strip().replace('\n', '\n  ')[-1500:])
        finally:
            fake.terminate()
            fake.wait()
    if failed > 0:
        print(f'{failed} 個 失敗')
        return 1
    print(f'すべて成功({len(commands)} 個の命令)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
