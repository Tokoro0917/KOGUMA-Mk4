"""タイヤ24mm のモーターマウント(t24v15、右)の強さとたわみを、立体の FEM で調べる(2026-12-28、ユーザー「モータマウントの強度は大丈夫?」)。
使い方(gmsh・scikit-fem・pyamg のある Python で、リポジトリの一番上から):
    python3 docs/calc/t24_mount_fem.py [STEP]   → 数字(ログは mechanical/motor_mount/fem_t24v15/ に残す)
    --turn-only でターンの向きだけ、--save 名前.npz で図のための網目・応力・動きをファイルに残す
やり方(ホイールの FEM docs/calc/t24_wheel_fem.py・t24_wheel_detail.py と同じ道具):
  - 形は mechanical/order_t24/02_motor_mount_R_t24v15.step(機体の座標。車軸 (0, y, 12.0)、右、外が -y)
  - 材料はホイールと同じ見方(弾性率 2,650MPa、引っ張り強さ 41MPa で安全率を見る。Temp Resin は 60〜71MPa なので厳しめ)
  - 固定: ねじ 2 本の下穴の面(M2、φ1.6)と、その柱の下の面(ねじの頭がフレームごと締める所、半径 2.0 の中)
  - フレームが下から支える: マウントの下の面(z 2.8)のうち、フレーム(mechanical/frame/frame_t24v10_3d.step)の上にある所は、
    下へは動けない(押す向きだけ受ける)。はじめは全部を支えにして解き、フレームがマウントを引っぱっている所(浮く所)を外して解き直す。
    外した所がフレームに食い込んでいたら戻す。変わらなくなるまでくり返す(接触の計算)。--no-frame でねじだけで支える(厳しすぎる見方)
  - 力: 車軸を受ける軸受の力(docs/calc/t24_wheel_strength.py と同じ見方。外の軸受の真ん中 y -22.2、内の軸受の力は 1.6mm 内)
    - 軸受が穴を押す力は、押す向きの側の半分の穴の面に均一に広げる。外の軸受は穴の y -22.6〜-21.1、内の軸受は -21.1〜-19.6
    - 車軸の向きの力(タイヤの横の力)は軸受のつばが受ける。内向き(+y)は外のつばの面(y -22.6)、外向き(-y)は内のつばの面(y -19.6)
  - 1N ずつの力で解いて足し合わせる。モーターの穴にかかるギアの力は入れていない(ターンの滑る限界と、加速の限界は同時に来ないため)"""
import os
import sys
import numpy as np
from skfem import Basis, ElementTetP2, ElementVector, FacetBasis, asm, LinearForm
from skfem.models.elasticity import linear_elasticity, lame_parameters
from scipy.sparse.linalg import cg
import pyamg
import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
sys.path.insert(0, HERE)
import t24_wheel_fem as fem           # make_mesh・stresses・材料の値を使う
import t24_wheel_strength as ws       # タイヤの力(wheel_loads)

AZ = 12.0                             # 車軸の高さ
R_BORE = 3.0                          # 軸受の穴 φ6.0
Y_SEAT_OUT, Y_SPLIT, Y_SEAT_IN = -22.6, -21.1, -19.6   # 外のつばの面、外と内の軸受の境、内のつばの面
R_FLANGE = 3.6                        # 軸受のつば(LF-630 のつば φ7.2)
SCREWS = ((6.8, -18.4), (-21.0, -18.4))
R_SCREW_HOLE = 0.8                    # M2 の下穴 φ1.6
R_POST = 2.0                          # 柱の半径
FRAME_TOP = 2.8                       # マウントの下の面
SPAN = 1.6                            # 外の軸受と内の軸受の力の間(t24_wheel_strength.py と同じ)


def r_axle(x):
    """車軸からの半径"""
    return np.sqrt(x[0]**2 + (x[2] - AZ)**2)


def bearing_forces(n_up, f_in):
    """タイヤの縦の力 n_up(上向き)と横の力 f_in(+y が内向き)から、マウントが受ける力を返す。
    車軸のつり合い: 外の軸受の真ん中のまわりのモーメントと、縦の力の合計。マウントは車軸が受ける力の逆を受ける。
    返す値: (外の軸受の縦の力, 内の軸受の縦の力, 車軸の向きの力) [N](どれもマウントが受ける向き、上 +・内 +)"""
    a = ws.Y_BRG_OUT - ws.Y_TIRE                     # タイヤの真ん中から外の軸受までの長さ 6.85mm
    moment = -a * n_up + ws.R_TIRE * f_in             # 床の点の力がつくるモーメント(x 軸まわり)
    r_in_axle = -moment / SPAN                        # 内の軸受が車軸を押す縦の力
    r_out_axle = -n_up - r_in_axle                    # 外の軸受が車軸を押す縦の力
    return -r_out_axle, -r_in_axle, f_in


