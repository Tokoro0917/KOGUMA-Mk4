"""タイヤ24mm 用のエンコーダ基板(KOGUMA-Mk4_Encoder、2026-11-21、ブランチ claude/trusting-dirac-1tdt54)を作る。
KiCad 9 の pcbnew で動かす(Ubuntu 24.04 の KiCad は Python 3.12 向けなので /usr/bin/python3.12。3.13 では落ちる)。使い方(リポジトリの一番上で): /usr/bin/python3.12 hardware/kicad/make_encoder.py
KOGUMA-Mk4_Encoder の回路図(AS5147U・C1・J1 のパッド7つ。2026-12-12 に MT6835 から替えた)と基板から、部品の位置・外形・配線を作り直す(2026-11-30 までは 15mm のエンコーダ基板 KOGUMA-Mk4_Encoder を写してから作っていた):
  - 基板 6.0 × 8.75 × 0.6mm。機体では z 8.15〜16.9(AS5147U の中心 = 車軸 z 12.0)。メイン基板(z 13.6〜14.2)の切り欠きの縁に沿って立て、上へ出す
  - J1 のパッド7つは**裏の面(B、内側。メイン基板の側)**に、ピッチ 0.8mm。**上の段(z 14.4〜16.0)と下の段(z 12.4〜13.4)の2段**。
    2026-11-25(ユーザー: 表裏どちらでもはんだで固定できるように、同じ基板で): メイン基板の上の面の上に上の段、裏の面の下に下の段。
    メイン基板の上の面のパッド・裏の面のパッドのどちらとも(両方とも)直角にはんだ付けできる。左右とも同じ基板。
    **メイン基板が入る所(z 13.6〜14.2)と、その上下 0.2mm には銅を出さない**(ユーザー: 貫通させない。はんだがメイン基板の縁とのすき間に流れ込むと、
    エンコーダ基板とメイン基板の距離が変わる)。上の段と下の段は、レジストでおおった細い線(0.2mm)でつなぐ(はんだはレジストの上に流れない)
    並び(チップの面から見て左から): CS・SCK・MOSI・MISO・CAL・GND・3V3。CAL はどこにもつながない(MT6835 の校正の足だった。メイン基板は変えないのでパッドは残す)
  - AS5147U(TSSOP-14)は、信号の足(1〜5番)を下の列、電源の足(8〜14番)を上の列に置く(回転 +90°)。下の列は左から CS・CLK・MISO・MOSI・TEST で、
    J1 の並び(CS・SCK・MOSI・MISO)と MISO・MOSI だけが逆。信号は IC の下(足の列の間)をチップの面(F)で上へ出し、ビアで裏へ移って、J1 の下の段のパッドへ下から入れる。
    MISO と MOSI は、MISO を F、MOSI を B で交わらせる
  - 3V3(11・12番)は IC の下を F で右下へ出し、右の縁の近くのビアで裏へ。GND は 13番から上の縁に沿って F で右へ出し、GND のパッドの真上のビアで裏の上の段のパッドへ。
    TEST(5番、GND)は IC の下のビアで裏へ移り、GND の下の段のパッドへ。C1(0402、裏)は下の縁の近く、3V3 と GND のビアの下
  - メイン基板の側のフットプリント ENC_Base_Edge(KOGUMA-Mk4.pretty)の形は base_fp() にあるが、2026-12-12 からは書き出さない(メイン基板は変えない)
座標は KiCad の基板の座標(y は下向き)。チップの面(F)から見て、+x が右、上の辺が y 100.0"""
import os, math
import pcbnew

ROOT = os.path.dirname(os.path.abspath(__file__))
DST = os.path.join(ROOT, 'KOGUMA-Mk4_Encoder')
NAME = 'KOGUMA-Mk4_Encoder'
MM = pcbnew.FromMM

