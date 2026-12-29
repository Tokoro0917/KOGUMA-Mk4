"""タイヤ24mm・71T:13T のモーターマウント(t24 v1、2026-11-21。右側、左側は y を反転)。
`mount.py` の build() を、タイヤ24mm の並び(`docs/spec.md` の「方針の変更(2026-11-21)」)のパラメータで使う。
座標 [mm]: x 前(+)、y 左(+)、z 上(床 = 0)。車軸 (0, y, 12.0)。右側なので外側が -y。
部品の並び(外側から、main より 3.5mm 内): タイヤ -33.3〜-24.8、71T -24.8〜-22.8、LF-630 外 -23.2〜-21.2、内 -21.0〜-19.0、
磁石 -20.2〜-19.2、MT6835 -18.7〜-17.5、エンコーダ基板 -17.5〜-16.9。メイン基板の下面 z 13.6。
使い方: python3 mount_t24.py → motor_mount_R_t24v17.step/.stl、motor_mount_L_t24v17.step/.stl(v1 は P_V1)"""
import math
import cadquery as cq
import mount as mm

FRAME_TOP = 2.8              # フレームの上面。2026-11-23(t24v6): フレームを 0.8mm(下の面 z 2.0 のまま)にしたので 3.0 → 2.8。マウントの下の端を 0.2mm 伸ばす(車軸・モーター・基板の高さは同じ)
PCB_BOTTOM = 13.6
AXLE_Z = 12.0
CD = 0.15 * (71 + 13)          # 軸間 12.6mm
WALL = 0.9                     # モーターの筒の壁(main v8 と同じ)
# モーターの中心の高さ: 筒の下の壁がフレームの上面(t24v5 までの 3.0)に載り、筒の上がメイン基板の下面から 0.25mm 下になる所
MOTOR_Z = 8.2                  # 筒 z 3.05〜13.35、モーター z 3.9〜12.5
MOTOR_ANGLE = -math.degrees(math.asin((AXLE_Z - MOTOR_Z) / CD))   # 水平から 17.55° 下

