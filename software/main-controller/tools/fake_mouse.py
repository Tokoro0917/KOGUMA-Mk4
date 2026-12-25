"""fake_mouse.py — mouse.py・fw.py を試すための、にせの機体(PC の上で動く)

TCP の 5000 番で待ち、走るプログラムとブートローダのふりをする(docs/ble.md の 4・6 章の返事を返す)。
使い方(2 つのターミナルで):
    python tools/fake_mouse.py
    python tools/mouse.py --port socket://localhost:5000 status
    python tools/mouse.py --port socket://localhost:5000 run turn_test 1   ← 1 秒走ったふり → status で待って get log
    python tools/mouse.py --port socket://localhost:5000 fw some.bin
    python tools/mouse.py --port socket://localhost:5000 sensor "R 104mm"   ← run 5 2 に、センサ値の記録を返す
    python tools/tune.py --port socket://localhost:5000 big90      ← ターンの調整(run turn_test 1・2・5・6 に TURN_EXIT を返す)
    python tools/tune.py --port socket://localhost:5000 fit        ← 2 本から滑りの係数を決める(隠した係数が見つかれば合っている)
--drop 30 を付けると、書き込みの 30 行目を落とす(送り直しを試す)。
--samples ファイル を付けると、get maze・get explore・get log に、そのファイルのかたまりを返す
(software/main-controller/test で ./test_output --samples ファイル と打つと、本物のコードで作った出力ができる)。

返事の形は、本物のファームウェア(App/sys/cmd.c など)に合わせる(2026-11-29):
- 走るプログラムの行は \r\n で終わる。ブートローダの行は \n で終わる(boot_uart_send)
- #STATUS は state・batt・maze・explored・log・fs・mode・link。run は #OK run モード No.
- 有線なので、走り終わってもログを自動では送らない(本物は BLE でつながっているときだけ送る。sys/mode.c の send_after_run)
"""
import argparse
import base64
import math
import random
import socket
import time
import zlib

import turn_slip      # 同じフォルダの turn_slip.py(にせの機体の滑りも、同じ式で作る)

RUN_SECONDS = 1.0     # run のあと、走っている(state=running)ふりをする長さ [秒]

# turn_test の No. → (ターンの名前, 曲がる角度 [deg])。tools/tune.py と同じ(壁センサで出口を測れるターンだけ)
TURN_OF_NUMBER = {1: ('big90', 90.0), 2: ('big180', 180.0), 5: ('out45', 45.0), 6: ('out135', 135.0)}
# にせの機体の滑りの係数(tools/turn_slip.py の式)。tune.py fit がこれを見つければ合っている
TRUE_CREEP = 0.000002        # 空回り(1000mm/s² で 0.2% 遅く。組 2 の大回り 180° の約 45000mm/s² で 9%)
TRUE_SLIP = 0.000001         # 横すべり(1000mm/s² で外へ 0.06°。同じく 2.6°)
NOISE_MM = 0.2               # 測るたびのゆらぎ [mm]


def with_end(kind, lines):
    """#BEGIN の行と中身の lines に、本物と同じ確かめの数を付けた #END の行を足す(docs/ble.md の 4.1)"""
    body = ''.join(line + '\n' for line in lines[1:]).encode()
    return lines + [f'#END {kind} crc={zlib.crc32(body):08x} len={len(body)}']


