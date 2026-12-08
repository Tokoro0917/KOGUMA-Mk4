"""mouse.py — 機体をコマンドで動かす道具(無線 BLE でも、有線のシリアルでも)

ビューア(software/viewer/viewer.html)はボタンで使うもの、これはコマンドで使うもの。
Claude が作者の PC の上で動かして、書き込み → 走らせる → ログを取る → 値を直す、をくり返せるように作った(2026-11-28)。
作者がターミナルで使ってもよい。

使い方(software/main-controller で。つなぎ方の --ble・--port は、status などの前に書く。省くと --ble):
    python tools/mouse.py status                       ← 機体の状態(#STATUS)
    python tools/mouse.py --port COM5 status           ← 有線で
    python tools/mouse.py send "set turn.big90.post_mm 0.5"   ← 1 行送って、返事を表示
    python tools/mouse.py send "get params" --seconds 3      ← 3 秒の間、返事を表示
    python tools/mouse.py log                          ← 最後のログを取って logs/ に保存(get log)
    python tools/mouse.py explore                      ← 探索の判断のログを取って保存(get explore)
    python tools/mouse.py sensor "R 104mm"             ← 壁センサを 1 秒測って、メモを付けて保存(run 5 2。手をかざして離すと測る)
                                                         メモは tools/wall_table.py が読む形(R・L・F・FL・FR と距離)
    python tools/mouse.py run turn_test 1 turn.big90.post_mm=0.5   ← 走らせて、終わったら届くログを保存
    (有線では、走り終わりにログが自動で来ないので、status で走り終わりを待ってから get log で取る)
    python tools/mouse.py maze                         ← 迷路を取って保存(get maze)
    (機体が #ERR を返したら、待たずに止まる。走っているあいだに送ると #ERR busy)
    python tools/mouse.py listen --seconds 60          ← 60 秒の間、届いたものを表示・保存
    python tools/mouse.py listen --seconds 60 --save   ← 届いた行を全部、logs/日時_listen.txt にも残す
                                                         (#BEGIN 〜 #END の形でない出力。起動の行・モーターの同定の表など)
    python tools/mouse.py fw KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin   ← プログラムを書き込む(fw.py と同じ)
    python tools/mouse.py show logs/20261128-061247_log_run.txt        ← 保存したログのまとめ(つながなくてよい)
    python tools/mouse.py show logs/… --cols t,v,v_target --from 0.5 --to 0.8 --every 10   ← 列を選んで表に
つなぎ方:
    --ble              名前が KOGUMA-MK4 の機体(--ble KOGUMA-2 で名前を指定)
    --port COM5        有線(STLINK の仮想 COM ポート)。ビューアで同じポートを開いていると使えない
いるもの: pip install bleak pyserial

届いた #BEGIN 〜 #END のかたまり(LOG・MAZE・EXPLORE など)は、ビューアと同じ名前で logs/ に保存する。
"""
import argparse
import asyncio
import os
import sys
import time
import zlib

import fw   # 同じフォルダの fw.py(つなぎ方と書き込みの手順を使う)

# 保存する場所: software/main-controller/logs。環境変数 KOGUMA_LOGS_DIR があれば、そこ(試すとき。test/check_bringup_commands.py)
LOGS_DIR = os.environ.get('KOGUMA_LOGS_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs'))