P = dict(mm.P)
P.update(
    frame_top=FRAME_TOP,
    axle=(0.0, AXLE_Z), cd=CD, motor_angle=MOTOR_ANGLE,
    # t24v8(2026-11-24): モーターの前の面 -21.5 → -21.3。前の面を受ける壁(-22.1〜)を 0.6 → 0.8mm に(JLC のすすめる最小の壁。ユーザー)
    motor_face=-21.3, outer_face=-22.1, brg_seat_out=-22.6, brg_seat_in=-19.6,   # main + 3.5
    inner_face=-16.5,
    cradle_end=-15.3,          # 筒は吸引する面(|y| ≤ 15.2)に入れない。モーターを 6.2mm くわえる(main は 9.4mm)
    enc_slot=(-17.5, -16.9, 3.05),
    # エンコーダ基板(6.0 × 9.2mm、x -3.0〜3.0、z 8.3〜17.5)の面と、MT6835(z 8.8〜15.2)・内の軸受のつばのくぼみ(上は開ける)
    # t24v7(2026-11-24): ztop 16.0 → 基板の下面(13.6)。くぼみ(x ±4.0)の左右に、基板より上で厚さ 0.2〜0.3mm の薄い板が残っていたため(thickness_t24.py)
    # bx0 も -4.2 → -4.0(くぼみの後ろの端と同じ。0.2mm の薄い壁が残っていた)
    # t24v10(2026-11-24): くぼみの前の端 px1 4.0 → 3.8(内の軸受のつば r 3.6 から 0.2mm)。くぼみの前の肉と軸受の輪が、
    #   角の辺 (4.0, -19.6) だけでつながっていた(厚さゼロ。ユーザーが Fusion で見つけた)ので、0.2mm 重ねる
    enc_face=dict(x0=-3.1, bx0=-4.0, x1=6.0, wx1=3.1, ztop=PCB_BOTTOM, px1=3.8, pz1=16.5),
    # t24v10: エンコーダ基板の前の端を受ける柱(x 3.1〜4.0、y -17.5〜-16.5)が、くぼみの前の肉と辺 (4.0, -17.5) だけでつながっていたので、
    #   柱を前の柱(ねじ)のほうへ x 5.5 まで伸ばしてつなぐ
    #   さらに、くぼみの前の肉と軸受の輪の継ぎ目(幅 0.2mm)を、前の柱まで埋めて太くする
    extra_fills=[(3.1, 5.5, -17.5, -16.5, FRAME_TOP, 12.8), (3.8, 5.2, -20.4, -19.6, FRAME_TOP, 12.8)],
    # エンコーダ基板より内(y > -17.5)の、軸受の輪の上の端(z 12.8 より上)は、基板の横に薄いかけらになるので消す
    extra_cuts=[(-4.5, 4.5, -17.5, -15.0, 12.8, 20.0),
                # t24v16(2026-12-28): 軸受の輪を厚くすると、内のつばの面(y -19.6)より内の、基板の下面(13.6)より上に
                #   薄いひれ(エンコーダのくぼみの左右、x ±4.0〜4.3、厚さ 0.3mm 以下)と、くぼみの上(z 16.5 より上)への張り出しができる。
                #   t24v15 にはここに形が無いので、同じになるように消す
                (-4.5, 4.5, -19.6, -15.0, PCB_BOTTOM, 20.0)],
    # t24v16(2026-12-28、ユーザー「干渉しないなら太くしていいよ」): 軸受の輪の壁 1.0 → 2.5mm。
    #   FEM(docs/calc/t24_mount_fem.py、mechanical/motor_mount/fem_t24v15/)で、輪の上の弧の根元(上が基板の切り欠きで開いている所)に
    #   力が集まっていた。2.5mm で、吸引 600g のターンの応力の目安 28.3 → 23.8MPa、車軸の傾き 0.47 → 0.29°。
    #   輪の上は z 16.0 → 17.5 になるが、基板の切り欠きの中(x ±4.3)だけなので、まわりの部品とのすき間は変わらない(check_t24.py)
    axle_wall=2.5,
    # t24v17(2026-12-29、ユーザー「モータマウント、ギアが通るように 5mm 開けて」): モーターの前の面を受ける壁(y -22.1〜-21.3)の、
    #   軸の穴を φ3.2(軸受の出っ張り φ2.4 の逃げ)→ φ5.0 に。ピニオン 13T(φ4.5)を軸に付けたまま、モーターを内から差し込めるようにする。
    #   壁がモーターの前の面を受けるのは φ5.0〜φ8.6 の輪(幅 1.8mm)になる
    lip_hole=5.0,
    # t24v9(2026-11-24): 角に半径 0.4mm のフィレット(ユーザー)。寸法が大事な所は除く(mount.py の fillet_candidates):
    # エンコーダ基板を貼る面とくぼみ(x -4.5〜6.5、y -19.7 より内)、外の面の軸受のつばの輪のまわり
    fillet=0.4,
    # t24v13(2026-12-04): モーター・軸受の穴の当たり面を寸法どおりに(φ8.5 → φ8.6、φ5.9 → φ6.0)。届いた t24v12(JLC Temp Resin)に走行のモーターが入らなかった。
    #   ファンの台の φ8.6(寸法どおり)にはファンのモーターが入った(ユーザー)。JLC の樹脂は穴がほぼ寸法どおりに出るので、小さくしない。ゆるければ瞬間接着剤
    bore_clear=0.0, brg_clear=0.0,
    # t24v14(2026-12-07、ユーザー「モーターマウントのモーター固定部分を 8.6 の円にして」): モーターの穴を、当たり面 3 つと逃がし(半径 +0.1mm)の形から、
    #   寸法どおりの φ8.6 の円にする。軸受の穴は当たり面 3 つ(φ6.0)のまま。肉抜きの窓は前と同じ位置(穴との間の肉は 0.8 → 0.9mm)
    motor_pads=False,
    # t24v15(2026-12-07、ユーザー「軸受の穴も円にして」): 軸受の穴も、当たり面 3 つの形から寸法どおりの φ6.0 の円にする。
    #   pads=False で、モーター・軸受のどちらの穴にも当たり面と逃がしを作らない
    pads=False,
    chamfer_motor=False,       # t24v11(2026-11-24): モーターの穴の内の入口(筒の端)の面取り 0.3mm をやめる(ユーザー)
    chamfer=0.0,               # t24v12(2026-11-24): 軸受の穴・ねじの下穴の入口の面取りもやめる(KOGUMA.MK3・ToraNeko.Mk3 と同じ。ユーザー)。角の丸み(fillet 0.4)はそのまま
    fillet_keep=[(-4.5, 6.5, -19.7, -15.0, 0.0, 20.0)],
    pocket=(4.0, 7.8, 16.5),
    # ねじ: 71T(|y| 22.8〜24.8、半径 10.95)とモーターの筒(x -17.2〜-6.9)を避ける
    # t24v3(2026-11-23): (8, -19.5)・(-21, -19.5) から内へ。吸引する面を横 ±21.3 に広げ、ねじの頭をその中に入れるため(frame t24v4)。
    #   前の柱(半径 2.4)はファンの囲い(半径 17.5)から 0.4mm、ねじの頭(φ3.8)は基板の車軸の切り欠き(x 4.5)から 0.4mm
    # t24v4(2026-11-23): さらに内へ (6.8, -18.4)・(-21, -17.7)。ねじの頭とスカートの線(|y| 21.3)の間に余裕(前 1.0mm、後ろ 1.7mm)。柱は半径 2.0
    # t24v5(2026-11-23): 後ろも |y| 18.4 にして前後をそろえる(ユーザー)
    screw_front=(6.8, -18.4), screw_rear=(-21.0, -18.4),
    boss_r=2.0, post_r=2.0,    # t24v4: 2.4 → 2.0(前の柱をファンの囲いから 0.33mm 離すため。M2 の下穴 φ1.6 のまわりに 1.2mm)
    fan_joint=(14.0, -20.3),   # ファンの囲い(中心 x 14.2、半径 17.5)から 0.3mm
    pcb_post=PCB_BOTTOM,
    top_cut=dict(z=PCB_BOTTOM, x=4.3, y=-17.5),   # メイン基板の切り欠き(x ±4.5、y < -16.7)の中だけ、上へ出してよい。t24v7: y -16.9 → -17.5(エンコーダ基板より内に、軸受の輪の薄いかけら(0.1mm〜)が残っていたため)
)

