"""
assembly_map.py
自分ではんだ付けする部品の場所と、1 番ピン・+ の向きの図を作る(docs/assembly.md で使う)。

基板のデータ(hardware/kicad/KOGUMA-Mk4/KOGUMA-Mk4.kicad_pcb)から、外形とパッドの位置を読んで描く。
使い方(リポジトリの一番上で): python3 docs/img/assembly_map.py
できるもの: docs/img/assembly_top.png(上から見た図)、docs/img/assembly_bottom.png(裏返して見た図)
どちらも、機体の前が図の上。裏の図は、裏返しているので左右が入れかわる。
"""
import math
import re

from PIL import Image, ImageDraw, ImageFont

PCB_FILE = "hardware/kicad/KOGUMA-Mk4/KOGUMA-Mk4.kicad_pcb"
FONT_FILE = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
PIXELS_PER_MM = 18
WIDTH_MM = 86      # 図の幅
HEIGHT_MM = 88     # 図の高さ

# 図に出す部品: 参照番号 → (赤く塗るパッドの番号, 図に書く字)
TOP_PARTS = {
    "U1": ("1", "U1"), "U2": ("1", "U2"), "U3": ("1", "U3"), "U5": ("A1", "U5"),
    "U70": ("1", "U70"), "U71": ("1", "U71"), "U72": ("1", "U72"), "U73": ("1", "U73"),
    "J1": ("1", "J1 電池"), "J7": ("1", "J7"),
    "D70": ("1", "D70 発光"), "D71": ("1", "D71 発光"), "D72": ("1", "D72 発光"), "D73": ("1", "D73 発光"),
    "D74": ("1", "D74 受光"), "D75": ("1", "D75 受光"), "D76": ("1", "D76 受光"), "D77": ("1", "D77 受光"),
}
BOTTOM_PARTS = {
    "C4": ("1", "C4"), "C41": ("", "C41"), "C42": ("", "C42"), "D40": ("1", "D40"), "Q40": ("1", "Q40"),
    "R41": ("", "R41"), "R42": ("", "R42"), "R43": ("", "R43"), "R44": ("", "R44"),
    "SW1": ("", "SW1"), "BZ1": ("1", "BZ1"),
    "J2": ("1", "J2 左モーター"), "J3": ("1", "J3 右モーター"), "J4": ("1", "J4 ファン"),
}

# 字が重なる部品だけ、字の位置をずらす: 参照番号 → (右へ mm, 下へ mm)
LABEL_SHIFT_MM = {
    "D75": (7.5, -4.5), "D72": (-6.5, -5.5), "D77": (-7.5, -4.5), "D71": (7.0, -5.5),
    "D74": (-1.0, -5.0), "D76": (4.0, -5.0),
    "C41": (0.5, -4.0), "C42": (-6.0, -4.4), "D40": (-0.5, 0), "R43": (0, -4.6), "Q40": (0, 0),
    "R42": (2.0, -4.3), "R41": (2.0, 0), "C4": (0, -5.4), "J2": (3.0, -5.6),
}


def to_robot(x_mm, y_mm):
    """KiCad の座標を、機体の座標(前が +、左が +)にする"""
    return x_mm - 150.0, 100.0 - y_mm


def to_pixel(front_mm, left_mm, bottom):
    """機体の座標を、図の上の位置にする。裏の図は左右を入れかえる"""
    if bottom:
        side_mm = left_mm
    else:
        side_mm = -left_mm
    x = (WIDTH_MM / 2 + side_mm) * PIXELS_PER_MM
    y = (50 - front_mm) * PIXELS_PER_MM
    return x, y


def numbers(text):
    return [float(value) for value in text.split()]


def arc_points(start, mid, end):
    """3 つの点を通る円弧を、短い線の点の列にする"""
    ax, ay = start
    bx, by = mid
    cx, cy = end
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return [start, end]
    a2 = ax * ax + ay * ay
    b2 = bx * bx + by * by
    c2 = cx * cx + cy * cy
    ox = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    oy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    radius = math.hypot(ax - ox, ay - oy)
    a0 = math.atan2(ay - oy, ax - ox)
    a1 = math.atan2(by - oy, bx - ox)
    a2 = math.atan2(cy - oy, cx - ox)
    turn = 2 * math.pi
    sweep = (a2 - a0) % turn
    if (a1 - a0) % turn > sweep:
        sweep = sweep - turn
    points = []
    for i in range(25):
        angle = a0 + sweep * i / 24
        points.append((ox + radius * math.cos(angle), oy + radius * math.sin(angle)))
    return points


def read_outline(text):
    """基板の外形(Edge.Cuts)を、線の列で返す(KiCad の座標)"""
    lines = []
    for kind, body in re.findall(r"\n\t\(gr_(line|arc|circle|rect)([\s\S]*?)\n\t\)", text):
        if "Edge.Cuts" not in body:
            continue
        points = {}
        for name, value in re.findall(r"\((start|mid|end|center) ([-\d. ]+)\)", body):
            points[name] = tuple(numbers(value)[:2])
        if kind == "line":
            lines.append([points["start"], points["end"]])
        elif kind == "arc":
            lines.append(arc_points(points["start"], points["mid"], points["end"]))
        elif kind == "rect":
            x0, y0 = points["start"]
            x1, y1 = points["end"]
            lines.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
        elif kind == "circle":
            ox, oy = points["center"]
            radius = math.dist(points["center"], points["end"])
            lines.append([(ox + radius * math.cos(i * math.pi / 24), oy + radius * math.sin(i * math.pi / 24)) for i in range(49)])
    return lines


