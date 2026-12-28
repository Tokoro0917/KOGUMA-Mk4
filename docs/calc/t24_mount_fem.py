"""タイヤ24mm のモーターマウント(t24v15、右)の強さとたわみを、立体の FEM で調べる(2026-12-28、ユーザー「モータマウントの強度は大丈夫?」)。
使い方(gmsh・scikit-fem・pyamg のある Python で、リポジトリの一番上から):
    python3 docs/calc/t24_mount_fem.py [STEP]   → 数字(ログは mechanical/motor_mount/fem_t24v15/ に残す)
やり方(ホイールの FEM docs/calc/t24_wheel_fem.py・t24_wheel_detail.py と同じ道具):
  - 形は mechanical/order_t24/02_motor_mount_R_t24v15.step(機体の座標。車軸 (0, y, 12.0)、右、外が -y)
  - 材料はホイールと同じ見方(弾性率 2,650MPa、引っ張り強さ 41MPa で安全率を見る。Temp Resin は 60〜71MPa なので厳しめ)
  - 固定: ねじ 2 本の下穴の面(M2、φ1.6)と、その柱の下の面(ねじの頭がフレームごと締める所、半径 2.0 の中)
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


def solve(step):
    fem.STEP = step
    m = fem.make_mesh()
    e = ElementVector(ElementTetP2())
    basis = Basis(m, e)
    lam, mu = lame_parameters(fem.E_MPA, fem.NU)
    K = asm(linear_elasticity(lam, mu), basis)

    def fixed(x):
        hit = np.zeros(x.shape[1:], bool)
        for sx, sy in SCREWS:
            r = np.sqrt((x[0] - sx)**2 + (x[1] - sy)**2)
            hit = hit | (np.abs(r - R_SCREW_HOLE) < 0.03)                              # 下穴の面
            hit = hit | ((np.abs(x[2] - FRAME_TOP) < 0.02) & (r < R_POST + 0.05))      # 柱の下の面
        return hit
    facets = m.facets_satisfying(fixed, boundaries_only=True)
    print(f'固定する面 {len(facets)}', flush=True)
    D = basis.get_dofs(facets).all()
    loads = unit_loads(m, basis, e)
    I = np.setdiff1d(np.arange(K.shape[0]), D)
    A = K[I][:, I].tocsr()
    print(f'自由度 {K.shape[0]}', flush=True)
    # ホイールの FEM と同じく、AMG(pyamg)で前処理した共役勾配法で解く。剛体の動き 6 つを渡す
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
    ml = pyamg.smoothed_aggregation_solver(A, B=B, max_coarse=2000)
    u = {}
    for name, F in loads.items():
        x = np.zeros(K.shape[0])
        x[I], info = cg(A, F[I], rtol=1e-9, maxiter=3000, M=ml.aspreconditioner())
        if info != 0:
            print(f'  {name}: 共役勾配法が収束しなかった(info {info})', flush=True)
        u[name] = x
        print(f'  {name}: 解いた', flush=True)
    return m, basis, u


def combine(u, out_z, in_z, axial):
    """1N ずつの解を、マウントが受ける力で足し合わせる"""
    total = np.zeros_like(u['外上'])
    if out_z >= 0:
        total = total + out_z * u['外上']
    else:
        total = total + (-out_z) * u['外下']
    if in_z >= 0:
        total = total + in_z * u['内上']
    else:
        total = total + (-in_z) * u['内下']
    if axial >= 0:
        total = total + axial * u['外つば']
    else:
        total = total + (-axial) * u['内つば']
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


def main(step):
    m, basis, u = solve(step)
    cases = []
    for suction in (600, 1000):
        n, f = ws.wheel_loads(suction)
        cases.append((f'吸引 {suction}g ターンの外の車輪(滑る限界、横の力は内向き)', n, f))
        cases.append((f'吸引 {suction}g 横の力が外向き(悪い場合、t24_wheel_strength.py の足し合わせ)', n, -f))
    cen = m.p[:, m.t].mean(axis=1)
    for title, n, f in cases:
        out_z, in_z, axial = bearing_forces(n, f)
        ut = combine(u, out_z, in_z, axial)
        vm, s1 = fem.stresses(m, basis, ut)
        k = int(np.argmax(s1))
        tilt, uz_out, uz_in = bore_tilt_deg(m, basis, ut)
        print(f'\n{title}: タイヤ 縦 {n:.1f}N・横 {f:.1f}N → マウントが受ける力 外の軸受 {out_z:+.0f}N・内の軸受 {in_z:+.0f}N・車軸の向き {axial:+.1f}N')
        print(f'  最大主応力 {s1.max():.1f} MPa(場所 x {cen[0, k]:.2f}・y {cen[1, k]:.2f}・z {cen[2, k]:.2f})→ 安全率 {fem.STRENGTH_MPA / s1.max():.1f}'
              f'、ミーゼス {vm.max():.1f} MPa')
        order = np.argsort(-s1)
        for j in order[:5]:
            print(f'  PEAK s1 {s1[j]:.1f} MPa  x {cen[0, j]:.2f}  y {cen[1, j]:.2f}  z {cen[2, j]:.2f}')
        print(f'  軸受の穴の縦の動き: 外の端 {uz_out * 1000:+.1f} µm、内の端 {uz_in * 1000:+.1f} µm、車軸の傾き {tilt:.3f}°', flush=True)


if __name__ == '__main__':
    step = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'mechanical/order_t24/02_motor_mount_R_t24v15.step')
    main(step)
