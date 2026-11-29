#!/usr/bin/env python3
"""
test_fw.py — PC の書き込みの道具(software/main-controller/tools/fw.py)を、本物のブートローダの行の処理(boot_host)に
つないで、書き込みを最後まで試す(2026-11-30)

test_boot.c は PC の側を C で書きなおして試しているので、fw.py とブートローダの約束(1 行の大きさ、返事の形、
返事を待つ所、送り直し)がずれても気づけない。ここでは本物の fw.py をそのまま動かす。

使い方(software/bootloader/test で。pyserial がいる: pip install pyserial):
    make boot_host && python3 test_fw.py

試すこと(どれも、書けた中身が元のファイルと同じで、残りは消えたまま(0xFF)、二度書き・外の番地がないこと):
  1. ブートローダが待っていて、#BOOT ready は前に出したきり(すぐ #OK fw begin)
  2. ブートローダが、つないだときに #BOOT ready を出す(fw.py はそれを読んでから #OK fw begin を待つ)
  3. 走るプログラムが動いている(#REBOOT bootloader → #BOOT ready → fw begin を送り直す)
  4. 4KB ごとの返事(#OK fw 4224)が 1 つ消える → fw.py が同じ組を送り直す
  5. 途中の行(位置 576)が欠ける → ブートローダが #ERR fw gap → fw.py が送り直す
  6. 最後の行が欠ける → 最後の返事が来ない → fw.py が送り直す
"""
import os
import random
import socket
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
FW_PY = os.path.join(HERE, '..', '..', 'main-controller', 'tools', 'fw.py')
BOOT_HOST = os.path.join(HERE, 'boot_host')
APP_BASE = 0x08010000
SECTOR_SIZE = 8192
LINE_BYTES = 192          # fw.py の LINE_BYTES と同じ


def make_image(length):
    """走るプログラムの見本: 先頭はベクタテーブル(スタックの初めの値と、Thumb の印つきのリセットの番地)、あとはでたらめ"""
    rng = random.Random(1)
    body = bytearray(rng.getrandbits(8) for _ in range(length))
    body[0:8] = struct.pack('<II', 0x20050000, APP_BASE + 0x201)
    return bytes(body)


def free_port():
    """空いている TCP の口の番号"""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def run_case(name, image_path, image, host_options):
    """boot_host を動かし、fw.py でつないで書く。書けた中身を確かめて、成功なら True"""
    with tempfile.TemporaryDirectory() as folder:
        out_path = os.path.join(folder, 'flash.bin')
        port = free_port()
        host = subprocess.Popen([BOOT_HOST, str(port), out_path] + host_options,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        host.stdout.readline()       # 「口 … で待っています」が出てから、fw.py を動かす
        fw = subprocess.run([sys.executable, '-B', FW_PY, image_path, '--port', f'socket://127.0.0.1:{port}'],
                            capture_output=True, text=True, timeout=120)
        try:
            host_output, _ = host.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            host.kill()
            host_output, _ = host.communicate()
        problems = []
        if fw.returncode != 0:
            problems.append(f'fw.py が失敗した(終わりのコード {fw.returncode})')
        if host.returncode != 0:
            problems.append(f'ブートローダの側が失敗した(終わりのコード {host.returncode})')
        if os.path.exists(out_path):
            flash = open(out_path, 'rb').read()
            erased_end = (len(image) + SECTOR_SIZE - 1) // SECTOR_SIZE * SECTOR_SIZE
            if flash[:len(image)] != image:
                problems.append('書けた中身が、元のファイルとちがう')
            if flash[len(image):erased_end] != b'\xff' * (erased_end - len(image)):
                problems.append('中身のあとが 0xFF でない')
        else:
            problems.append('書けた中身のファイルがない')
        if problems:
            print(f'  失敗: {name}: ' + '、'.join(problems))
            print('    fw.py: ' + (fw.stdout + fw.stderr).strip().replace('\n', '\n    ')[-1500:])
            print('    ブートローダ: ' + host_output.strip().replace('\n', '\n    ')[-1500:])
            return False
        resend_count = fw.stdout.count('送り直し')
        print(f'  成功: {name}(送り直し {resend_count} 回)')
        return True


def main():
    if not os.path.exists(BOOT_HOST):
        print('boot_host がない。先に make boot_host')
        return 1
    image = make_image(50001)            # 16 でも 192 でも割り切れない長さ
    last_line_offset = (len(image) - 1) // LINE_BYTES * LINE_BYTES
    cases = [
        ('ブートローダが待っている(すぐ #OK fw begin)', ['--quiet']),
        ('ブートローダが、つないだときに #BOOT ready を出す', []),
        ('走るプログラムが動いている(#REBOOT bootloader から)', ['--app']),
        ('4KB ごとの返事 #OK fw 4224 が消える', ['--quiet', '--drop-reply', '#OK fw 4224']),
        ('途中の行(位置 576)が欠ける', ['--quiet', '--drop-line', '576']),
        (f'最後の行(位置 {last_line_offset})が欠ける', ['--quiet', '--drop-line', str(last_line_offset)]),
    ]
    print(f'fw.py で {len(image)} バイト(CRC32 {zlib.crc32(image):08x})を書く')
    failed = 0
    with tempfile.TemporaryDirectory() as folder:
        image_path = os.path.join(folder, 'app.bin')
        with open(image_path, 'wb') as f:
            f.write(image)
        for name, options in cases:
            if not run_case(name, image_path, image, options):
                failed = failed + 1
    if failed > 0:
        print(f'失敗: {failed} 件')
        return 1
    print('すべて成功')
    return 0


if __name__ == '__main__':
    sys.exit(main())
