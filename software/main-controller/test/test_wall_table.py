#!/usr/bin/env python3
"""
test_wall_table.py — tools/wall_table.py のテスト(test/ の make で走る。2026-11-29)

1. 今の仮の表(App/ctrl/wall_dist.c)の点で測ったことにした記録を作り、同じ表が出るか
2. そのとき、横の壁の補正の強さが今の値のまま(1.000 倍)になるか
3. 値を全部 2 倍にした記録では、傾きも 2 倍なので、強さが 0.5 倍になるか(ファイルは * で渡す。道具の中で広げる)
4. メモの形が違う記録は使わないか
5. tools/mouse.py の sensor が保存したファイル(1 行目にメモ)を、そのまま読めるか
6. tools/mouse.py の listen --save が、#BEGIN 〜 #END の形でない行も全部残すか
7. tools/mouse.py が、#END の欠けたかたまりを、次の # の行で「途中で切れた」として閉じるか(2026-11-29)
8. edge・center・front で測った記録から、家の値を出すか。表には混ぜないか(2026-12-24)
9. --check が、合っている表を OK、ずれた表を NG にし、同じメモなら新しいほうを見るか(2026-12-24)
10. 前壁合わせの合わせやすさ: 値が 1% 変わったときのずれを出し、大きければ「注意」を出すか(2026-12-25)
"""
import io
import os
import re
import sys
import tempfile
import zlib
import contextlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import wall_table  # noqa: E402
import mouse  # noqa: E402

WALL_DIST_C = os.path.join(HERE, '..', 'KOGUMA-Mk4', 'App', 'ctrl', 'wall_dist.c')

s_failed = 0


def check(ok, text):
    """ok が真なら「成功」、偽なら「失敗」と出す"""
    global s_failed
    if ok:
        print(f"成功: {text}")
    else:
        print(f"失敗: {text}")
        s_failed = s_failed + 1


def read_current_tables():
    """wall_dist.c の表を読み、{センサの名前: (距離の並び, 値の並び)} を返す"""
    text = open(WALL_DIST_C, encoding='utf-8').read()
    tables = {}
    for name, table in wall_table.TABLE_NAMES.items():
        distance_text = re.search(r'static const float ' + table + r'_MM\[[A-Z_]+\] = \{([^}]*)\}', text).group(1)
        value_text = re.search(r'static const int32_t ' + table + r'_VALUE\[[A-Z_]+\] = \{([^}]*)\}', text).group(1)
        distances = [float(v) for v in distance_text.split(',')]
        values = [int(v) for v in value_text.split(',')]
        tables[name] = (distances, values)
    return tables


def write_records(folder, tables, value_scale):
    """表の点ごとに、センサ値の記録のファイルを 1 つずつ作る(値は value_scale 倍)。ファイルの名前の並びを返す"""
    paths = []
    for name, (distances, values) in tables.items():
        for distance, value in zip(distances, values):
            path = os.path.join(folder, f'{name}_{distance:g}.txt')
            with open(path, 'w', encoding='utf-8') as f:
                f.write(f'# memo: {name} {distance:g}mm\n')
                f.write('#BEGIN SENSOR n=1000\n')
                f.write('sensor,average,min,max,mm\n')
                f.write(f'{name},{value * value_scale:.1f},0,0,0\n')
                f.write('#END SENSOR crc=00000000 len=0\n')
            paths.append(path)
    return paths


def run_tool(paths):
    """wall_table.py を走らせ、出たもの(文字)を返す"""
    out = io.StringIO()
    old_argv = sys.argv
    sys.argv = ['wall_table.py'] + paths
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        wall_table.main()
    sys.argv = old_argv
    return out.getvalue()


def write_sensor_file(folder, name, memo, rows):
    """センサ値の記録のファイルを 1 つ作る。rows は {センサの名前: (平均, 機体が出した距離)}。ファイルの名前を返す"""
    path = os.path.join(folder, name)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(f'# memo: {memo}\n#BEGIN SENSOR n=1000\nsensor,average,min,max,mm\n')
        for sensor in rows:
            f.write(f'{sensor},{rows[sensor][0]:.1f},0,0,{rows[sensor][1]:.1f}\n')
        f.write('#END SENSOR crc=00000000 len=0\n')
    return path


def run_check(folder):
    """wall_table.py --check を走らせ、(終わりのコード, 出たもの) を返す"""
    out = io.StringIO()
    old_argv = sys.argv
    sys.argv = ['wall_table.py', '--check', os.path.join(folder, '*.txt')]
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = wall_table.main()
    sys.argv = old_argv
    return code, out.getvalue()