# ---- 寸法(チップの中心からの y、下が +)----
X0, X1 = 97.0, 103.0           # 基板の左右(6.0mm)
CY = 104.9                     # AS5147U の中心(2026-12-12 までは MT6835。中心の位置は同じ)
TOP, BOT = CY - 4.9, CY + 3.85  # 上の辺 100.0、下の辺 108.75(z 16.9、8.15)
PAD_Y0, PAD_Y1 = CY - 4.0, CY - 2.4     # 裏のパッドの上の段(z 16.0〜14.4)。メイン基板の上の面(z 14.2)から 0.2mm あける
LOW_Y0, LOW_Y1 = CY - 1.4, CY - 0.4     # 裏のパッドの下の段(z 13.4〜12.4、2026-11-25)。メイン基板の裏の面(z 13.6)から 0.2mm あける
VIA_Y = TOP + 0.55             # 上の縁の近くのビア(縁から 0.25)。2026-12-12 からは GND だけ
PITCH = 0.8                    # 0.85 では外のビア(φ0.6)が基板の縁から 0.15mm になる
ORDER = ['6', '5', '4', '3', '2', '7', '1']   # 左から: CS, SCK, MOSI, MISO, CAL, GND, 3V3(J1 のピン番号)
PAD_X = {n: round(100.0 + PITCH * (i - 3), 4) for i, n in enumerate(ORDER)}
U1_FP = 'TSSOP-14_4.4x5mm_P0.65mm_Pad0.35'
# AS5147U のパッドのネット(回路図から `kicad-cli sch export netlist` で出した名前と同じにする。違うと DRC の回路図との食い違いになる)
U1_NET = {'1': '/ENC_CS', '2': '/ENC_SCK', '3': '/ENC_MISO', '4': '/ENC_MOSI', '5': 'GND',
          '6': 'unconnected-(U1-B-Pad6)', '7': 'unconnected-(U1-A-Pad7)', '8': 'unconnected-(U1-W{slash}PWM-Pad8)',
          '9': 'unconnected-(U1-V-Pad9)', '10': 'unconnected-(U1-U-Pad10)', '11': '+3V3', '12': '+3V3', '13': 'GND',
          '14': 'unconnected-(U1-I{slash}PWM-Pad14)'}
J1_CAL_NET = 'unconnected-(J1-Pin_2-Pad2)'   # J1 の CAL(2)。どこにもつながない

def ensure_project():
    """作り直すのに要るファイルが KOGUMA-Mk4_Encoder にそろっているか確かめる。
    2026-11-30 まではタイヤ15mm のエンコーダ基板(KOGUMA-Mk4_Encoder)を毎回ここへ写してから作り直していたが、
    15mm の基板を片付けたので、今の t24 のプロジェクト(回路図・基板・ライブラリ)をそのまま使う。
    回路図はここの KOGUMA-Mk4_Encoder.kicad_sch が元(J1 のフットプリントは ENC_Edge)"""
    for fn in (NAME + '.kicad_pro', NAME + '.kicad_sch', NAME + '.kicad_pcb', 'KOGUMA-Mk4_Encoder.kicad_sym', 'KOGUMA-Mk4_Encoder.pretty'):
        assert os.path.exists(os.path.join(DST, fn)), fn
    t = open(os.path.join(DST, NAME + '.kicad_sch'), encoding='utf-8').read()
    assert t.count('"KOGUMA-Mk4_Encoder:ENC_Edge"') == 1

def edge_pad_fp():
    """エンコーダ基板の J1(裏のパッド7つ)"""
    fp = pcbnew.FOOTPRINT(None)
    fp.SetFPID(pcbnew.LIB_ID('KOGUMA-Mk4_Encoder', 'ENC_Edge'))
    fp.SetLibDescription('KOGUMA MK4 encoder board for tire 24mm (6.0x8.75x0.6): 7 pads x 2 rows on the BACK (B, toward the main board), '
                         'pitch 0.8, upper row 0.5x1.6mm at 0.9-2.5mm and lower row 0.5x1.0mm at 3.5-4.5mm from the top edge '
                         '(main board top face at 2.7mm, bottom face at 3.3mm; no copper between, so solder does not flow into the gap): '
                         'can be soldered to the main board on its top face, its bottom face, or both. Same-numbered pads are joined by masked tracks. '
                         'Order seen from the chip side, left to right: 6 CS, 5 SCK, 4 MOSI, 3 MISO, 2 CAL, 7 GND, 1 3V3. Magnet axis at 4.9mm from the top edge')
    fp.SetAttributes(pcbnew.FP_SMD)
    # 上の段(メイン基板の上の面の上)、続けて下の段(メイン基板の裏の面の下)。同じ番号のパッドは同じピン
    for y0, y1 in ((PAD_Y0, PAD_Y1), (LOW_Y0, LOW_Y1)):
        for n in ORDER:
            p = pcbnew.PAD(fp)
            p.SetNumber(n); p.SetShape(pcbnew.PAD_SHAPE_ROUNDRECT); p.SetRoundRectRadiusRatio(0.1)
            p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            ls = pcbnew.LSET(); ls.AddLayer(pcbnew.B_Cu); ls.AddLayer(pcbnew.B_Mask); ls.AddLayer(pcbnew.B_Paste)
            p.SetLayerSet(ls)
            p.SetSize(pcbnew.VECTOR2I(MM(0.5), MM(y1 - y0)))
            p.SetPosition(pcbnew.VECTOR2I(MM(round(PAD_X[n] - 100.0, 4)), MM((y0 + y1) / 2 - TOP)))
            fp.Add(p)
    return fp