def windows(P, wall=0.8, strut=0.9, r_round=0.4, min_area=2.0):
    """モーターの穴と軸受の穴の間・車軸の下の肉抜きの窓(xz 面)。穴のまわり・床・メイン基板の下面・エンコーダのくぼみの床から wall 以上離す"""
    from shapely.geometry import Point, LineString, box as sbox
    ax_, az_ = P['axle']; mx_, mz_ = mm.motor_center(P)
    ft = P['frame_top']
    # 窓の上の端: マウントの上の面(2つの穴の間の箱は z min(モーターの筒の上, 軸受の輪の上) まで)から wall。
    # t24v7(2026-11-24): t24v6 までは基板の下面(13.6)から測っていて、窓の上の肉が 0.65mm だった
    rm_ = P['motor_d'] / 2 + P['bore_clear'] / 2 + P['wall']
    ra_ = P['brg_od'] / 2 + P['axle_wall']
    top_ = min(P['top_cut']['z'], mz_ + rm_, az_ + ra_)
    region = sbox(mx_, ft + wall, ax_ + 3.2, top_ - wall)
    region = region.difference(Point(mx_, mz_).buffer(P['motor_d'] / 2 + P.get('pad_relief', 0) + wall, 64))
    region = region.difference(Point(ax_, az_).buffer(P['brg_od'] / 2 + P.get('pad_relief', 0) + P['axle_wall'] + 0.0, 64))
    px, pz0, _ = P['pocket']
    region = region.difference(sbox(ax_ + P['enc_face']['bx0'] - wall, pz0 - wall, 99, 99))   # エンコーダのくぼみの床(z 7.8)の下 wall まで
    # 軸受の受けを支える柱を残す: モーターの穴へ(2つの中心を結ぶ線)と、真下のフレームへ。幅 2 × strut
    region = region.difference(LineString([(mx_, mz_), (ax_, az_)]).buffer(strut))
    region = region.difference(LineString([(ax_, az_), (ax_, ft)]).buffer(strut))
    region = region.buffer(-r_round).buffer(r_round)
    geoms = getattr(region, 'geoms', [region])
    y0, y1 = P['outer_face'] - 0.1, P['inner_face'] + 0.1
    return [([(round(x, 3), round(z, 3)) for x, z in list(g.exterior.coords)[:-1]], y0, y1) for g in geoms if g.area >= min_area]