def unit_loads(m, basis, e):
    """1N ずつの力を作る: 外の軸受(上・下)、内の軸受(上・下)、外のつば(+y)、内のつば(-y)"""
    def force(facets, d):
        fb = FacetBasis(m, e, facets=facets)

        @LinearForm
        def f(v, w):
            return d[0] * v[0] + d[1] * v[1] + d[2] * v[2]
        return asm(f, fb)

    def normalize(F, axis):
        total = F[basis.nodal_dofs[axis]].sum() + F[basis.edge_dofs[axis]].sum()
        return F / abs(total)

    loads = {}
    for name, y0, y1 in (('外', Y_SEAT_OUT, Y_SPLIT), ('内', Y_SPLIT, Y_SEAT_IN)):
        # 軸受が上へ押すときは、穴の上の半分(z > 車軸)を押す。下へ押すときは下の半分
        up = m.facets_satisfying(lambda x: (np.abs(r_axle(x) - R_BORE) < 0.03) & (x[1] > y0 - 0.01) & (x[1] < y1 + 0.01) & (x[2] > AZ),
                                 boundaries_only=True)
        down = m.facets_satisfying(lambda x: (np.abs(r_axle(x) - R_BORE) < 0.03) & (x[1] > y0 - 0.01) & (x[1] < y1 + 0.01) & (x[2] < AZ),
                                   boundaries_only=True)
        loads[name + '上'] = normalize(force(up, (0, 0, 1.0)), 2)
        loads[name + '下'] = -normalize(force(down, (0, 0, -1.0)), 2)
        print(f'{name}の軸受の穴: 上の半分 {len(up)}・下の半分 {len(down)} 面', flush=True)
    face_out = m.facets_satisfying(lambda x: (np.abs(x[1] - Y_SEAT_OUT) < 0.02) & (r_axle(x) < R_FLANGE + 0.05), boundaries_only=True)
    face_in = m.facets_satisfying(lambda x: (np.abs(x[1] - Y_SEAT_IN) < 0.02) & (r_axle(x) < R_FLANGE + 0.05), boundaries_only=True)
    print(f'つばの面: 外 {len(face_out)}・内 {len(face_in)} 面', flush=True)
    loads['外つば'] = normalize(force(face_out, (0, 1.0, 0)), 1)
    loads['内つば'] = -normalize(force(face_in, (0, -1.0, 0)), 1)
    return loads


def amg_solver(K, basis, I):
    """AMG(pyamg)で前処理した共役勾配法の準備(ホイールの FEM と同じ)。剛体の動き 6 つを渡す"""
    A = K[I][:, I].tocsr()
    xyz = basis.doflocs[:, I]
    comp = np.zeros(K.shape[0], int)
    comp[basis.nodal_dofs[1]] = 1
    comp[basis.nodal_dofs[2]] = 2
    comp[basis.edge_dofs[1]] = 1
    comp[basis.edge_dofs[2]] = 2
    comp = comp[I]
    B = np.zeros((len(I), 6))
    for c in range(3):
        B[comp == c, c] = 1.0
    B[comp == 0, 3] = -xyz[1, comp == 0]
    B[comp == 1, 3] = xyz[0, comp == 1]
    B[comp == 1, 4] = -xyz[2, comp == 1]
    B[comp == 2, 4] = xyz[1, comp == 2]
    B[comp == 2, 5] = -xyz[0, comp == 2]
    B[comp == 0, 5] = xyz[2, comp == 0]
    return A, pyamg.smoothed_aggregation_solver(A, B=B, max_coarse=2000)


def solve_fixed(K, basis, D, F):
    """D の自由度を 0 にして K u = F を解く"""
    I = np.setdiff1d(np.arange(K.shape[0]), D)
    A, ml = amg_solver(K, basis, I)
    x = np.zeros(K.shape[0])
    x[I], info = cg(A, F[I], rtol=1e-9, maxiter=3000, M=ml.aspreconditioner())
    if info != 0:
        print(f'  共役勾配法が収束しなかった(info {info})', flush=True)
    return x