def read_parts(text):
    """部品ごとに、パッドの (番号, 四隅の位置, 丸か) を返す。位置は機体の座標"""
    parts = {}
    for body in re.split(r"\n\t\(footprint ", text)[1:]:
        reference = re.search(r'\(property "Reference" "([^"]*)"', body)
        if reference is None:
            continue
        place = numbers(re.search(r"\n\t\t\(at ([-\d. ]+)\)", body).group(1)) + [0.0]
        angle = math.radians(place[2])
        pads = []
        for pad in re.split(r"\n\t\t\(pad ", body)[1:]:
            number = re.match(r'"([^"]*)"', pad).group(1)
            at = numbers(re.search(r"\(at ([-\d. ]+)\)", pad).group(1)) + [0.0]
            size = numbers(re.search(r"\(size ([-\d. ]+)\)", pad).group(1))
            center_x = place[0] + at[0] * math.cos(angle) + at[1] * math.sin(angle)
            center_y = place[1] - at[0] * math.sin(angle) + at[1] * math.cos(angle)
            pad_angle = math.radians(at[2])      # パッドの向きは、部品の回転を足した値で入っている
            corners = []
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                dx = sx * size[0] / 2
                dy = sy * size[1] / 2
                x = center_x + dx * math.cos(pad_angle) + dy * math.sin(pad_angle)
                y = center_y - dx * math.sin(pad_angle) + dy * math.cos(pad_angle)
                corners.append(to_robot(x, y))
            is_round = pad.split()[2] == "circle"
            pads.append((number, corners, is_round))
        parts[reference.group(1)] = pads
    return parts


def draw_map(outline, parts, wanted, bottom, title, file_name):
    image = Image.new("RGB", (WIDTH_MM * PIXELS_PER_MM, HEIGHT_MM * PIXELS_PER_MM), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_FILE, 30)
    title_font = ImageFont.truetype(FONT_FILE, 34)

    for line in outline:
        pixels = [to_pixel(*to_robot(x, y), bottom) for x, y in line]
        draw.line(pixels, fill=(60, 60, 60), width=3)

    for reference, (red_pad, label) in wanted.items():
        all_x = []
        all_y = []
        for number, corners, is_round in parts[reference]:
            pixels = [to_pixel(front, left, bottom) for front, left in corners]
            color = (150, 170, 190)
            if number != "" and number == red_pad:
                color = (220, 30, 30)
            xs = [p[0] for p in pixels]
            ys = [p[1] for p in pixels]
            if is_round:
                draw.ellipse([min(xs), min(ys), max(xs), max(ys)], fill=color)
            else:
                draw.polygon(pixels, fill=color)
            all_x += xs
            all_y += ys
        draw.rectangle([min(all_x) - 5, min(all_y) - 5, max(all_x) + 5, max(all_y) + 5], outline=(0, 90, 180), width=2)
        text_width = draw.textlength(label, font=font)
        text_x = (min(all_x) + max(all_x)) / 2 - text_width / 2
        text_x = max(6, min(text_x, image.width - text_width - 6))
        text_y = max(all_y) + 8
        shift_x, shift_y = LABEL_SHIFT_MM.get(reference, (0, 0))
        text_x = text_x + shift_x * PIXELS_PER_MM
        text_y = text_y + shift_y * PIXELS_PER_MM
        if (shift_x, shift_y) != (0, 0):
            # 字をずらした部品は、字と部品を細い線で結ぶ
            center = ((min(all_x) + max(all_x)) / 2, (min(all_y) + max(all_y)) / 2)
            draw.line([(text_x + text_width / 2, text_y + 15), center], fill=(0, 90, 180), width=2)
        draw.rectangle([text_x - 2, text_y, text_x + text_width + 2, text_y + 31], fill="white")
        draw.text((text_x, text_y), label, fill=(0, 60, 140), font=font)

    draw.text((14, 10), title, fill="black", font=title_font)
    left_word, right_word = "左", "右"
    if bottom:
        left_word, right_word = "右", "左"
    draw.text((image.width / 2 - 60, 62), "↑ 機体の前", fill="black", font=font)
    draw.text((14, 54 * PIXELS_PER_MM), left_word, fill="black", font=title_font)
    draw.text((image.width - 48, 54 * PIXELS_PER_MM), right_word, fill="black", font=title_font)
    image.save(file_name)


def main():
    text = open(PCB_FILE, encoding="utf-8").read()
    outline = read_outline(text)
    parts = read_parts(text)
    draw_map(outline, parts, TOP_PARTS, False, "上から見た図(赤 = 1 番ピン。J1 は +、D70〜D77 はカソード)", "docs/img/assembly_top.png")
    draw_map(outline, parts, BOTTOM_PARTS, True, "裏返して見た図(赤 = 1 番。C4・BZ1・J4 は +、D40 はカソード)", "docs/img/assembly_bottom.png")


main()