def sample_log(kind):
    """見本の走行ログ(0.5 秒分、1ms おき)。列は本物(sys/log.c)と同じ 32 列"""
    columns = ('t,x,v,v_target,a,a_target,v_L,v_R,w,w_target,angle,angle_target,i_L_target,i_R_target,i_L,i_R,'
               'duty_L,duty_R,batt,s_FL,s_L,s_R,s_FR,dist_L,dist_R,dist_F,wall_err,wall_out,fan_i,wall,phase,flags')
    lines = [f'#BEGIN LOG kind={kind} dt=0.00100 n=500 div=1 full=0', columns]
    x_mm = 0.0
    for i in range(500):
        t = i * 0.001
        v_target = min(600.0, t * 4000.0)
        v = v_target + 10.0 * math.sin(t * 60.0)
        x_mm = x_mm + v * 0.001
        w = 0.0
        if 200 <= i < 350:
            w = 900.0 * math.sin((i - 200) / 150.0 * math.pi)
        row = [f'{t:.4f}', f'{x_mm:.1f}', f'{v:.0f}', f'{v_target:.0f}', '0', '0', f'{v:.0f}', f'{v:.0f}',
               f'{w:.1f}', f'{w:.1f}', '0.0', '0.0', '800', '800', '790', '795', '30.0', '30.0', '11.820',
               '300', '1490', '952', '310', '84.0', '84.0', '120.0', '0.0', '0.0', '0', '3', '1', '0']
        lines.append(','.join(row))
    return with_end('LOG', lines)


def sample_sensor():
    """見本のセンサ値の記録(モード5 No.2 のあと。sys/sensor_record.c と同じ形)の行を作る"""
    lines = ['#BEGIN SENSOR n=1000', 'sensor,average,min,max,mm',
             'FL,3243.9,3239,3249,84.0', 'L,1490.0,1484,1497,84.0', 'R,952.0,946,958,84.0', 'FR,3240.2,3234,3248,84.0']
    return with_end('SENSOR', lines)


def sample_venue():
    """見本の倍率と 2 つの目標(モード7 No.2〜5 のあと。sys/venue.c の venue_print() と同じ形)の行を作る"""
    center = ['#BEGIN CENTER measured=1', 'sensor,scale,measured,home',
              'FL,1.0110,915.0,905.0', 'L,0.9979,1457.0,1460.0', 'R,1.0098,823.0,815.0', 'FR,0.9992,1254.0,1255.0']
    reference = ['#BEGIN WALLREF set=1', 'sensor,raw,home', 'L,1450.0,1460', 'R,820.0,815']
    front = ['#BEGIN FRONTREF set=1', 'sensor,raw,home', 'FL,3250.0,3289', 'FR,3310.0,3304']
    return with_end('CENTER', center) + with_end('WALLREF', reference) + with_end('FRONTREF', front)


def read_sample_blocks(path):
    """test_output --samples が作ったファイルから、種類ごとのかたまり(#BEGIN 〜 #END の行の並び)を読む"""
    blocks = {}
    current = None
    for raw_line in open(path, encoding='utf-8'):
        line = raw_line.rstrip('\r\n')
        if line.startswith('#BEGIN '):
            current = [line]
        elif current is not None:
            current.append(line)
            if line.startswith('#END'):
                blocks[current[0].split()[1]] = current
                current = None
    return blocks


def run_target(words):
    """run の言葉から (モード, No.) を決める(sys/cmd.c の parse_run_target と同じ)。わからなければ None"""
    if len(words) >= 2 and words[1] == 'explore':
        return 0, 1
    if len(words) >= 3 and words[1] == 'fast':
        return 1, int(words[2])
    if len(words) >= 3 and words[1] == 'turn_test':
        return 3, int(words[2])
    if len(words) >= 3 and words[1].isdigit():
        return int(words[1]), int(words[2])
    return None


def app_lines(lines):
    """走るプログラムの行は \r\n で終わる(下の main で \n を足すので、ここでは \r を足す)"""
    return [line + '\r' for line in lines]