class BlockSaver:
    """届いた行から #BEGIN 〜 #END のかたまりを見つけて、logs/ にファイルで保存する"""

    def __init__(self, memo=''):
        self.memo = memo        # ファイルの 1 行目に「# memo: …」として書くメモ(sensor のとき。なければ '')
        self.lines = None       # かたまりの途中なら、そこまでの行。外なら None
        self.name = ''          # ファイルの名前(#BEGIN を見たときに決める)
        self.saved = []         # 保存したファイル
        self.all_lines = None   # listen --save のとき、届いた行を全部ためる(そうでなければ None)
        self.bad = []           # 確かめの数(#END の crc=・len=)が合わなかったファイル

    def add(self, line):
        if self.all_lines is not None:
            self.all_lines.append(line)
        # かたまりの中身の行は # で始まらない。かたまりの途中に #END 以外の # の行(#BEGIN・#STATUS・#ERR など)が来たら、
        # #END の行が途中で欠けたので、そのかたまりは「途中で切れた」として閉じる(閉じないと、あとの返事を全部飲み込んで、
        # 待ちが終わらなくなる。2026-11-29)
        if self.lines is not None and line.startswith('#') and not line.startswith('#END'):
            self.close_cut_off()
        if line.startswith('#BEGIN '):
            self.lines = [line]
            self.name = self.make_name(line)
        elif self.lines is not None:
            self.lines.append(line)
            if line.startswith('#END'):
                self.save()

    def close_cut_off(self):
        """#END が来ないまま終わったかたまりを、名前に _cut を付けて残し、よくなかったものに入れる"""
        self.name = self.name.replace('.txt', '_cut.txt')
        self.lines.append('#END (途中で切れた。mouse.py が閉じた)')
        self.save()
        print('[注意] かたまりの #END が来ないまま、次の行が来た(途中で切れた)。もう一度取ってください')

    def make_name(self, begin_line):
        """ビューアと同じ形の名前: 20261128-061247_log_run.txt(LOG のときだけ種類を付ける)"""
        words = begin_line.split()
        block_type = words[1].lower()                 # log・maze・explore など
        kind = ''
        for word in words[2:]:
            if word.startswith('kind='):
                kind = '_' + word[5:]
        memo = ''
        if self.memo:
            memo = '_' + self.memo.replace(' ', '-')     # ToraNeko のビューアと同じく、メモの空白は - にする
        return time.strftime('%Y%m%d-%H%M%S') + '_' + block_type + kind + memo + '.txt'

    def check_crc(self):
        """#END の行の crc=・len= と、あいだの行(行 + '\\n')の CRC32・長さがあっているか(docs/ble.md の 4.1)。
        crc= のない古いファームウェアなら True"""
        words = self.lines[-1].split()
        expected_crc = None
        expected_len = None
        for word in words:
            if word.startswith('crc='):
                expected_crc = int(word[4:], 16)
            if word.startswith('len='):
                expected_len = int(word[4:])
        if expected_crc is None or expected_len is None:
            return True
        body = ''.join(line + '\n' for line in self.lines[1:-1]).encode()
        return zlib.crc32(body) == expected_crc and len(body) == expected_len

    def save_all(self):
        """listen --save でためた行を全部、logs/日時_listen.txt に書く"""
        os.makedirs(LOGS_DIR, exist_ok=True)
        path = os.path.join(LOGS_DIR, time.strftime('%Y%m%d-%H%M%S') + '_listen.txt')
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(self.all_lines) + '\n')
        print(f'[保存しました] {os.path.relpath(path)}(届いた行を全部。{len(self.all_lines)} 行)')

    def save(self):
        os.makedirs(LOGS_DIR, exist_ok=True)
        path = os.path.join(LOGS_DIR, self.name)
        # 同じ秒に 2 つ届いたときは、後ろに _2 を付ける
        number = 2
        while os.path.exists(path):
            path = os.path.join(LOGS_DIR, self.name.replace('.txt', f'_{number}.txt'))
            number = number + 1
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            if self.memo:
                f.write('# memo: ' + self.memo + '\n')   # tools/wall_table.py が、ここから距離を読む
            f.write('\n'.join(self.lines) + '\n')
        rows = len(self.lines) - 3                    # #BEGIN・列の名前・#END を除いた行の数(だいたい)
        print(f'[保存しました] {os.path.relpath(path)}({rows} 行)')
        self.saved.append(path)
        if self.name.endswith('_cut.txt'):
            self.bad.append(path)        # 途中で切れたかたまり(close_cut_off)
        elif not self.check_crc():
            print('[注意] 確かめの数(crc・len)が合わない。途中の文字が抜けた・化けたかもしれないので、もう一度取ってください')
            self.bad.append(path)
        self.lines = None


async def open_link(args):
    """--ble か --port でつなぐ"""
    if args.port:
        print(f'有線でつなぎます: {args.port}({args.baud})')
        return fw.SerialLink(args.port, args.baud)
    link = fw.BleLink()
    await link.open(args.ble)
    return link


