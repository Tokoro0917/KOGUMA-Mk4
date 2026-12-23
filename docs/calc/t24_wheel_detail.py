"""ホイール t24v10 の FEM をくわしく見る(2026-12-05、夜通しの改良で使ったものをリポジトリに入れた。元は t24_wheel_compare.py)。
t24_wheel_compare.py の数字(つまむ・ターンの安全率・横へ)に、次を足して出す:
  - PEAK: 最大主応力の大きい要素の上位 8 つの場所(車軸からの半径 r、y、真下からの角度)
  - GROUP: 場所ごと(ピンの穴のまわり・内の円板・外の面・そのほか)の一番大きい値
  - EXCL: ピンの穴の底の尖った角(r < 1.8、y -28.0 ± 0.3)を除いた安全率。ここはメッシュしだいで値が動く(固定した縁の角)
  - PINCH_MID: タイヤの幅の真ん中(y -29.05)を上下からつまんだときに直径が縮む量
スポークの向きで値が変わる(真下がスポークか窓か)ので、t24v10 は向きを 3 つ(phase_deg 18・0・-18)変えて解き、悪い方を使った。
使い方(gmsh・scikit-fem・pyamg のある Python で、リポジトリの一番上から。1 つの向き 3〜5 分、メモリ 3〜5GB):
    python3 mechanical/wheel/wheel_t24v10_phases.py 形のフォルダ   → phase18.step・phase0.step・phase_m18.step を作る(cadquery のある Python で)
    python docs/calc/t24_wheel_detail.py 形のフォルダ             → フォルダの中の STEP を 1 つずつ解く
2026-12-05 の結果(t24v10): mechanical/wheel/fem_t24v10/ のログ 3 つ"""
import os
import sys
import glob
import json
import numpy as np
from skfem import Basis, ElementTetP2, ElementVector, FacetBasis, asm, LinearForm
from skfem.models.elasticity import linear_elasticity, lame_parameters
from scipy.sparse.linalg import cg
import pyamg
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t24_wheel_fem as fem           # make_mesh(STEP は fem.STEP で渡す)と stresses を使う
import t24_wheel_strength as ws

ROOT = os.path.join(HERE, '..', '..')
AZ = 12.0
R_OUT = 10.0                          # タイヤを受ける外の輪の外の面
R_PIN = 1.495                         # t24v8 のピンの穴(φ2.99)
PIN_BOTTOM = -28.0                    # t24v7 から穴の底は y -28.0
Y_OUT, Y_IN = -33.3, -24.8
Y_MID = (Y_OUT + Y_IN) / 2           # タイヤの幅の真ん中 -29.05


