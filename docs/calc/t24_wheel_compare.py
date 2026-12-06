"""ホイールの外の輪の端(円板のない側)を硬くする案を、立体の FEM で比べる(2026-12-04、ユーザー「ホイールは触るとたわむ」
「外の輪の端」「計算して車のホイールのようにする」)。
使い方(gmsh と scikit-fem のある Python で。リポジトリの一番上から):
    python docs/calc/t24_wheel_compare.py 形のフォルダ  → 数字と docs/img/tire24/wheel_compare.png
    形のフォルダには mechanical/wheel/wheel_variants_t24.py が書いた STEP(名前.step)を置く
やり方は t24_wheel_fem.py と同じ(四面体の 2 次の要素、JLC Black Resin、平行ピンの穴を固定)。比べるのは
  - つまんだとき: 外の輪の端(外の面から 1mm の幅)の上と下を、1N ずつ内へ押す(指でつまむのと同じ)。直径がどれだけ縮むか
  - 走っているとき: t24_wheel_fem.py と同じ、吸引 1,000g でターンの外の車輪が滑る限界(縦と横の力)。安全率と、外の輪の端が横へ動く量"""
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
    return F_v, F_h, F_p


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
    F_v, F_h, F_p = unit_loads(m, basis, e)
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
    for name, F in (('縦', F_v), ('横', F_h), ('つまむ', F_p)):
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
        ut = n_turn * u['縦'] + f_turn * u['横']
        vm, s1 = fem.stresses(m, basis, ut)
        side_um = ut[basis.nodal_dofs[1]][lo] * 1000
        vol = None
        rows.append((name, pinch_um, fem.STRENGTH_MPA / s1.max(), side_um))
        print(f'{name}: つまむと直径が {pinch_um:.0f} µm/N 縮む。吸引 1,000g のターン(縦 {n_turn:.1f}N・横 {f_turn:.1f}N): '
              f'安全率 {fem.STRENGTH_MPA / s1.max():.1f}、外の端が横へ {side_um:.0f} µm', flush=True)
        # 評価のスクリプト(夜通しの改良のワークフロー)が読む 1 行
        print('RESULT ' + json.dumps({'pinch_um_per_N': round(float(pinch_um), 1), 'turn_sf': round(float(fem.STRENGTH_MPA / s1.max()), 2),
                                      'side_um': round(float(side_um), 1), 'dof': int(basis.N)}), flush=True)
    return rows


if __name__ == '__main__':
    rows = main(sys.argv[1])
    np.save(os.path.join(sys.argv[1], 'rows.npy'), np.array(rows, dtype=object), allow_pickle=True)