def prepare(step):
    """形を読んで、硬さの行列・ねじの固定・フレームの上の下の面の自由度・1N ずつの力を作る"""
    fem.STEP = step
    m = fem.make_mesh()
    e = ElementVector(ElementTetP2())
    basis = Basis(m, e)
    lam, mu = lame_parameters(fem.E_MPA, fem.NU)
    K = asm(linear_elasticity(lam, mu), basis).tocsr()

    def screw(x):
        hit = np.zeros(x.shape[1:], bool)
        for sx, sy in SCREWS:
            r = np.sqrt((x[0] - sx)**2 + (x[1] - sy)**2)
            hit = hit | (np.abs(r - R_SCREW_HOLE) < 0.03)                              # 下穴の面
            hit = hit | ((np.abs(x[2] - FRAME_TOP) < 0.02) & (r < R_POST + 0.05))      # 柱の下の面
        return hit
    D_screw = basis.get_dofs(m.facets_satisfying(screw, boundaries_only=True)).all()
    # 下の面(z 2.8)の縦の自由度のうち、フレームの上にあるもの(フレームの厚さの真ん中 z 2.4 の点がフレームの中か)
    bottom = m.facets_satisfying(lambda x: np.abs(x[2] - FRAME_TOP) < 0.02, boundaries_only=True)
    zdofs = basis.get_dofs(bottom).all()                                                    # 下の面の自由度(x・y・z)
    zdofs = np.intersect1d(zdofs, np.concatenate([basis.nodal_dofs[2], basis.edge_dofs[2]]))   # そのうち縦(z)だけ
    zdofs = np.setdiff1d(zdofs, D_screw)
    frame = cq.importers.importStep(os.path.join(ROOT, 'mechanical/frame/frame_t24v10_3d.step')).val()
    on_frame = np.array([frame.isInside(cq.Vector(float(basis.doflocs[0, d]), float(basis.doflocs[1, d]), 2.4)) for d in zdofs])
    zdofs = zdofs[on_frame]
    print(f'自由度 {K.shape[0]}、ねじで固定 {len(D_screw)}、フレームが支える縦の自由度 {len(zdofs)}', flush=True)
    loads = unit_loads(m, basis, e)
    return m, basis, K, D_screw, zdofs, loads


def solve_contact(K, basis, D_screw, zdofs, F, use_frame):
    """フレームが押す向きだけ受ける条件で解く。use_frame が False ならねじだけで支える"""
    if not use_frame:
        return solve_fixed(K, basis, D_screw, F)
    # はじめの支え: ねじだけで支えて解き、下の面がフレームに食い込む所(下へ動く所)を支えにする。
    # 全部を支えにして始めるより、くり返しの回数がずっと少なくてすむ(2026-12-28: 全部からだと 10 回以上かかった)
    u0 = solve_fixed(K, basis, D_screw, F)
    active = u0[zdofs] < 0
    print(f'  ねじだけで解いたとき、フレームに食い込む所 {active.sum()}', flush=True)
    for it in range(15):
        D = np.concatenate([D_screw, zdofs[active]])
        u = solve_fixed(K, basis, D, F)
        reaction = K @ u - F                       # 支えがマウントに加える力(上向きが +)
        pull = active & (reaction[zdofs] < -1e-9)  # フレームがマウントを下へ引っぱっている所 → 外す
        dig = (~active) & (u[zdofs] < -1e-7)       # 外した所がフレームに食い込んでいる → 戻す
        print(f'  接触 {it + 1} 回目: 支え {active.sum()}、外す {pull.sum()}、戻す {dig.sum()}', flush=True)
        if pull.sum() == 0 and dig.sum() == 0:
            return u
        active = (active & ~pull) | dig
    print('  接触の計算が 15 回で落ち着かなかった', flush=True)
    return u


def combine(loads, out_z, in_z, axial):
    """1N ずつの力を、マウントが受ける力で足し合わせる"""
    total = np.zeros_like(loads['外上'])
    if out_z >= 0:
        total = total + out_z * loads['外上']
    else:
        total = total + (-out_z) * loads['外下']
    if in_z >= 0:
        total = total + in_z * loads['内上']
    else:
        total = total + (-in_z) * loads['内下']
    if axial >= 0:
        total = total + axial * loads['外つば']
    else:
        total = total + (-axial) * loads['内つば']
    return total