def unit_loads(m, basis, e):
    """力を 1N ずつかけた形を作る: 縦・横(接地の所)、つまむ(外の端の上と下)"""
    def r_of(x):
        return np.sqrt(x[0]**2 + (x[2] - AZ)**2)

    def ang_of(x):
        return np.arctan2(x[0], -(x[2] - AZ))       # 真下から測った角度

    def normalize(F, axis):
        total = F[basis.nodal_dofs[axis]].sum() + F[basis.edge_dofs[axis]].sum()
        return F / total

    def force(facets, d):
        fb = FacetBasis(m, e, facets=facets)

        @LinearForm
        def f(v, w):
            return d[0] * v[0] + d[1] * v[1] + d[2] * v[2]
        return asm(f, fb)

    ground = m.facets_satisfying(lambda x: (np.abs(r_of(x) - R_OUT) < 0.05) & (np.abs(ang_of(x)) <= np.radians(30) + 1e-6)
                                 & (x[1] > Y_OUT - 0.01) & (x[1] < Y_IN + 0.01), boundaries_only=True)
    F_v = normalize(force(ground, (0, 0, 1.0)), 2)
    F_h = normalize(force(ground, (0, 1.0, 0)), 1)
    # つまむ: 外の端から 1mm の幅、真下と真上の ±10°。下は上へ、上は下へ 1N ずつ
    low = m.facets_satisfying(lambda x: (np.abs(r_of(x) - R_OUT) < 0.05) & (np.abs(ang_of(x)) <= np.radians(10) + 1e-6)
                              & (x[1] > Y_OUT - 0.01) & (x[1] < Y_OUT + 1.01), boundaries_only=True)
    high = m.facets_satisfying(lambda x: (np.abs(r_of(x) - R_OUT) < 0.05) & (np.abs(ang_of(x)) >= np.radians(170) - 1e-6)
                               & (x[1] > Y_OUT - 0.01) & (x[1] < Y_OUT + 1.01), boundaries_only=True)
    F_p = normalize(force(low, (0, 0, 1.0)), 2) - normalize(force(high, (0, 0, -1.0)), 2) * 1.0
    # 第 5 回 a が足した所: タイヤの幅の真ん中(y -29.05 ± 0.5)を、真下と真上の ±10° で 1N ずつつまむ
    low_mid = m.facets_satisfying(lambda x: (np.abs(r_of(x) - R_OUT) < 0.05) & (np.abs(ang_of(x)) <= np.radians(10) + 1e-6)
                                  & (np.abs(x[1] - Y_MID) < 0.51), boundaries_only=True)
    high_mid = m.facets_satisfying(lambda x: (np.abs(r_of(x) - R_OUT) < 0.05) & (np.abs(ang_of(x)) >= np.radians(170) - 1e-6)
                                   & (np.abs(x[1] - Y_MID) < 0.51), boundaries_only=True)
    F_pm = normalize(force(low_mid, (0, 0, 1.0)), 2) - normalize(force(high_mid, (0, 0, -1.0)), 2) * 1.0
    return F_v, F_h, F_p, F_pm


def solve_case(step):
    fem.STEP = step
    m = fem.make_mesh()
    e = ElementVector(ElementTetP2())
    basis = Basis(m, e)
    lam, mu = lame_parameters(fem.E_MPA, fem.NU)
    K = asm(linear_elasticity(lam, mu), basis)

    def on_pin(x):
        r = np.sqrt(x[0]**2 + (x[2] - AZ)**2)
        side = (np.abs(r - R_PIN) < 0.03) & (x[1] > PIN_BOTTOM - 0.05) & (x[1] < -23.15)
        bottom = (np.abs(x[1] - PIN_BOTTOM) < 0.03) & (r < R_PIN + 0.03)
        return side | bottom
    D = basis.get_dofs(m.facets_satisfying(on_pin, boundaries_only=True)).all()
    F_v, F_h, F_p, F_pm = unit_loads(m, basis, e)
    I = np.setdiff1d(np.arange(K.shape[0]), D)
    A = K[I][:, I].tocsr()
    print(f'{os.path.basename(step)}: 自由度 {K.shape[0]}', flush=True)
    # 直接法(splu)では 1 つの形で 9〜14GB 使い、メモリが足りず止まった(2026-12-04)。
    # 羽根の FEM(fan_cfd/impeller_fem.py)と同じく、AMG(pyamg)で前処理した共役勾配法で解く。
    # AMG の前処理には、剛体の動き(3 つの平行移動と 3 つの回転)を、粗い所でも表せるように渡す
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
    for name, F in (('縦', F_v), ('横', F_h), ('つまむ', F_p), ('つまむ真ん中', F_pm)):
        x = np.zeros(K.shape[0])
        x[I], info = cg(A, F[I], rtol=1e-9, maxiter=3000, M=ml.aspreconditioner())
        if info != 0:
            print(f'  {name}: 共役勾配法が収束しなかった(info {info})', flush=True)
        u[name] = x
    return m, basis, u


def node_near(m, x, y, z):
    return int(np.argmin((m.p[0] - x)**2 + (m.p[1] - y)**2 + (m.p[2] - z)**2))


