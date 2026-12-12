# JLCPCB のロゴの画像(logo/jlcpcb_logo.png)から、シルクのフットプリント
# KOGUMA-Mk4.pretty/Logo_JLCPCB.kicad_mod を作る(2026-12-07)。
#
# JLCPCB のスポンサーの約束で、基板に JLCPCB のロゴを入れる。
# 画像の青い所(ロゴの形)を、上の面のシルク(F.SilkS)の塗りつぶしの図形にする。
# 裏に置くときは、KiCad でフットプリントを裏返す(B.SilkS になり、裏から読める向きになる)。
#
# 使い方(リポジトリの一番上で):
#   PYTHONUTF8=1 "/c/Program Files/KiCad/10.0/bin/python.exe" hardware/kicad/KOGUMA-Mk4/make_logo.py 幅mm
# 幅を省くと 12mm。基板(.kicad_pcb)は書きかえない。フットプリントのファイルだけを作る。
#
# 処理の流れ:
#   1. 画像を、1 画素が 0.02mm になる大きさに縮める
#   2. 青い画素を、行ごとに横につながった長方形にする
#   3. KiCad の SHAPE_POLY_SET で長方形をすべて足し合わせ(重なりを 1 つの形にする)、
#      穴のある形を、穴に切れ目を入れた 1 本の外形に直す(Fracture。KiCad のフットプリントの
#      塗りつぶしの図形は穴を持てないため)
#   4. 外形ごとに fp_poly として書き出す
import os
import sys
import uuid
from PIL import Image
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE_PATH = os.path.join(HERE, 'logo', 'jlcpcb_logo.png')
FOOTPRINT_PATH = os.path.join(HERE, 'KOGUMA-Mk4.pretty', 'Logo_JLCPCB.kicad_mod')
PIXEL_MM = 0.02          # 縮めたあとの 1 画素の大きさ
BLUE_THRESHOLD = 120     # 青の値がこれより大きい画素をロゴとする(背景は黒 0、ロゴは青 237)


# 画像を読み、ロゴの幅が width_mm になるように縮めた、白黒の画像を返す
def load_logo(width_mm):
    image = Image.open(IMAGE_PATH).convert('RGB')
    width_px = int(round(width_mm / PIXEL_MM))
    height_px = int(round(image.height * width_px / image.width))
    small = image.resize((width_px, height_px), Image.LANCZOS)
    return small


# 画素がロゴの一部(青い)かどうか
def is_logo_pixel(rgb):
    blue = rgb[2]
    if blue > BLUE_THRESHOLD:
        return True
    return False


# mm を KiCad の内部の単位(nm)にする
def mm_to_nm(value_mm):
    return int(round(value_mm * 1000000))


# 白黒の画像から、ロゴの形を SHAPE_POLY_SET にする。中心が原点(0, 0)になるように置く
def make_logo_shape(image):
    width_px = image.width
    height_px = image.height
    pixels = image.load()
    shape = pcbnew.SHAPE_POLY_SET()
    for y in range(height_px):
        x = 0
        while x < width_px:
            if not is_logo_pixel(pixels[x, y]):
                x = x + 1
                continue
            # 横につながった青い画素の終わりを探す
            start_x = x
            while x < width_px and is_logo_pixel(pixels[x, y]):
                x = x + 1
            end_x = x
            # 画素の範囲を mm にして長方形を足す(画像の中心を原点にする)
            left_mm = (start_x - width_px / 2) * PIXEL_MM
            right_mm = (end_x - width_px / 2) * PIXEL_MM
            top_mm = (y - height_px / 2) * PIXEL_MM
            bottom_mm = (y + 1 - height_px / 2) * PIXEL_MM
            outline = pcbnew.SHAPE_LINE_CHAIN()
            outline.Append(mm_to_nm(left_mm), mm_to_nm(top_mm))
            outline.Append(mm_to_nm(right_mm), mm_to_nm(top_mm))
            outline.Append(mm_to_nm(right_mm), mm_to_nm(bottom_mm))
            outline.Append(mm_to_nm(left_mm), mm_to_nm(bottom_mm))
            outline.SetClosed(True)
            shape.AddOutline(outline)
    # 長方形を 1 つの形に足し合わせ、まっすぐ並んだ点を減らし、穴に切れ目を入れる
    shape.Simplify()
    shape.Fracture()
    return shape


# 1 本の外形を、フットプリントのファイルの fp_poly の文字列にする
def polygon_text(outline):
    points = []
    for i in range(outline.PointCount()):
        point = outline.CPoint(i)
        points.append(f'(xy {point.x / 1000000:.4f} {point.y / 1000000:.4f})')
    lines = []
    lines.append('\t(fp_poly')
    lines.append('\t\t(pts ' + ' '.join(points) + ')')
    lines.append('\t\t(stroke (width 0) (type solid))')
    lines.append('\t\t(fill yes)')
    lines.append('\t\t(layer "F.SilkS")')
    lines.append(f'\t\t(uuid "{uuid.uuid4()}")')
    lines.append('\t)')
    return '\n'.join(lines)


# フットプリントのファイルを書く
def write_footprint(shape, width_mm, height_mm):
    lines = []
    lines.append('(footprint "Logo_JLCPCB"')
    lines.append('\t(version 20241229)')
    lines.append('\t(generator "make_logo.py")')
    lines.append('\t(layer "F.Cu")')
    lines.append(f'\t(descr "JLCPCB logo (sponsor), silkscreen, {width_mm:.2f} x {height_mm:.2f} mm. Made by make_logo.py from logo/jlcpcb_logo.png")')
    lines.append('\t(attr board_only exclude_from_pos_files exclude_from_bom)')
    lines.append(f'\t(property "Reference" "LOGO**" (at 0 {-height_mm / 2 - 1:.2f} 0) (layer "F.SilkS") (hide yes) (uuid "{uuid.uuid4()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    lines.append(f'\t(property "Value" "Logo_JLCPCB" (at 0 {height_mm / 2 + 1:.2f} 0) (layer "F.Fab") (hide yes) (uuid "{uuid.uuid4()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    for k in range(shape.OutlineCount()):
        lines.append(polygon_text(shape.Outline(k)))
    lines.append(')')
    with open(FOOTPRINT_PATH, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def main():
    width_mm = 12.0
    if len(sys.argv) > 1:
        width_mm = float(sys.argv[1])
    image = load_logo(width_mm)
    shape = make_logo_shape(image)
    height_mm = image.height * PIXEL_MM
    write_footprint(shape, width_mm, height_mm)
    point_count = 0
    for k in range(shape.OutlineCount()):
        point_count = point_count + shape.Outline(k).PointCount()
    print(f'{FOOTPRINT_PATH}: {width_mm:.2f} x {height_mm:.2f} mm, 図形 {shape.OutlineCount()} 個, 点 {point_count} 個')


main()