async def receive(link, saver, timeout_s, until):
    """timeout_s 秒の間、届いた行を表示して、かたまりを保存する。
    until が与えられていれば、その文字で始まる行が来たところで止まる。止まった行(なければ None)を返す。
    #ERR の行が来たときも止まる(断られたのに、#END LOG などを待ち続けないため)。
    #BEGIN 〜 #END のかたまりの途中では止まらない(until が '#' のとき、#BEGIN MAZE で止まって、
    迷路を保存しそこねないように。2026-11-29)。かたまりは #END の行で終わり、そこで止まれる"""
    end = time.time() + timeout_s
    while time.time() < end:
        line = await link.read_line(end - time.time())
        if line is None:
            break
        line = line.replace('\x11', '').replace('\x13', '')    # XON・XOFF が混ざっても消す
        saver.add(line)
        # かたまりの中身(数千行)は表示しない。#BEGIN と #END だけ
        if saver.lines is None or line.startswith('#BEGIN'):
            print(line)
        if saver.lines is not None:
            continue            # かたまりの途中(#BEGIN の行もここ)。#END まで受ける
        if until is not None and line.startswith(until):
            return line
        if until is not None and line.startswith('#ERR'):
            return line
    return None


async def command_send(link, saver, text, timeout_s, until):
    """1 行送って、返事を待つ"""
    print('>', text)
    await link.send(text + '\n')
    reply = await receive(link, saver, timeout_s, until)
    if until is not None and reply is None:
        print(f'[{timeout_s} 秒待ったが「{until}」が来ない]')
        return False
    if until is not None and until != '#' and reply.startswith('#ERR'):
        return False        # 断られた(返事はもう表示してある)
    return True


def status_value(line, name):
    """#STATUS の行の name= の値(state= なら running・idle・failsafe、log= ならログの行の数)。なければ ''"""
    for word in line.split():
        if word.startswith(name + '='):
            return word[len(name) + 1:]
    return ''


async def ask_status(link, saver):
    """status を送って、#STATUS の行を返す(来なければ None)"""
    await link.send('status\n')
    reply = await receive(link, saver, 2.0, '#STATUS')
    if reply is not None and reply.startswith('#STATUS'):
        return reply
    return None


async def command_run_wired(link, saver, words, timeout_s):
    """有線で走らせて、走り終わったらログを取る。
    機体は、走り終わりのログを BLE でつながっているときだけ自動で送る(sys/mode.c の send_after_run。有線では @link up が
    来ないので送らない)。そこで有線では、0.5 秒ごとに status を送って走り終わりを待ち、get log でログを取る。
    走り終わりは、次のどちらかで知る:
      - 走っていた(state=running)のが、running でなくなった
      - running でないときに、ログの行の数(log=)が走る前と変わっていた(0.5 秒より短い走りで、running を見のがしたとき。
        走るたびにログを取り直すので、行の数が変わる)"""
    before = await ask_status(link, saver)
    if before is None:
        # 走る前のログの行の数がわからないと、走り終わりをまちがえる(前の走りのログを、今の走りのものとして取ってしまう)
        print('[走る前の status の返事が来ない。もう一度動かしてください]')
        return False
    log_count_before = status_value(before, 'log')
    ok = await command_send(link, saver, 'run ' + words, 5.0, '#OK run')
    if not ok:
        return False
    print('手をかざして離すと走り出します。走り終わるのを待ちます(0.5 秒ごとに status を見る)')
    end = time.time() + timeout_s
    seen_running = False
    finished = False
    while time.time() < end and not finished:
        reply = await ask_status(link, saver)
        if reply is not None:
            state = status_value(reply, 'state')
            log_count = status_value(reply, 'log')
            if state == 'running':
                seen_running = True
            elif seen_running:
                finished = True     # 走っていたのが、止まった(idle か failsafe)
            elif log_count != log_count_before:
                finished = True     # running を見のがしたが、ログが変わっていた
        if not finished:
            await asyncio.sleep(0.5)
    if not finished:
        print(f'[{timeout_s} 秒待ったが、走り終わらない]')
        return False
    return await command_send(link, saver, 'get log', 60.0, '#END LOG')