def bore_tilt_deg(m, basis, ut):
    """軸受の穴の傾き(車軸がどれだけ傾くか)[度]: 穴の外の端と内の端の、縦・横の動きの差から"""
    uz = ut[basis.nodal_dofs[2]]
    ux = ut[basis.nodal_dofs[0]]
    near = np.abs(r_axle(m.p) - R_BORE) < 0.03
    out_end = near & (np.abs(m.p[1] - Y_SEAT_OUT) < 0.3)
    in_end = near & (np.abs(m.p[1] - Y_SEAT_IN) < 0.3)
    dz = uz[in_end].mean() - uz[out_end].mean()
    dx = ux[in_end].mean() - ux[out_end].mean()
    return np.degrees(np.arctan2(np.hypot(dz, dx), Y_SEAT_IN - Y_SEAT_OUT)), uz[out_end].mean(), uz[in_end].mean()


def option_value(name):
    """コマンドの「--save 名前」のような指定から、名前を取り出す(無ければ None)"""
    if name not in sys.argv:
        return None
    return sys.argv[sys.argv.index(name) + 1]


def main(step, use_frame):
    m, basis, K, D_screw, zdofs, loads = prepare(step)
    cen = m.p[:, m.t].mean(axis=1)
    # タイヤの縦・横の力は、どちらも (機体 + 吸引) の重さに比例する(t24_wheel_strength.py の wheel_loads)。
    # 力の向きの割合が同じなら、フレームが支える所も同じになり、応力・たわみは力に比例する。
    # そこで 1,000g で解き、600g は比例で出す(接触の計算は時間がかかるので)
    n, f = ws.wheel_loads(1000)
    n600, f600 = ws.wheel_loads(600)
    scale600 = n600 / n
    patterns = [('ターンの外の車輪(滑る限界、横の力は内向き)', f),
                ('横の力が外向き(悪い場合、t24_wheel_strength.py の足し合わせ)', -f)]
    if '--turn-only' in sys.argv:      # 実際のターンの向きだけ解く(形を比べるとき、時間を半分にする)
        patterns = patterns[:1]
    for title, f_in in patterns:
        out_z, in_z, axial = bearing_forces(n, f_in)
        print(f'\n{title}、吸引 1,000g: タイヤ 縦 {n:.1f}N・横 {f_in:.1f}N → マウントが受ける力 外の軸受 {out_z:+.0f}N・内の軸受 {in_z:+.0f}N・車軸の向き {axial:+.1f}N'
              f'(600g はこの {scale600:.2f} 倍)', flush=True)
        ut = solve_contact(K, basis, D_screw, zdofs, combine(loads, out_z, in_z, axial), use_frame)
        vm, s1 = fem.stresses(m, basis, ut)
        tilt, uz_out, uz_in = bore_tilt_deg(m, basis, ut)
        p999 = np.percentile(s1, 99.9)
        for suction, sc in ((1000, 1.0), (600, scale600)):
            print(f'  吸引 {suction}g: 最大主応力 {s1.max() * sc:.1f} MPa → 安全率 {fem.STRENGTH_MPA / (s1.max() * sc):.1f}'
                  f'(要素の 99.9% はこれより低い {p999 * sc:.1f} MPa → {fem.STRENGTH_MPA / (p999 * sc):.1f})'
                  f'、車軸の傾き {tilt * sc:.3f}°、軸受の穴の縦の動き 外の端 {uz_out * 1000 * sc:+.1f} µm・内の端 {uz_in * 1000 * sc:+.1f} µm', flush=True)
        save_path = option_value('--save')
        if save_path is not None:      # 図を描くために、網目と応力と動きをファイルに残す(1,000g の値)
            np.savez_compressed(save_path, p=m.p, t=m.t, s1=s1, u=ut[basis.nodal_dofs], scale600=scale600)
        order = np.argsort(-s1)
        for j in order[:8]:
            print(f'  PEAK(1,000g) s1 {s1[j]:.1f} MPa  x {cen[0, j]:.2f}  y {cen[1, j]:.2f}  z {cen[2, j]:.2f}', flush=True)


if __name__ == '__main__':
    args = []
    for i in range(1, len(sys.argv)):
        if sys.argv[i].startswith('--'):
            continue
        if sys.argv[i - 1] == '--save':        # --save のあとの名前は STEP ではない
            continue
        args.append(sys.argv[i])
    step = args[0] if args else os.path.join(ROOT, 'mechanical/order_t24/02_motor_mount_R_t24v15.step')
    main(step, '--no-frame' not in sys.argv)