def test_places(tables):
    """家の迷路の決まった所で測った記録"""
    with tempfile.TemporaryDirectory() as folder:
        write_records(folder, tables, 1.0)
        write_sensor_file(folder, 'z1.txt', 'edge', {'FL': (700, 0), 'L': (1300, 0), 'R': (900, 0), 'FR': (720, 0)})
        write_sensor_file(folder, 'z2.txt', 'center', {'FL': (90, 0), 'L': (1000, 0), 'R': (800, 0), 'FR': (80, 0)})
        write_sensor_file(folder, 'z3.txt', 'front', {'FL': (3000, 0), 'L': (1100, 0), 'R': (850, 0), 'FR': (3100, 0)})
        output = run_tool([os.path.join(folder, '*.txt')])
        check('#define WALL_HOME_EDGE_FRONT_LEFT  700\n' in output and '#define WALL_HOME_EDGE_FRONT_RIGHT 720\n' in output,
              'edge の記録から、区画の境目の値を出す')
        check(output.count('#define WALL_HOME_CENTER_LEFT') == 1 and '#define WALL_HOME_CENTER_LEFT  1000\n' in output,
              'center の記録があれば、まん中の値は測ったほうだけを出す')
        check('#define LEFT_WALL_CONTROL_MIN  700\n' in output and '#define RIGHT_WALL_CONTROL_MIN 560\n' in output,
              '補正に使う下限は、まん中の値の 7 割')
        check('#define WALL_HOME_CENTER_FRONT_LEFT  3000\n' in output and '#define WALL_HOME_CENTER_FRONT_RIGHT 3100\n' in output,
              'front の記録から、前壁合わせの目標を出す')
        check(f'#define LEFT_POINT_COUNT {len(tables["L"][0])}\n' in output, '表の点の数は変わらない(表には混ぜない)')


def test_check():
    """--check の判定"""
    with tempfile.TemporaryDirectory() as folder:
        write_sensor_file(folder, '1.txt', 'check R 84mm', {'R': (800, 85.5)})
        write_sensor_file(folder, '2.txt', 'check F 174mm', {'FL': (900, 178.0), 'FR': (900, 170.0)})
        code, output = run_check(folder)
        check(code == 0 and '全部 OK' in output and output.count(' OK') == 4, '横 1.5mm・前 4mm のずれは OK')
        write_sensor_file(folder, '3.txt', 'check L 98mm', {'L': (900, 101.0)})
        code, output = run_check(folder)
        check(code == 1 and '1 個 NG' in output and '+3.0mm' in output, '横が 3mm ずれていたら NG で、終わりのコードは 1')
        write_sensor_file(folder, '4.txt', 'check L 98mm', {'L': (900, 97.0)})
        code, output = run_check(folder)
        check(code == 0, '測り直したら、新しいほうだけを見る')
    with tempfile.TemporaryDirectory() as folder:
        write_sensor_file(folder, '1.txt', 'R 84mm', {'R': (800, 84.0)})
        code, output = run_check(folder)
        check(code == 1, '確かめ用の記録が 1 つもなければ、成功にしない')


def test_front_align():
    """前壁合わせの合わせやすさ。まん中の値が 1000 で、1mm あたり 10 変わるなら、1%(10)は 1.0mm。1mm あたり 2 なら 5.0mm"""
    steep = {'FL': ([72.0, 96.0], [1120, 880])}
    flat = {'FR': ([72.0, 96.0], [1024, 976])}
    with tempfile.TemporaryDirectory() as folder:
        output = run_tool(write_records(folder, steep, 1.0))
        check('前壁合わせ FL: まん中で値が 1% 変わると、1.0mm' in output and '注意' not in output, '値がよく変わるセンサなら、注意を出さない')
    with tempfile.TemporaryDirectory() as folder:
        output = run_tool(write_records(folder, flat, 1.0))
        check('前壁合わせ FR: まん中で値が 1% 変わると、5.0mm' in output and '注意: 2mm より大きい' in output,
              '値があまり変わらないセンサなら、注意を出す')