async def command_fw(link, path):
    """プログラムを書き込む(fw.py の main と同じ手順)"""
    image = open(path, 'rb').read()
    crc = zlib.crc32(image)
    header = f'fw begin {len(image)} {crc:08x}\n'
    print(f'{path}: {len(image)} バイト、CRC32 {crc:08x}')
    start = time.time()
    await fw.enter_bootloader(link, header)
    await fw.send_image(link, image)
    await link.send('fw end\n')
    reply = await fw.wait_for(link, '#OK fw end', 10.0)
    if reply != '#OK fw end':
        print(f'最後の確かめで失敗: {reply}(もう一度動かせば書き直せる)')
        return False
    print(f'書けました({time.time() - start:.1f} 秒)')
    # 走るプログラムが起動して #STATUS を送ってくるのを待つ
    reply = await fw.wait_for(link, '#STATUS', 5.0)
    if reply is None:
        print('[走るプログラムから #STATUS が来ない]')
        return False
    print(reply)
    return True


def read_blocks(path):
    """ファイルから #BEGIN 〜 #END のかたまりを全部読む。1 つずつ {'head': …, 'columns': […], 'rows': [[…], …]}"""
    blocks = []
    block = None
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.strip()
        if line.startswith('#BEGIN '):
            block = {'head': line, 'columns': None, 'rows': []}
        elif block is not None and line.startswith('#END'):
            blocks.append(block)
            block = None
        elif block is not None and line:
            cells = line.split(',')
            if block['columns'] is None:
                block['columns'] = cells
            else:
                block['rows'].append(cells)
    return blocks


def to_number(text):
    """数にする(数でなければ None)"""
    try:
        return float(text)
    except ValueError:
        return None


def show_summary(block):
    """列ごとに、はじめ・おわり・最小・最大・平均を表示する"""
    columns = block['columns'] or []
    rows = block['rows']
    print(block['head'])
    print(f'{len(rows)} 行、{len(columns)} 列')
    # 日本語の字は 2 文字分の幅なので、そのぶん幅を小さくしてそろえる
    print(f'{"列":<13}{"はじめ":>8}{"おわり":>8}{"最小":>9}{"最大":>9}{"平均":>9}')
    for column_index in range(len(columns)):
        values = []
        for row in rows:
            if column_index < len(row):
                value = to_number(row[column_index])
                if value is not None:
                    values.append(value)
        if len(values) == 0:
            print(f'{columns[column_index]:<14}(数でない)')
            continue
        average = sum(values) / len(values)
        print(f'{columns[column_index]:<14}{values[0]:>11.4g}{values[-1]:>11.4g}'
              f'{min(values):>11.4g}{max(values):>11.4g}{average:>11.4g}')


def show_table(block, wanted, time_from, time_to, every):
    """選んだ列だけを、CSV の形で表示する(t が time_from〜time_to の行を、every 行に 1 行)"""
    columns = block['columns'] or []
    indexes = []
    for name in wanted:
        if name not in columns:
            sys.exit(f'列 {name} がない。ある列: {",".join(columns)}')
        indexes.append(columns.index(name))
    time_index = -1
    if 't' in columns:
        time_index = columns.index('t')
    print(','.join(wanted))
    count = 0       # 0 のときに表示する。every になったら 0 に戻す
    for row in block['rows']:
        if time_index >= 0:
            t = to_number(row[time_index])
            if t is not None and time_from is not None and t < time_from:
                continue
            if t is not None and time_to is not None and t > time_to:
                continue
        if count == 0:
            cells = []
            for index in indexes:
                cells.append(row[index])
            print(','.join(cells))
        count = count + 1
        if count >= every:
            count = 0


def command_show(args):
    """保存したログを表示する(機体にはつながない)"""
    blocks = read_blocks(args.file)
    if len(blocks) == 0:
        sys.exit('#BEGIN 〜 #END のかたまりがない')
    if args.block > len(blocks):
        sys.exit(f'かたまりは {len(blocks)} 個しかない')
    if args.cols:
        show_table(blocks[args.block - 1], args.cols.split(','), args.time_from, args.time_to, args.every)
        return
    if len(blocks) > 1:
        print(f'かたまりが {len(blocks)} 個ある(--block で選べる)')
        for number in range(len(blocks)):
            print(f'  {number + 1}: {blocks[number]["head"]}({len(blocks[number]["rows"])} 行)')
        print()
    show_summary(blocks[args.block - 1])