def main(folder):
    n_turn, f_turn = ws.wheel_loads(1000)
    rows = []
    for step in sorted(glob.glob(os.path.join(folder, '*.step'))):
        name = os.path.basename(step)[:-5]
        m, basis, u = solve_case(step)
        lo = node_near(m, 0, Y_OUT, AZ - R_OUT)
        hi = node_near(m, 0, Y_OUT, AZ + R_OUT)
        uz = u['つまむ'][basis.nodal_dofs[2]]
        pinch_um = (uz[lo] - uz[hi]) * 1000          # 直径が縮む量 [µm/N]
        lo_mid = node_near(m, 0, Y_MID, AZ - R_OUT)
        hi_mid = node_near(m, 0, Y_MID, AZ + R_OUT)
        uz_mid = u['つまむ真ん中'][basis.nodal_dofs[2]]
        pinch_mid_um = (uz_mid[lo_mid] - uz_mid[hi_mid]) * 1000
        ut = n_turn * u['縦'] + f_turn * u['横']
        vm, s1 = fem.stresses(m, basis, ut)
        side_um = ut[basis.nodal_dofs[1]][lo] * 1000
        # 判定役が足した所: 最大主応力の大きい要素の重心の場所(r、角度、y)を出す
        cen = m.p[:, m.t].mean(axis=1)
        order = np.argsort(-s1)
        for k in order[:8]:
            x0, y0, z0 = cen[:, k]
            r0 = np.hypot(x0, z0 - AZ)
            ang = np.degrees(np.arctan2(x0, -(z0 - AZ)))
            print(f'PEAK s1 {s1[k]:.2f} MPa  r {r0:.2f}  y {y0:.2f}  角度(真下から) {ang:.0f}', flush=True)
        # 第 3 回 a が足した所: 場所ごと(ピンの穴のまわり r < 2.2、内の円板 y > -26.5、外の面 y < -31.5)の一番大きい値も出す
        rr = np.hypot(cen[0], cen[2] - AZ)
        groups = (('ピンの穴のまわり', rr < 2.2), ('内の円板', (rr >= 2.2) & (cen[1] > -26.5)),
                  ('外の面', (rr >= 2.2) & (cen[1] < -31.5)), ('そのほか', (rr >= 2.2) & (cen[1] <= -26.5) & (cen[1] >= -31.5)))
        for gname, mask in groups:
            idx = np.where(mask)[0]
            k = idx[np.argmax(s1[idx])]
            x0, y0, z0 = cen[:, k]
            ang = np.degrees(np.arctan2(x0, -(z0 - AZ)))
            print(f'GROUP {gname}: s1 {s1[k]:.2f} MPa  r {rr[k]:.2f}  y {y0:.2f}  角度(真下から) {ang:.0f}', flush=True)
        # ピンの穴の底の尖った角(r < 1.8、y -28.0 ± 0.3)を除いた一番大きい値
        not_pin_corner = ~((rr < 1.8) & (np.abs(cen[1] - PIN_BOTTOM) < 0.3))
        s1_excl = s1[not_pin_corner].max()
        print(f'EXCL ピンの穴の底の角を除く: s1 {s1_excl:.2f} MPa  安全率 {fem.STRENGTH_MPA / s1_excl:.2f}', flush=True)
        print(f'PINCH_MID タイヤの幅の真ん中 y {Y_MID:.2f}(節点 y {m.p[1, lo_mid]:.2f}/{m.p[1, hi_mid]:.2f}): {pinch_mid_um:.1f} µm/N', flush=True)
        rows.append((name, pinch_um, fem.STRENGTH_MPA / s1.max(), side_um))
        print(f'{name}: つまむと直径が {pinch_um:.0f} µm/N 縮む。吸引 1,000g のターン(縦 {n_turn:.1f}N・横 {f_turn:.1f}N): '
              f'安全率 {fem.STRENGTH_MPA / s1.max():.1f}、外の端が横へ {side_um:.0f} µm', flush=True)
        # 評価のスクリプト(夜通しの改良のワークフロー)が読む 1 行
        print('RESULT ' + json.dumps({'pinch_um_per_N': round(float(pinch_um), 1), 'turn_sf': round(float(fem.STRENGTH_MPA / s1.max()), 2),
                                      'side_um': round(float(side_um), 1), 'dof': int(basis.N),
                                      'pinch_mid_um_per_N': round(float(pinch_mid_um), 1),
                                      'turn_sf_excl_pin_corner': round(float(fem.STRENGTH_MPA / s1_excl), 2)}), flush=True)
    return rows


if __name__ == '__main__':
    rows = main(sys.argv[1])