def base_fp():
    """メイン基板の側: 切り欠きの縁(local Y = 0)の内側、**上の面と裏の面の両方**にパッド7つずつ(2026-11-25、ユーザー: 表裏どちらでもはんだで固定できるように)。
    上と裏の同じ番号のパッドは同じピン(KiCad では同じ番号のパッドは同じネットになる)。上と裏をつなぐビアは配線のときに置く。
    回転 0 = チップの面(縁の外)が画面の上 = 左のエンコーダ(J5)。右(J6)は 180°。
    原点は縁の上の、エンコーダ基板の真ん中(機体の x 0)。エンコーダ基板の裏の面は縁にぴったり(local Y 0。2026-11-24 にすき間 0.2mm をやめた。ユーザー)"""
    fp = pcbnew.FOOTPRINT(None)
    fp.SetFPID(pcbnew.LIB_ID('KOGUMA-Mk4', 'ENC_Base_Edge'))
    fp.SetLibDescription('KOGUMA MK4 main board for tire 24mm: solder pads on BOTH the top and the bottom side along the cutout edge (local Y=0) for the encoder board '
                         'standing right at the edge (back face at Y=0, chip face at Y=-0.6). Pads 0.5x0.8 from Y=0.2 to 1.0, pitch 0.8. '
                         'Rotation 0 = chip side toward the top of the screen (left encoder J5, edge at robot y +16.9); rotate 180deg for the right encoder J6 (y -16.9)')
    fp.SetAttributes(pcbnew.FP_SMD)
    # 上の面(F)のパッド7つ、続けて裏の面(B)のパッド7つ。裏は上の真下(上から見て同じ位置)
    for layers in ((pcbnew.F_Cu, pcbnew.F_Mask, pcbnew.F_Paste), (pcbnew.B_Cu, pcbnew.B_Mask, pcbnew.B_Paste)):
        for n in ORDER:
            p = pcbnew.PAD(fp)
            p.SetNumber(n); p.SetShape(pcbnew.PAD_SHAPE_ROUNDRECT); p.SetRoundRectRadiusRatio(0.1)
            p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            ls = pcbnew.LSET()
            for layer in layers:
                ls.AddLayer(layer)
            p.SetLayerSet(ls)
            p.SetSize(pcbnew.VECTOR2I(MM(0.5), MM(0.8)))
            p.SetPosition(pcbnew.VECTOR2I(MM(round(-(PAD_X[n] - 100.0), 4)), MM(0.6)))   # 左のエンコーダ: チップの面から見た左右が、上から見ると逆
            fp.Add(p)
    # F.Fab: エンコーダ基板(0.6mm)と縁
    for (a, b) in (((-3.0, 0.0), (3.0, 0.0)), ((-3.0, -0.6), (3.0, -0.6)), ((-3.0, 0.0), (-3.0, -0.6)), ((3.0, 0.0), (3.0, -0.6)), ((-4.5, 0.0), (4.5, 0.0))):
        s = pcbnew.PCB_SHAPE(fp); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetLayer(pcbnew.F_Fab); s.SetWidth(MM(0.05))
        s.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); s.SetEnd(pcbnew.VECTOR2I(MM(b[0]), MM(b[1]))); fp.Add(s)
    return fp