def main():
    tables = read_current_tables()
    with tempfile.TemporaryDirectory() as folder:
        paths = write_records(folder, tables, 1.0)
        # メモの形が違う記録(区画のまん中で測ったもの)も混ぜる
        center_path = os.path.join(folder, 'center.txt')
        with open(center_path, 'w', encoding='utf-8') as f:
            f.write('# memo: 区画のまん中\n#BEGIN SENSOR n=1000\nsensor,average,min,max,mm\nL,9999.0,0,0,0\n#END SENSOR\n')
        output = run_tool(paths + [center_path])

        left_distances, left_values = tables['L']
        left_line = 'static const int32_t LEFT_VALUE[LEFT_POINT_COUNT] = {' + ', '.join(str(v) for v in left_values) + '};'
        check(left_line in output, '今の表の点で測った記録から、同じ左の表が出る')
        check('9999' not in output, 'メモの形が違う記録は使わない')
        check('#define WALL_KP 0.05f' in output and '1.000 倍' in output, '今の表なら、WALL_KP は今の値 0.05 のまま(1.000 倍)')
        check('#define HEADING_RESET_WALL_RATE_MAX 1500.0f' in output, '整数になる値も C の float の形(1500.0f)で出す')
        check('37.50' in output, f'今の表の傾きは {wall_table.REFERENCE_SLOPE_PER_MM}(道具の中の値と合う)')
        left_center = round(wall_table.value_at(left_distances, left_values, wall_table.CENTER_MM))
        check(f'#define WALL_HOME_CENTER_LEFT  {left_center}' in output, f'区画のまん中の左の値 {left_center} を出す')

    with tempfile.TemporaryDirectory() as folder:
        paths = write_records(folder, tables, 2.0)
        output = run_tool([os.path.join(folder, '*.txt')])
        check('0.500 倍' in output and '#define WALL_KP 0.025f' in output, '値が 2 倍の表なら、WALL_KP は半分(0.025)')

    # mouse.py の sensor と同じく、メモを付けて保存したファイルを読む
    with tempfile.TemporaryDirectory() as folder:
        mouse.LOGS_DIR = folder
        paths = []
        for distance, value in [(80, 1600), (92, 1270)]:
            saver = mouse.BlockSaver(f'L {distance}mm')
            body = ['sensor,average,min,max,mm', f'L,{value}.0,{value - 5},{value + 5},{distance}.0']
            text = ''.join(line + '\n' for line in body).encode()
            end_line = f'#END SENSOR crc={zlib.crc32(text):08x} len={len(text)}'
            with contextlib.redirect_stdout(io.StringIO()):
                for line in ['#BEGIN SENSOR n=1000'] + body + [end_line]:
                    saver.add(line)
            paths = paths + saver.saved
            check(not saver.bad, f'mouse.py が保存した L {distance}mm の記録は、確かめの数が合う')
        first_line = open(paths[0], encoding='utf-8').readline().strip()
        check(first_line == '# memo: L 80mm', 'mouse.py の sensor は、1 行目にメモを書く')
        check(paths[0].endswith('_sensor_L-80mm.txt'), 'ファイルの名前にメモが入る(空白は -)')
        output = run_tool(paths)
        check('static const int32_t LEFT_VALUE[LEFT_POINT_COUNT] = {1600, 1270};' in output,
              'mouse.py が保存したファイルから、左の表が作れる')

    # listen --save: かたまりでない行(モーターの同定の表など)も、全部ファイルに残す
    with tempfile.TemporaryDirectory() as folder:
        mouse.LOGS_DIR = folder
        saver = mouse.BlockSaver()
        saver.all_lines = []
        received = ['KOGUMA-Mk4 boot (SYSCLK 240000000 Hz)', 'MOTOR_ID,voltage_V,i_L_mA,i_R_mA,v_L_mm_s,v_R_mm_s', 'MOTOR_ID,0.5,40,41,90,92']
        with contextlib.redirect_stdout(io.StringIO()):
            for line in received:
                saver.add(line)
            saver.save_all()
        names = os.listdir(folder)
        check(len(names) == 1 and names[0].endswith('_listen.txt'), 'listen --save は logs/日時_listen.txt に書く')
        saved_text = open(os.path.join(folder, names[0]), encoding='utf-8').read()
        check(saved_text == '\n'.join(received) + '\n', 'listen --save は、かたまりでない行も全部残す')

    # #END が欠けたかたまり: 次の # の行(#STATUS)で閉じて、_cut を付けて残し、よくなかったものに入れる
    with tempfile.TemporaryDirectory() as folder:
        mouse.LOGS_DIR = folder
        saver = mouse.BlockSaver()
        with contextlib.redirect_stdout(io.StringIO()):
            for line in ['#BEGIN LOG kind=run dt=0.00100 n=2 div=1 full=0', 't,x', '0.0000,0.0', '#STATUS state=idle log=2']:
                saver.add(line)
        names = os.listdir(folder)
        check(saver.lines is None, '#END が欠けても、次の # の行でかたまりを閉じる(あとの返事を飲み込まない)')
        check(len(names) == 1 and names[0].endswith('_log_run_cut.txt') and len(saver.bad) == 1,
              '途中で切れたかたまりは、名前に _cut を付けて残し、よくなかったものに入れる')

    test_places(tables)
    test_check()
    test_front_align()

    if s_failed > 0:
        print(f"{s_failed} 個 失敗")
        return 1
    print("すべて成功")
    return 0


if __name__ == '__main__':
    sys.exit(main())