VER = 't24v17'     # 2026-12-29(t24v17): モーターの前の壁の軸の穴を φ3.2 → φ5.0(ピニオンを付けたまま通す)。2026-12-28(t24v16): 軸受の輪の壁 1.0 → 2.5mm(FEM で輪の上の弧の根元が弱かったため)。2026-12-07(t24v15): 軸受の穴も当たり面のない φ6.0 の円に。2026-12-07(t24v14): モーターの穴を当たり面のない φ8.6 の円に。2026-12-04(t24v13): モーター・軸受の穴の当たり面を寸法どおりに(φ8.6・φ6.0)。2026-11-24(t24v12): 穴の入口の面取りをすべてやめた。t24v11(2026-11-24): モーターの穴の入口の面取りをやめた。t24v10(2026-11-24): 辺だけでつながっていた所(エンコーダのくぼみの前の角)を直した。t24v9(2026-11-24): 角に半径 0.4mm のフィレット。t24v8(2026-11-24): モーターの前の面を受ける壁を 0.8mm に(モーターを 0.2mm 内へ)。t24v7: 薄い所を直した(エンコーダのくぼみの左右の薄い板・軸受の輪のかけらを消し、窓の上の肉を 0.65 → 0.8mm)。t24v6(2026-11-23): フレームが 0.8mm になり上面が z 2.8 に下がったので、下の端を 0.2mm 伸ばした。t24v5: 後ろのねじも (-21, ±18.4) にそろえた。t24v4: ねじを (6.8, ±18.4)・(-21, ±17.7) へ、柱を半径 2.0 に。t24v3: ねじを (6.8, ±18.9)・(-21, ±18.9) へ、柱を半径 2.4 に(t24v2 は (8, ±19.5)・(-21, ±19.5)、半径 2.6)
P_V1 = dict(P)
# v2(2026-11-21): モーターの穴と軸受の穴の間・車軸の下を、y 方向に抜ける窓で肉抜きする(壁 0.8mm 以上)。
#   軸受の受けからモーターの穴へ・フレームへの柱(幅 1.8mm)は残す
P['windows'] = windows(P)

def check_shape(m):
    """作った形を確かめる(2026-11-24): 1つのかたまりか、ねじの下穴が抜けているか。
    形の足し引きの計算がまれに失敗して、穴が抜けないまま進むことがあったため"""
    solids = m.solids().vals()
    assert len(solids) == 1, f'形が {len(solids)} 個に分かれている'
    v = m.val()
    assert v.isValid(), '形がこわれている'
    holes = [P['screw_front'], P['screw_rear'], P['fan_joint']]
    for (hx, hy) in holes:
        assert not v.isInside(cq.Vector(hx, hy, P['frame_top'] + 2.0)), f'ねじの下穴 ({hx}, {hy}) が抜けていない'


if __name__ == '__main__':
    m = mm.build(P)
    check_shape(m)
    v = m.val().Volume()
    bb = m.val().BoundingBox()
    print(f'体積 {v:.0f} mm³、樹脂(1.2 g/cm³)で {v * 1.2e-3:.2f} g')
    print('外形', [round(x, 2) for x in (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)])
    print('モーターの中心', [round(c, 3) for c in mm.motor_center(P)], f'角度 {MOTOR_ANGLE:.2f}°')
    cq.exporters.export(m, f'motor_mount_R_{VER}.step'); cq.exporters.export(m, f'motor_mount_R_{VER}.stl')
    cq.exporters.export(m.mirror('XZ'), f'motor_mount_L_{VER}.step'); cq.exporters.export(m.mirror('XZ'), f'motor_mount_L_{VER}.stl')