def save_fp(fp, libdir, name):
    fp.SetFPID(pcbnew.LIB_ID('', name))
    pcbnew.FootprintSave(libdir, fp)

def track(b, net, layer, pts, w):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
        t.SetWidth(MM(w)); t.SetLayer(layer); t.SetNet(net); b.Add(t)

def via(b, net, x, y):
    v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y))); v.SetWidth(MM(0.6)); v.SetDrill(MM(0.3)); v.SetNet(net); b.Add(v)

def build():
    ensure_project()
    lib = os.path.join(DST, 'KOGUMA-Mk4_Encoder.pretty')
    save_fp(edge_pad_fp(), lib, 'ENC_Edge')
    # メイン基板の側の ENC_Base_Edge は書かない(2026-12-12。メイン基板は変えない。KiCad 10 で保存し直されていて、KiCad 9 では書けない)。
    # base_fp() は寸法の記録として残す
    path = os.path.join(DST, NAME + '.kicad_pcb')
    # 古い配線(segment・via)・外形・文字(gr_*)は、読み込む前にファイルの文字の上で消す
    # (KiCad 9.0.9 の Python では、GetDrawings() が使えず、Remove() でトラックを消すと GetFootprints() が壊れるため)
    text = open(path).read()
    for blk in top_blocks(text):
        if blk.lstrip().startswith(('(segment', '(via', '(gr_')):
            text = text.replace('\t' + blk + '\n', '', 1)
    open(path, 'w').write(text)
    b = pcbnew.LoadBoard(path)
    nets = {n.GetNetname(): n for n in b.GetNetsByName().values()}
    fps = {f.GetReference(): f for f in b.GetFootprints()}   # 一覧は最初に1回だけ取る
    # 外形
    for (a, c) in (((X0, TOP), (X1, TOP)), ((X1, TOP), (X1, BOT)), ((X1, BOT), (X0, BOT)), ((X0, BOT), (X0, TOP))):
        s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.05))
        s.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); s.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1]))); b.Add(s)
    for txt, y in (('KOGUMA MK4 ENC t24 (AS5147U)  6.0 x 8.75 x 0.6mm, 2 layers, tire 24mm / mount t24v2', TOP - 2.0),
                   ('chip side = F (faces the magnet). J1 pads on B (toward the main board), soldered on the main board top and/or bottom face. C1 on B', TOP - 1.4),
                   ('robot z: top edge 16.9, J1 pads 16.0-14.4 and 13.4-12.4, main board 14.2-13.6 (no copper), chip center 12.0, bottom edge 8.15', TOP - 0.8)):
        t = pcbnew.PCB_TEXT(b); t.SetText(txt); t.SetLayer(pcbnew.Cmts_User); t.SetTextSize(pcbnew.VECTOR2I(MM(0.4), MM(0.4)))
        t.SetPosition(pcbnew.VECTOR2I(MM(100.0), MM(y))); b.Add(t)
    # ---- ネット: 回路図にあってまだ基板にないネット(AS5147U の使わない足、J1 の CAL)を足す ----
    for name in list(U1_NET.values()) + [J1_CAL_NET]:
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(b, name); b.Add(n); nets[name] = n
    # J1 を新しいフットプリントに(ネットは古い J1 のパッドから写す。CAL(2)だけはつながないネットに)
    old = fps['J1']; padnet = {p.GetNumber(): p.GetNet() for p in old.Pads()}
    padnet['2'] = nets[J1_CAL_NET]
    new = edge_pad_fp(); new.SetReference('J1'); new.SetValue(old.GetValue())
    new.SetPosition(pcbnew.VECTOR2I(MM(100.0), MM(TOP)))
    for p in new.Pads():
        p.SetNet(padnet[p.GetNumber()])
    new.Reference().SetVisible(False); new.Value().SetVisible(False)
    new.SetPath(old.GetPath()); new.SetSheetname(old.GetSheetname()); new.SetSheetfile(old.GetSheetfile())
    b.Remove(old); b.Add(new)
    # ---- U1 を AS5147U(TSSOP-14)に。ライブラリから読み、回転 +90° で信号の足(1〜5番)を下の列に ----
    old = fps['U1']
    u1 = pcbnew.FootprintLoad(os.path.join(DST, 'KOGUMA-Mk4_Encoder.pretty'), U1_FP)
    u1.SetFPID(pcbnew.LIB_ID('KOGUMA-Mk4_Encoder', U1_FP))
    u1.SetReference('U1'); u1.SetValue('AS5147U')
    u1.SetPosition(pcbnew.VECTOR2I(MM(100.0), MM(CY))); u1.SetOrientationDegrees(90)
    u1.SetPath(old.GetPath()); u1.SetSheetname(old.GetSheetname()); u1.SetSheetfile(old.GetSheetfile())
    for p in u1.Pads():
        p.SetNet(nets[U1_NET[p.GetNumber()]])
    b.Remove(old); b.Add(u1)
    upad = {p.GetNumber(): p for p in u1.Pads()}
    def ux(n):
        return round(upad[n].GetPosition().x / 1e6, 4)
    def uy(n):
        return round(upad[n].GetPosition().y / 1e6, 4)
    # 足の位置を確かめる: 下の列は左から 1〜5番、上の列の 13番は 1番の真上(回転を間違えると配線が全部ずれる)
    assert abs(ux('1') - 98.05) < 0.001 and uy('1') > CY + 2.8, (ux('1'), uy('1'))
    assert abs(ux('13') - 98.7) < 0.001 and uy('13') < CY - 2.8, (ux('13'), uy('13'))
    low_in = uy('1') - 0.7375 + 0.3     # 下の列のパッドの、チップの中心の側の端より 0.3mm 内(線の始まり)
    top_in = uy('13') + 0.7375 - 0.2    # 上の列のパッドの、中心の側の端より 0.2mm 内
    top_out = uy('13') - 0.7375 + 0.2   # 上の列のパッドの、外の側の端より 0.2mm 内
    # ---- C1(裏)。3V3 のパッドを右(3V3 のビアの下)、GND のパッドを左(GND のビアの下)に ----
    c1 = fps['C1']; c1.SetPosition(pcbnew.VECTOR2I(MM(101.98), MM(107.5)))
    c1p = {p.GetNumber(): p for p in c1.Pads()}
    if c1p['1'].GetPosition().x < c1p['2'].GetPosition().x:      # 1番(+3V3)が左なら 180° 回す
        c1.SetOrientationDegrees(c1.GetOrientationDegrees() + 180)
    c1p = {p.GetNumber(): p for p in c1.Pads()}
    c3 = (c1p['1'].GetPosition().x / 1e6, c1p['1'].GetPosition().y / 1e6)
    cg = (c1p['2'].GetPosition().x / 1e6, c1p['2'].GetPosition().y / 1e6)
    for f in (u1, c1):
        f.Reference().SetVisible(False)
    F, B = pcbnew.F_Cu, pcbnew.B_Cu
    n_cs, n_sck, n_miso, n_mosi = nets['/ENC_CS'], nets['/ENC_SCK'], nets['/ENC_MISO'], nets['/ENC_MOSI']
    n3, ng = nets['+3V3'], nets['GND']
    pad_in = LOW_Y1 - 0.3                # 下の段のパッドの中(線の終わり)
    # ---- 信号: 下の列の足から IC の下を上へ(F)→ ビア → J1 の下の段のパッドへ下から(B)----
    # ビアは IC の足の列の間(パッドから 0.5mm 以上)、下の段のパッドの下の端(LOW_Y1)から 0.5mm 以上下に置く
    v_cs, v_sck, v_miso, v_mosi = (PAD_X['6'], 105.6), (PAD_X['5'], 105.6), (PAD_X['3'], 105.0), (ux('4'), 106.4)
    track(b, n_cs, F, [(ux('1'), low_in), (ux('1'), 106.3), (v_cs[0], 105.85), v_cs], 0.2)
    track(b, n_sck, F, [(ux('2'), low_in), (ux('2'), 105.9), v_sck], 0.2)
    # MISO と MOSI は J1 の並びと逆なので、MISO は F で右上のビアへ、MOSI は真上のビアから B で左上へ(ここで交わる)
    track(b, n_miso, F, [(ux('3'), low_in), (ux('3'), 105.65), v_miso], 0.2)
    track(b, n_mosi, F, [(ux('4'), low_in), v_mosi], 0.2)
    for v, n in ((v_cs, n_cs), (v_sck, n_sck), (v_miso, n_miso), (v_mosi, n_mosi)):
        via(b, n, *v)
    track(b, n_cs, B, [v_cs, (v_cs[0], pad_in)], 0.2)
    track(b, n_sck, B, [v_sck, (v_sck[0], pad_in)], 0.2)
    track(b, n_miso, B, [v_miso, (v_miso[0], pad_in)], 0.2)
    track(b, n_mosi, B, [v_mosi, (PAD_X['4'], v_mosi[1] - (v_mosi[0] - PAD_X['4'])), (PAD_X['4'], pad_in)], 0.2)
    # ---- 上の段と下の段のパッドをつなぐ(B、0.2mm)。線はレジストでおおわれるので、メイン基板の縁の所にはんだは流れない ----
    for jn in ORDER:
        net = [p for p in fps_j1_pads(b) if p.GetNumber() == jn][0].GetNet()
        track(b, net, pcbnew.B_Cu, [(PAD_X[jn], PAD_Y1 - 0.2), (PAD_X[jn], LOW_Y0 + 0.2)], 0.2)
    # ---- 3V3: VDD(11)と VDD3V3(12)を IC の下でつなぎ(3.3V で使うとき)、右下へ 45° で出してビアへ(F)。
    #      ビアから 3V3 の下の段のパッドへ上へ、C1 へ下へ(B)----
    v3 = (PAD_X['1'], 105.7)
    yj = top_in + 0.35                   # 11番と 12番をつなぐ横の線の高さ
    track(b, n3, F, [(ux('12'), top_in), (ux('12'), yj), (ux('11'), yj)], 0.3)
    track(b, n3, F, [(ux('11'), top_in), (ux('11'), yj), (v3[0], yj + (v3[0] - ux('11'))), v3], 0.3)
    via(b, n3, *v3)
    track(b, n3, B, [v3, (v3[0], pad_in)], 0.3)
    track(b, n3, B, [v3, (c3[0], v3[1] + 0.4), c3], 0.3)
    # ---- GND ----
    # 13番: 上の列の外へ出し、上の縁に沿って右へ(F)、GND のパッドの真上のビアで裏の上の段のパッドへ
    vgt = (PAD_X['7'], VIA_Y)
    track(b, ng, F, [(ux('13'), top_out), (ux('13'), VIA_Y), vgt], 0.3)
    via(b, ng, *vgt)
    track(b, ng, B, [vgt, (vgt[0], PAD_Y0 + 0.3)], 0.3)
    # TEST(5): IC の下を右上へ(F)、ビアから GND の下の段のパッドへ上へ、C1 へ下へ(B)
    vg = (PAD_X['7'], 106.1)
    track(b, ng, F, [(ux('5'), low_in), (ux('5'), 106.6), (ux('5') + 0.5, vg[1]), vg], 0.2)
    via(b, ng, *vg)
    track(b, ng, B, [vg, (vg[0], pad_in)], 0.3)
    track(b, ng, B, [vg, (cg[0], vg[1] + 0.4), cg], 0.3)
    b.Save(path)
    return path

def fps_j1_pads(b):
    """基板の J1 のパッドの一覧"""
    for f in b.GetFootprints():
        if f.GetReference() == 'J1':
            return list(f.Pads())
    return []

def top_blocks(text):
    """(kicad_pcb ...) のすぐ下の S 式を、文字列のまま順に返す"""
    out, depth, start, i, n, instr = [], 0, None, 0, len(text), False
    while i < n:
        c = text[i]
        if instr:
            if c == '\\': i += 1
            elif c == '"': instr = False
        elif c == '"': instr = True
        elif c == '(':
            depth += 1
            if depth == 2: start = i
        elif c == ')':
            if depth == 2: out.append(text[start:i + 1])
            depth -= 1
        i += 1
    return out

def blk_uuid(blk):
    import re
    m = re.search(r'\n\t\t\(uuid "([0-9a-f-]+)"\)', blk)
    return m.group(1) if m else None

if __name__ == '__main__':
    print(build())
