"""fake_mouse.py — mouse.py・fw.py を試すための、にせの機体(PC の上で動く)

TCP の 5000 番で待ち、走るプログラムとブートローダのふりをする(docs/ble.md の 4・6 章の返事を返す)。
使い方(2 つのターミナルで):
    python tools/fake_mouse.py
    python tools/mouse.py --port socket://localhost:5000 status
    python tools/mouse.py --port socket://localhost:5000 run turn_test right90
    python tools/mouse.py --port socket://localhost:5000 fw some.bin
    python tools/tune.py --port socket://localhost:5000 big90      ← ターンの調整(TURN_EXIT を返す)
    python tools/tune.py --port socket://localhost:5000 fit        ← 2 本から滑りの係数を決める(隠した係数が見つかれば合っている)
--drop 30 を付けると、書き込みの 30 行目を落とす(送り直しを試す)。
"""
import argparse
import base64
import math
import random
import socket
import zlib

import turn_slip   # 同じフォルダの turn_slip.py(にせの機体の滑りも、同じ式で作る)

# turn_test の No. → (ターンの名前, 曲がる角度 [deg])。tools/tune.py と同じ
TURN_OF_NUMBER = {1: ('big90', 90.0), 2: ('big180', 180.0), 5: ('out45', 45.0), 6: ('out135', 135.0)}
# にせの機体の滑りの係数(tools/turn_slip.py の式)。tune.py fit がこれを見つければ合っている
TRUE_CREEP = 0.000015        # 空回り(1000mm/s² で 1.5% 遅く)
TRUE_SLIP = 0.000004         # 横すべり(1000mm/s² で外へ 0.23°)
NOISE_MM = 0.2               # 測るたびのゆらぎ [mm]


def sample_log(kind):
    """見本の走行ログ(1 秒分、1kHz)の行を作る"""
    lines = [f'#BEGIN LOG kind={kind} dt=0.001 n=1000 div=1', 't,x,v,v_target,w,w_target,angle,phase']
    x_mm = 0.0
    for i in range(1000):
        t = i * 0.001
        v_target = min(600.0, t * 4000.0)
        v = v_target + 10.0 * math.sin(t * 60.0)
        x_mm = x_mm + v * 0.001
        w = 0.0
        if 400 <= i < 700:
            w = 900.0 * math.sin((i - 400) / 300.0 * math.pi)
        lines.append(f'{t:.3f},{x_mm:.2f},{v:.1f},{v_target:.1f},{w:.1f},{w:.1f},0,1')
    lines.append('#END LOG')
    return lines


