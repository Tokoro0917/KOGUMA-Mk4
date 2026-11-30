"""run_test.py — ブートローダの行の処理(App/boot_lines.c)を PC の上で試す(2026-11-30)

使い方(software/bootloader/test で):
    cc -std=c11 -Wall -Wextra -I../App -o test_lines test_lines.c ../App/boot_lines.c ../App/base64.c ../App/crc32.c
    python3 run_test.py ./test_lines

tools/fw.py と同じ送り方(4KB の区切りを越えるまでの行を送り、#OK fw <位置> を待つ。来なければ 3 回まで送り直す)で、
行を落としたとき・返事が PC に届かなかったときでも、最後まで書けて CRC が合う(#OK fw end)かを見る。
あわせて、Flash に書くのが、まとまりの最後の行を受けたときだけ(1 まとまりに 1 回)かを見る
(Flash を書いているあいだは文字を受けられないため。App/boot_lines.c の先頭のコメント)。
"""
import base64
import os
import select
import subprocess
import sys
import zlib

LINE_BYTES = 192     # tools/fw.py と同じ
ACK_EVERY = 4096


def make_groups(image):
    """fw.py と同じに、行をまとまり(4KB の区切りを越えるまで)に分ける: [(まとまりの終わりの位置, [(位置, 行), …]), …]"""
    groups = []
    position = 0
    while position < len(image):
        lines = []
        end = position
        while end < len(image):
            chunk = image[end:end + LINE_BYTES]
            lines.append((end, f'fw {end} {base64.b64encode(chunk).decode()}\n'))
            end = end + len(chunk)
            if end // ACK_EVERY > position // ACK_EVERY:
                break
        groups.append((end, lines))
        position = end
    return groups


def run(name, program, image, drop_lines=(), drop_acks=()):
    """1 つの場合を試す。drop_lines の位置の行は 1 回目だけ送らない。drop_acks の位置の #OK は 1 回目だけ届かなかったことにする"""
    process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, bufsize=1)

    def send(text):
        process.stdin.write(text)
        process.stdin.flush()

    def read_replies(wait_s):
        replies = []
        while select.select([process.stdout], [], [], wait_s)[0]:
            line = process.stdout.readline()
            if not line:
                break
            replies.append(line.strip())
        return replies

    send(f'fw begin {len(image)} {zlib.crc32(image):08x}\n')
    if read_replies(0.05) != ['#OK fw begin']:
        print(f'{name}: 失敗(fw begin)')
        return False
    dropped_lines = set()
    dropped_acks = set()
    resend_count = 0
    groups = make_groups(image)
    for end, lines in groups:
        done = False
        for attempt in range(3):
            replies = []
            for offset, line in lines:
                if offset in drop_lines and offset not in dropped_lines:
                    dropped_lines.add(offset)
                    continue
                send(line)
                replies.extend(read_replies(0.01))
            replies.extend(read_replies(0.05))
            done = f'#OK fw {end}' in replies
            if done and end in drop_acks and end not in dropped_acks:
                dropped_acks.add(end)
                done = False
            if done:
                break
            resend_count = resend_count + 1
        if not done:
            print(f'{name}: 失敗(送り直しても #OK fw {end} が来ない)')
            process.kill()
            return False
    send('fw end\n')
    replies = read_replies(0.05)
    process.stdin.close()
    counts = process.stderr.read().strip()
    process.wait()
    good = replies == ['#OK fw end'] and f'write={len(groups)} bad=0 finished=1' == counts
    result = '失敗'
    if good:
        result = '成功'
    print(f'{name}: {result}(返事 {replies}、送り直し {resend_count} 回、まとまり {len(groups)} 個、{counts})')
    return good


def main():
    program = sys.argv[1]
    image = os.urandom(50 * 1024 + 100)
    results = [
        run('ふつうに送る', program, image),
        run('まとまりの途中の行を 1 つ落とす', program, image, drop_lines={LINE_BYTES * 30}),
        run('まとまりの最後の行を落とす', program, image, drop_lines={LINE_BYTES * 21}),
        run('#OK が PC に届かない(2 か所)', program, image, drop_acks={4224, 8256}),
        run('最後のまとまりの #OK が届かない', program, image, drop_acks={len(image)}),
        run('16 の倍数でない小さいプログラム', program, os.urandom(300)),
    ]
    if all(results):
        print('すべて成功')
    else:
        print('失敗あり')
        sys.exit(1)


if __name__ == '__main__':
    main()