async def main():
    parser = argparse.ArgumentParser(description='KOGUMA MK4 をコマンドで動かす')
    parser.add_argument('--ble', nargs='?', const='KOGUMA-MK4', default='KOGUMA-MK4', help='無線で(名前。初めは KOGUMA-MK4)')
    parser.add_argument('--port', help='有線で(COM5、/dev/ttyACM0 など)')
    parser.add_argument('--baud', type=int, default=1000000, help='有線の速さ(初めは 1000000。機体の App/drv/uart.c と同じ)')
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('status', help='機体の状態')
    p = sub.add_parser('send', help='1 行送って、返事を表示')
    p.add_argument('text')
    p.add_argument('--until', help='この文字で始まる行が来るまで待つ(初めは #OK・#ERR・#STATUS のどれか)')
    p.add_argument('--seconds', type=float, default=3.0, help='待つ長さ(秒)')
    sub.add_parser('log', help='最後のログを取って保存(get log。Flash に残るログは 1 つだけ)')
    sub.add_parser('explore', help='探索の判断のログを取って保存(get explore)')
    sub.add_parser('maze', help='迷路を取って保存(get maze)')
    p = sub.add_parser('sensor', help='壁センサを 1 秒測って、メモを付けて保存(run 5 2)')
    p.add_argument('memo', help='測った置き方("R 104mm" など。tools/wall_table.py が読む)')
    p.add_argument('--seconds', type=float, default=60.0, help='待つ長さ(秒)')
    p = sub.add_parser('run', help='走らせて、終わったら届くログを保存')
    p.add_argument('words', nargs='+', help='run のあとに付けるもの(turn_test 1 turn.big90.post_mm=0.5 など)')
    p.add_argument('--seconds', type=float, default=180.0, help='待つ長さ(秒)')
    p = sub.add_parser('listen', help='届いたものを表示・保存')
    p.add_argument('--seconds', type=float, default=30.0)
    p.add_argument('--save', action='store_true', help='届いた行を全部、logs/日時_listen.txt にも残す')
    p = sub.add_parser('fw', help='プログラムを書き込む')
    p.add_argument('bin')
    p = sub.add_parser('show', help='保存したログを表示(つながない)')
    p.add_argument('file')
    p.add_argument('--block', type=int, default=1, help='ファイルにかたまりが何個もあるとき、何番目か')
    p.add_argument('--cols', help='表にする列(カンマで区切る)')
    p.add_argument('--from', dest='time_from', type=float, help='t がこの秒から')
    p.add_argument('--to', dest='time_to', type=float, help='t がこの秒まで')
    p.add_argument('--every', type=int, default=1, help='何行に 1 行を表示するか')
    args = parser.parse_args()

    if args.command == 'show':
        command_show(args)
        return

    link = await open_link(args)
    memo = ''
    if args.command == 'sensor':
        memo = args.memo
    saver = BlockSaver(memo)
    ok = True
    if args.command == 'status':
        ok = await command_send(link, saver, 'status', 3.0, '#STATUS')
    elif args.command == 'send':
        until = args.until
        if until is None:
            # 何も言われなければ、#OK・#ERR・#STATUS のどれかが来るまで(来なければ --seconds の間)
            until = '#'
        ok = await command_send(link, saver, args.text, args.seconds, until)
        if args.until is None:
            ok = True       # get params のように # で始まらない返事もあるので、来なくても失敗にしない
    elif args.command == 'log':
        ok = await command_send(link, saver, 'get log', 60.0, '#END LOG')
    elif args.command == 'explore':
        ok = await command_send(link, saver, 'get explore', 60.0, '#END EXPLORE')
    elif args.command == 'maze':
        ok = await command_send(link, saver, 'get maze', 60.0, '#END MAZE')
    elif args.command == 'sensor':
        print('機体の前に手をかざして離すと、1 秒測ります')
        ok = await command_send(link, saver, 'run 5 2', args.seconds, '#END SENSOR')
    elif args.command == 'run':
        if args.port:
            ok = await command_run_wired(link, saver, ' '.join(args.words), args.seconds)
        else:
            ok = await command_send(link, saver, 'run ' + ' '.join(args.words), args.seconds, '#END LOG')
    elif args.command == 'listen':
        if args.save:
            saver.all_lines = []
        await receive(link, saver, args.seconds, None)
        if args.save:
            saver.save_all()
    elif args.command == 'fw':
        ok = await command_fw(link, args.bin)
    await link.close()
    if not ok or saver.bad:
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())