class FakeMouse:
    """1 行受けるごとに、返す行のリストを作る"""

    def __init__(self, drop_line):
        self.in_boot = False
        self.params = {'turn90.entry_acc': '0.65'}
        for name, _angle in TURN_OF_NUMBER.values():
            self.params[f'turn.{name}.pre_mm'] = '0'
            self.params[f'turn.{name}.post_mm'] = '0'
        self.params['slip.creep'] = '0'        # 機体の滑りの補正の係数(App/ctrl/turn_slip.c と同じに補正する)
        self.params['slip.angle'] = '0'
        self.drop_line = drop_line
        self.line_count = 0
        self.image = bytearray()
        self.length = 0
        self.crc = 0
        self.written_until = 0
        self.gap_reported = -1

    def handle(self, line):
        if self.in_boot:
            return self.handle_boot(line)
        if line == 'status':
            return ['#STATUS state=idle batt=11.82 maze=16x16 explored=0 log=1']
        if line.startswith('set '):
            words = line.split()
            self.params[words[1]] = words[2]
            return ['#OK set ' + words[1]]
        if line == 'save':
            return ['#OK save']
        if line == 'get params':
            result = []
            for name in self.params:
                result.append(f'{name}={self.params[name]}')
            return result + ['#OK get params']
        if line.startswith('get log'):
            return sample_log('run')
        if line.startswith('run turn_test '):
            return self.turn_test(line)
        if line.startswith('run '):
            return ['#OK run', '#EVENT run_done'] + sample_log('tune')
        if line.startswith('fw begin '):
            self.in_boot = True            # 印を書いてリセットしたふり
            return ['#BOOT ready']
        return ['#ERR unknown command: ' + line]

    def turn_test(self, line):
        """run turn_test <No.> 名前=値 …: 出口のずれを作って、TURN_EXIT を返す(App/sys/turn_test.c と同じ形)。
        何も足さないときのずれは、TRUE_CREEP・TRUE_SLIP の滑りから tools/turn_slip.py で計算する。
        足した分の効き目は tools/tune.py の先頭のコメントの式(前距離を d 長くすると、前へ d × cosθ、左へ −d × sinθ)"""
        words = line.split()
        number = int(words[2])
        if number not in TURN_OF_NUMBER:
            return [f'#OK run 3 {number}', '#EVENT run_done'] + sample_log('tune')
        name, angle_deg = TURN_OF_NUMBER[number]
        pre_mm = float(self.params[f'turn.{name}.pre_mm'])
        post_mm = float(self.params[f'turn.{name}.post_mm'])
        turn_set = 1
        robot_creep = float(self.params['slip.creep'])
        robot_slip = float(self.params['slip.angle'])
        for word in words[3:]:                    # その 1 回だけの値
            key, value = word.split('=')
            if key == f'turn.{name}.pre_mm':
                pre_mm = float(value)
            if key == f'turn.{name}.post_mm':
                post_mm = float(value)
            if key == 'turn.test_set':
                turn_set = int(float(value))
            if key == 'slip.creep':
                robot_creep = float(value)
            if key == 'slip.angle':
                robot_slip = float(value)
        row = turn_slip.find_turn(turn_set, name)
        base_gap_mm, base_shift_mm = turn_slip.exit_error(row, TRUE_CREEP, TRUE_SLIP)
        # 機体の滑りの補正(App/ctrl/run.c の add_slip_offsets()。ターンの速さで曲がるので、表の 1 倍の点と同じ)
        robot_gap_mm, robot_shift_mm = turn_slip.exit_error(row, robot_creep, robot_slip)
        slip_pre_mm, slip_post_mm = turn_slip.offsets_to_cancel(row, robot_gap_mm, robot_shift_mm)
        total_pre_mm = row['pre_adjust_mm'] + pre_mm + slip_pre_mm
        total_post_mm = row['post_adjust_mm'] + post_mm + slip_post_mm
        sin_value = math.sin(math.radians(angle_deg))
        cos_value = math.cos(math.radians(angle_deg))
        gap_mm = base_gap_mm - (total_pre_mm * cos_value + total_post_mm) + random.uniform(-NOISE_MM, NOISE_MM)
        shift_mm = base_shift_mm - total_pre_mm * sin_value + random.uniform(-NOISE_MM, NOISE_MM)
        left_mm = 84.0 - shift_mm
        right_mm = 84.0 + shift_mm
        front_mm = 84.0 + gap_mm
        return [f'#OK run 3 {number}',
                f'#BEGIN TURN_EXIT no={number} set=1 diag=0',
                'left_shift_mm,front_gap_mm,wall_angle_deg,imu_angle_error_deg,wall_L,wall_R,wall_F,'
                'left_mm,right_mm,front_left_mm,front_right_mm',
                f'{shift_mm:.1f},{gap_mm:.1f},0.30,0.05,1,1,1,{left_mm:.1f},{right_mm:.1f},{front_mm:.1f},{front_mm:.1f}',
                '#END TURN_EXIT']

    def handle_boot(self, line):
        """ブートローダのふり(software/bootloader/App/boot_lines.c と同じ返事)"""
        self.line_count = self.line_count + 1
        if self.line_count == self.drop_line:
            return []                      # この行は届かなかったことにする
        if line.startswith('fw begin '):
            words = line.split()
            self.length = int(words[2])
            self.crc = int(words[3], 16)
            self.image = bytearray(self.length)
            self.written_until = 0
            return ['#OK fw begin']
        if line == 'fw end':
            if zlib.crc32(bytes(self.image)) != self.crc:
                return ['#ERR fw crc']
            self.in_boot = False           # 走るプログラムへ
            return ['#OK fw end', '#STATUS state=idle batt=11.80 maze=16x16 explored=0 log=0']
        if line.startswith('fw '):
            words = line.split()
            position = int(words[1])
            data = base64.b64decode(words[2])
            if position > self.written_until:
                if self.gap_reported == self.written_until:
                    return []
                self.gap_reported = self.written_until
                return [f'#ERR fw gap {self.written_until}']
            before = self.written_until
            self.image[position:position + len(data)] = data
            if position + len(data) > self.written_until:
                self.written_until = position + len(data)
            if self.written_until // 4096 > before // 4096 or (self.written_until == self.length and before != self.length):
                return [f'#OK fw {self.written_until}']
            return []
        if line == 'status':
            return ['#BOOT ready']
        return ['#ERR unknown command']


def main():
    parser = argparse.ArgumentParser(description='にせの機体')
    parser.add_argument('--drop', type=int, default=0, help='書き込みの何行目を落とすか(0 なら落とさない)')
    args = parser.parse_args()
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('localhost', 5000))
    server.listen(1)
    print('localhost:5000 で待っています')
    mouse = FakeMouse(args.drop)
    while True:
        connection, _address = server.accept()
        buffer = b''
        while True:
            data = connection.recv(4096)
            if not data:
                break
            buffer = buffer + data
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                for reply in mouse.handle(line.decode().strip()):
                    connection.sendall((reply + '\n').encode())
        connection.close()


if __name__ == '__main__':
    main()