class FakeMouse:
    """1 行受けるごとに、返す行のリストを作る"""

    def __init__(self, drop_line, samples):
        self.in_boot = False
        self.params = {'turn.fix_heading': ('1', '0..1', '1 = big/diagonal turns end exactly on the maze direction')}
        self.drop_line = drop_line
        self.samples = samples            # test_output --samples のかたまり(なければ {})
        self.line_count = 0
        self.image = bytearray()
        self.length = 0
        self.crc = 0
        self.written_until = 0
        self.gap_reported = -1
        self.mode = (0, 0)                # 今のモードと No.
        self.run_until = 0.0              # この時刻までは「走っている」
        self.log = sample_log('run')      # get log で返すログ
        self.log_rows = 500               # #STATUS の log=(ログの行の数。走るたびに変わる)。初めから前の走りのログがあることにする

    def status_line(self):
        state = 'idle'
        if time.time() < self.run_until:
            state = 'running'
        return (f'#STATUS state={state} batt=11.82 maze=16x16 explored=0 log={self.log_rows} fs=none '
                f'mode={self.mode[0]}.{self.mode[1]} link=0')

    def handle(self, line):
        if self.in_boot:
            return self.handle_boot(line)
        replies = app_lines(self.handle_app(line))
        if self.in_boot:
            # fw begin で、走るプログラムが印を書いてリセットした → ブートローダが #BOOT ready を出す(\n で終わる)
            replies.append('#BOOT ready')
        return replies

    def handle_app(self, line):
        if line == 'status':
            return [self.status_line()]
        if line == 'stats':
            # 本物(sys/cmd.c の command_stats)と同じ項目と並び
            return ['#STATS n20k=20000 n4k=4000 busy20k_us=6 busy4k_us=70 period4k_us=249..251 encL=0 encR=0 '
                    'encErrL=0 encErrR=0 imuErr=0 gyro_deg=0.03 iL_mA=2 iR_mA=-1 batt=11.82 rxErr=0 rxDrop=0 txDrop=0']
        if time.time() < self.run_until and line != 'stop':
            return ['#ERR busy']
        if line.startswith('set '):
            words = line.split()
            old = self.params.get(words[1], ('0', '0..1', ''))
            self.params[words[1]] = (words[2], old[1], old[2])
            return ['#OK set ' + words[1]]
        if line == 'save':
            return ['#OK save']
        if line == 'get params':
            result = []
            for name in self.params:
                value, limits, description = self.params[name]
                result.append(f'{name}={value} ({limits}) {description}')
            return result + ['#OK get params']
        if line == 'get log':
            if self.log_rows == 0:
                return ['#ERR no log']
            return self.log
        if line in ('get maze', 'get explore'):
            kind = line.split()[1].upper()
            if kind in self.samples:
                return self.samples[kind]
            return ['#ERR fake_mouse: ' + kind + ' はない(--samples ファイル で渡す)']
        if line.startswith('run '):
            target = run_target(line.split())
            if target is None:
                return ['#ERR unknown run']
            self.mode = target
            if target == (5, 2):
                return ['#OK run 5 2'] + sample_sensor()     # 本物は、手をかざして離すと 1 秒測って出す
            if target in ((7, 2), (7, 3), (7, 4), (7, 5)):
                return [f'#OK run 7 {target[1]}'] + sample_venue()   # 本物は、2 秒待って 1 秒測ってから出す(No.5 はすぐ)
            if target[0] == 3 and target[1] in TURN_OF_NUMBER:
                return [f'#OK run 3 {target[1]}'] + self.turn_exit(line)   # 本物は、止まったところで測って出す
            # 走ったふり: RUN_SECONDS のあいだ running。ログを取り直す(行の数が変わる)
            self.run_until = time.time() + RUN_SECONDS
            self.log = self.samples.get('LOG', sample_log('run'))
            self.log_rows = self.log_rows + 500
            return [f'#OK run {target[0]} {target[1]}']
        if line.startswith('fw begin '):
            self.in_boot = True            # 印を書いてリセットしたふり
            return ['#REBOOT bootloader']  # 本物と同じ(sys/cmd.c → ブートローダ。#BOOT ready は上の handle で足す)
        return ['#ERR unknown command: ' + line]

    def param(self, name):
        """値 name を数で返す(まだ set されていなければ 0)"""
        return float(self.params.get(name, ('0', '', ''))[0])

    def turn_exit(self, line):
        """run turn_test <No.> 名前=値 …: 出口のずれを作って、TURN_EXIT のかたまりを返す(App/sys/turn_test.c と同じ形)。
        何も足さないときのずれは、TRUE_CREEP・TRUE_SLIP の滑りから tools/turn_slip.py で計算する。
        足した分(*_ADJUST_MM・turn.*・機体の滑りの補正 slip.creep・slip.angle)の効き目は tools/tune.py の先頭のコメントの式
        (前距離を d 長くすると、前へ d × cosθ、左へ −d × sinθ。後距離を d 長くすると、前へ d)"""
        words = line.split()
        number = int(words[2])
        name, angle_deg = TURN_OF_NUMBER[number]
        pre_mm = self.param(f'turn.{name}.pre_mm')
        post_mm = self.param(f'turn.{name}.post_mm')
        turn_set = int(self.param('turn.test_set'))
        robot_creep = self.param('slip.creep')
        robot_slip = self.param('slip.angle')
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
        if turn_set < 1:
            turn_set = 1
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
        lines = [f'#BEGIN TURN_EXIT no={number} set={turn_set} diag=0',
                 'left_shift_mm,front_gap_mm,wall_angle_deg,imu_angle_error_deg,wall_L,wall_R,wall_F,'
                 'left_mm,right_mm,front_left_mm,front_right_mm',
                 f'{shift_mm:.1f},{gap_mm:.1f},0.30,0.05,1,1,1,{left_mm:.1f},{right_mm:.1f},{front_mm:.1f},{front_mm:.1f}']
        return with_end('TURN_EXIT', lines)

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
            self.gap_reported = -1         # ブートローダと同じく、fw begin で初めにもどす
            return ['#OK fw begin']
        if line.startswith('@'):
            return []                      # nRF52832 からの行には返事をしない(ブートローダと同じ)
        if line == 'fw end':
            crc = zlib.crc32(bytes(self.image))
            if crc != self.crc:
                return [f'#ERR fw crc {crc:08x}']   # ブートローダと同じく、計算した CRC を付ける
            self.in_boot = False           # 走るプログラムへ
            # 書けたら、走るプログラムが動き出す(起動の行と #STATUS。sys/app.c。走るプログラムの行は \r\n で終わる)
            return ['#OK fw end'] + app_lines(['KOGUMA-Mk4 boot (SYSCLK 240000000 Hz)', self.status_line()])
        if line.startswith('fw '):
            words = line.split()
            position = int(words[1])
            data = base64.b64decode(words[2])
            if position > self.written_until:
                if self.gap_reported == self.written_until:
                    return []
                self.gap_reported = self.written_until
                return [f'#ERR fw gap {self.written_until}']
            self.image[position:position + len(data)] = data
            end = position + len(data)
            if end > self.written_until:
                self.written_until = end
            # 4KB の区切りを越える行か最後の行で、そこまで途切れずに書けていれば返す(ブートローダの boot_lines.c と同じ。
            # 送り直された行にも返す。2026-11-29)
            ack_line = end // 4096 > position // 4096 or end == self.length
            if ack_line and end <= self.written_until:
                return [f'#OK fw {end}']
            return []
        if line == 'status':
            return ['#BOOT ready']
        if line == '':
            return []                      # 空の行には返事をしない(ブートローダと同じ)
        return ['#ERR boot: fw begin・fw・fw end・status だけ']   # ブートローダと同じ文


def main():
    parser = argparse.ArgumentParser(description='にせの機体')
    parser.add_argument('--drop', type=int, default=0, help='書き込みの何行目を落とすか(0 なら落とさない)')
    parser.add_argument('--samples', help='get maze・get explore・get log で返すかたまりのファイル(test_output --samples で作る)')
    args = parser.parse_args()
    samples = {}
    if args.samples:
        samples = read_sample_blocks(args.samples)
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('localhost', 5000))
    server.listen(1)
    print('localhost:5000 で待っています')
    mouse = FakeMouse(args.drop, samples)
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
