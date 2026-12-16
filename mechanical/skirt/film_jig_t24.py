"""二次スカート(Digi-Key の青い袋)を切るための、3D プリンタで印刷する型(2026-12-16、ユーザー「3D パーツとして印刷して、カッターで切りたい」)。
袋と同じ形の板(film_t24.py の t24v4 と同じ寸法)。袋の上に置いて押さえ、板のふちにカッターの刃を沿わせて切る。
袋の形は前後・左右とも対称なので、型の向きは気にしなくてよい。
使い方(リポジトリの一番上で): python3 mechanical/skirt/film_jig_t24.py
  → mechanical/skirt/film_jig_t24v4.stl(印刷する用)・film_jig_t24v4.step

寸法(mm、袋 t24v4 と同じ):
  - 外: 95 × 46、角 R8
  - 真ん中の穴: 72 × 24.4、角 R5(一次スカート t24v5 の内の穴と同じ)
  - 滑り板の切り欠き: φ6 の穴(中心は前後の端から 2.5mm 内、x ±45)から、端まで幅 6mm で切り開いた U の字
  - 厚さ: 2.0mm(カッターの刃を当てても曲がらず、刃の先が板の上に出すぎない厚さ)"""
import os
import cadquery as cq

VER = 't24v4'
HERE = os.path.dirname(os.path.abspath(__file__))

FILM_LEN = 95.0       # 前後(ユーザー)
FILM_WID = 46.0       # 横(ユーザー)
CORNER_R = 8.0        # 外の角の丸み(film_t24.py と同じ)
HOLE_LEN = 72.0       # 真ん中の穴(一次スカート t24v5 の内の穴)
HOLE_WID = 24.4
HOLE_R = 5.0
SKID_X = 45.0         # 滑り板の中心(前後)
SKID_HOLE_R = 3.0     # 滑り板(φ5)を通す穴の半径
THICK = 2.0           # 型の厚さ

# 1. 外の形: 角の丸い長方形の板
jig = cq.Workplane('XY').rect(FILM_LEN, FILM_WID).extrude(THICK)
jig = jig.edges('|Z').fillet(CORNER_R)

# 2. 真ん中の穴: 角の丸い長方形で抜く
hole = cq.Workplane('XY').rect(HOLE_LEN, HOLE_WID).extrude(THICK).edges('|Z').fillet(HOLE_R)
jig = jig.cut(hole)

# 3. 滑り板の切り欠き(前と後ろ): 丸い穴と、穴から端までの四角で抜く(U の字)
front_circle = cq.Workplane('XY').center(SKID_X, 0).circle(SKID_HOLE_R).extrude(THICK)
front_slot = cq.Workplane('XY').center(SKID_X + 5.0, 0).rect(10.0, 2 * SKID_HOLE_R).extrude(THICK)
back_circle = cq.Workplane('XY').center(-SKID_X, 0).circle(SKID_HOLE_R).extrude(THICK)
back_slot = cq.Workplane('XY').center(-SKID_X - 5.0, 0).rect(10.0, 2 * SKID_HOLE_R).extrude(THICK)
jig = jig.cut(front_circle).cut(front_slot).cut(back_circle).cut(back_slot)

assert jig.val().isValid()
bb = jig.val().BoundingBox()
volume_mm3 = jig.val().Volume()
print(f'型 {VER}: {bb.xlen:.1f} × {bb.ylen:.1f} × {bb.zlen:.1f}mm、体積 {volume_mm3:.0f} mm³、'
      f'重さ 約 {volume_mm3 * 1.24 / 1000:.1f} g(PLA)')

cq.exporters.export(jig, os.path.join(HERE, f'film_jig_{VER}.step'))
cq.exporters.export(jig, os.path.join(HERE, f'film_jig_{VER}.stl'), tolerance=0.01, angularTolerance=0.1)
print('書き出した')
