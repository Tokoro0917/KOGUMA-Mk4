/*
 * run_params.h
 * 探索の動きの値（速さ、スラローム、その場旋回、区画の大きさ）。ctrl/run.c と sys/adjust.c が使う
 * ToraNeko.Mk3 の App/config/run_params.h から。クラシック（1 区画 180mm）と MK4（タイヤ 24mm の機体 t24）に直した（2026-11-28）
 *
 * 調整の動き（モード2）と探索（モード0）で同じ値を使うので、ここに 1 か所にまとめる。
 *
 * ■ MK4 で、まだ実機で決めていない値（2026-11-28）
 * 区画の大きさと、そこから計算で決まる距離はクラシックの寸法から決め直した。速さは KOGUMA MK3（クラシック）の値を
 * 参考に、控えめにした。「仮。実機で合わせる」と書いた値（スタートの位置、前壁補正・横壁合わせの距離、吸引・グリップの値）は、
 * MK4 の実機で測って直す。ToraNeko で実機で確かめた日付の入ったコメントは、ToraNeko（ハーフ）での話。
 */
#ifndef CONFIG_RUN_PARAMS_H
#define CONFIG_RUN_PARAMS_H

/* ---- 区画と、スタートの位置 ---- */

#define HALF_CELL_MM 90.0f   /* 区画の半分 [mm]（クラシックの 1 区画は 180mm。ToraNeko のハーフは 45mm） */
#define CELL_MM      180.0f  /* 1 区画 [mm]（柱の中心から次の柱の中心まで） */

/* スタート区画で、機体のお尻を後ろの壁に付けて置いたとき、タイヤの軸が区画のまん中から何 mm 後ろにあるか。
 * 壁の内側は区画のまん中から 84mm 後ろ（区画の半分 90mm − 壁の厚さの半分 6mm）、
 * 機体の後ろの端はフレームの後ろの辺で、タイヤの軸から 50mm 後ろ（docs/calc/frame/design.py の XE。
 * フレームは前後 100mm で、軸はそのまん中）なので、84 − 50 = 34mm。仮。実機で合わせる
 * （ToraNeko は 42 − 32 = 10mm） */
#define START_OFFSET_MM 34.0f

/* ---- 探索の直進 ---- */

/* 探索の速さ [mm/s]。KOGUMA MK3 の吸引なしの探索（Move.c の Robot_Maze_Sula_Action）と同じ 500mm/s。
 * 1 区画 180mm を 0.36 秒（ToraNeko はハーフの 90mm を 300mm/s で 0.3 秒） */
#define SEARCH_SPEED_MM_S  500.0f
/* 探索の加速度 [mm/s²]。止まったところから 41.7mm で 500mm/s になり、区画の半分 90mm で十分に止まれる
 * （MK3 は 5000mm/s²。実機の前なので控えめにした） */
#define SEARCH_ACCEL_MM_S2 3000.0f

/* 吸引探索(モード0 No.7・8。MK4 で足した。KOGUMA MK3 の SEARCH_SUCTION と同じ考え: 吸いながら 1000mm/s で探索する)。
 * スラロームの形は 500mm/s と同じにする(角速度を 2 倍、角加速度を 4 倍。ctrl/run.c の run_set_search_speed())。
 * 横向きの加速度は 500mm/s の 4 倍(約 17400mm/s² ≒ 1.8G)になるので、吸わないと滑る。値は仮(実機で合わせる) */
#define SUCTION_SEARCH_SPEED_MM_S 1000.0f
#define SUCTION_SEARCH_ACCEL_MM_S2 6000.0f
#define SUCTION_SEARCH_VOLTAGE_V 5.0f   /* 吸引の電圧 [V](仮。MK4 のファンで吸引の力を測って決める) */

/* ---- 探索の時間の上限（モード0 のどの No. も。sys/explore.c の先頭のコメントの「時間で帰る」） ----
 * 探索を始めてからこれだけたったら、ゴールに着いていなくても、未知壁探索・全面探索の途中でも、スタートだけを目的地にして帰ってくる。
 * 帰り道のあいだは時間を見ない（必ずスタートまで戻る）ので、帰り道にかかる時間を残して決める。
 * 3 分は ToraNeko の 16×16 の迷路と同じ（2026-12-24 に作者が決めた）。0 にすると、時間では帰らない。
 * 全面探索の、動く回数の上限（400 回）は、ToraNeko と同じく、これを入れたときになくした */
#define EXPLORE_TIME_LIMIT_MS 180000

/* ---- 既知区間加速（探索 No.4・6。見たことのある区画がまっすぐ 2 区画以上続くところ）（仮） ---- */

#define KNOWN_MAX_SPEED_MM_S 1000.0f  /* 最高速 [mm/s] */
#define KNOWN_ACCEL_MM_S2    3000.0f  /* 加速度 [mm/s²]（500 → 1000mm/s に 125mm。上げて戻すのに 250mm なので、2 区画（360mm）あれば上げて戻せる） */

/* ---- 探索のスラローム（小回り 90°） ---- */

#define SLALOM_ANGLE_DEG    90.0f    /* 曲がる角度 [deg] */
/* 最高の角速度と角加速度。ToraNeko（ハーフ、300mm/s、600deg/s、8000deg/s²）と同じ形を、区画の大きさ 2 倍に広げ、
 * 500mm/s で曲がるようにした値（形を 2 倍にすると角速度は 1/2、角加速度は 1/4。速さを k 倍にすると角速度は k 倍、角加速度は k² 倍。
 * 600 × 1/2 × 5/3 = 500deg/s、8000 × 1/4 ×（5/3）² ≒ 5556 → 5500deg/s²）。
 * 横向きの加速度はいちばん大きいとき 500mm/s × 500deg/s ≒ 4360mm/s²（吸引なし。MK3 は 500mm/s・最高 700deg/s で約 6100mm/s²） */
#define SLALOM_OMEGA_DEG_S  500.0f   /* 最高の角速度 [deg/s] */
#define SLALOM_ALPHA_DEG_S2 5500.0f  /* 角加速度 [deg/s²] */
/* 前距離・後距離 [mm]（曲がる前・後の直進）。500mm/s、500deg/s、5500deg/s² なら、曲がるあいだに
 * 前へ 81.3mm、横へ 81.1mm 進むので、区画の半分 90mm から引いた値（PC で ctrl/trajectory.c を回して計算。test/test_trajectory.c の [6]）。
 * 実機で合わせる（ToraNeko は 2026-10-24 に実機で、計算の値のまま左の区画のまん中で止まった） */
#define SLALOM_PRE_MM  8.7f
#define SLALOM_POST_MM 8.9f

/* ---- 最短走行（モード1）の直進。曲がるところは探索と同じスラローム（500mm/s） ---- */

/* No.1：探索と同じ速さ（道を確かめる） */
#define SHORTEST1_MAX_SPEED_MM_S 500.0f   /* 直進の最高速 [mm/s] */
#define SHORTEST1_ACCEL_MM_S2    3000.0f  /* 直進の加速度 [mm/s²] */
/* No.2（ToraNeko は 600mm/s・2000mm/s²。クラシックは直進が長いので上げた。吸引なし） */
#define SHORTEST2_MAX_SPEED_MM_S 1000.0f
#define SHORTEST2_ACCEL_MM_S2    3000.0f
/* No.3（ToraNeko は 1000mm/s・3000mm/s²。吸引なしなので、加速度は下の「グリップの上限」で抑えられる） */
#define SHORTEST3_MAX_SPEED_MM_S 1500.0f
#define SHORTEST3_ACCEL_MM_S2    3000.0f

/* ---- 最短走行（モード1）No.4〜12：大回り・斜めのターンで曲がる。吸引して走る ----
 * 2026-12-24 に、ToraNeko（ハーフ）の速さのままだったのを、クラシックの速さに作り直した（作者: KOGUMA MK3 はターンが最低 2.0m/s だった。
 * MK3 はターン 2000・2400mm/s、直線 6000mm/s、加速度 20000〜25000mm/s²。docs/spec.md）。
 * ターンの速さは No. ごとの組で決まる（config/turn_params.h の「■ ターンの組」。どの No. がどの組かは sys/shortest.c の turn_set_of()）。
 *
 *   No.  ターンの組      直進・斜めの最高速   加速度    使い方
 *   4    組 1（1.0m/s）   2000・1500mm/s      10000   新しい機体で初めに 1 回走る、遅い確認用
 *   5    組 2（2.0m/s）   3000・2200mm/s      20000   壁切れ・滑りの値を決める(推定の本番)
 *   6    組 2（2.0m/s）   4000・2500mm/s      20000   No.5 の直進を速くしたもの
 *   7    組 3（2.4m/s）   3500・2600mm/s      20000   No.5 で決めた値が、速くしても合うかを確かめる
 *   8    組 3（2.4m/s）   4500・2800mm/s      25000   No.7 の直進を速くしたもの
 *   9    組 4（2.8m/s）   4000・3000mm/s      25000   吸引 500g ほしい
 *   10   組 4（2.8m/s）   5000・3200mm/s      25000   No.9 の直進を速くしたもの
 *   11   組 5（3.2m/s）   4500・3400mm/s      30000   吸引 700g ほしい
 *   12   組 5（3.2m/s）   5000・3400mm/s      30000   No.11 の直進を速くしたもの
 *
 * 順番: No.4 で道・向き・壁の読みを確かめる → No.5 で壁切れと滑りの値を決める → No.7 で確かめる → 直進・ターンを速くしていく。
 * まだ PC のシミュレーションで確かめただけ（実機では走らせていない）。迷路 20 個・ジャイロの倍率のずれ 0・±0.1% で、No.4〜11 は全部
 * 走りきり、No.12 は 60 本のうち 1 本ぶつかった。倍率が 0.5% ずれると、どの No. でも 20 個のうち 3〜5 個でぶつかる
 * （先に BRINGUP.md の 7 章で倍率を合わせる）。このシミュレーションではタイヤは滑らない。必要な吸引の力は、滑りの計算（test/sim_control.c の滑るモデル、
 * μ 1.52）での目安。斜めの直進は柱が近いので縦横より遅くし、そのターンの速さより速くする */

/* No.4：ターンは組 1（1.0m/s）。新しい機体で初めに 1 回走る、遅い確認用 */
#define SHORTEST4_MAX_SPEED_MM_S      2000.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST4_ACCEL_MM_S2         10000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST4_DIAG_MAX_SPEED_MM_S 1500.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST4_DIAG_ACCEL_MM_S2    10000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.5：ターンは組 2（2.0m/s）。壁切れ・滑りの値を決める(推定の本番) */
#define SHORTEST5_MAX_SPEED_MM_S      3000.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST5_ACCEL_MM_S2         20000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST5_DIAG_MAX_SPEED_MM_S 2200.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST5_DIAG_ACCEL_MM_S2    20000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.6：ターンは組 2（2.0m/s）。No.5 の直進を速くしたもの */
#define SHORTEST6_MAX_SPEED_MM_S      4000.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST6_ACCEL_MM_S2         20000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST6_DIAG_MAX_SPEED_MM_S 2500.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST6_DIAG_ACCEL_MM_S2    20000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.7：ターンは組 3（2.4m/s）。No.5 で決めた値が、速くしても合うかを確かめる */
#define SHORTEST7_MAX_SPEED_MM_S      3500.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST7_ACCEL_MM_S2         20000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST7_DIAG_MAX_SPEED_MM_S 2600.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST7_DIAG_ACCEL_MM_S2    20000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.8：ターンは組 3（2.4m/s）。No.7 の直進を速くしたもの */
#define SHORTEST8_MAX_SPEED_MM_S      4500.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST8_ACCEL_MM_S2         25000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST8_DIAG_MAX_SPEED_MM_S 2800.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST8_DIAG_ACCEL_MM_S2    25000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.9：ターンは組 4（2.8m/s）。吸引 500g ほしい */
#define SHORTEST9_MAX_SPEED_MM_S      4000.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST9_ACCEL_MM_S2         25000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST9_DIAG_MAX_SPEED_MM_S 3000.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST9_DIAG_ACCEL_MM_S2    25000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.10：ターンは組 4（2.8m/s）。No.9 の直進を速くしたもの */
#define SHORTEST10_MAX_SPEED_MM_S      5000.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST10_ACCEL_MM_S2         25000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST10_DIAG_MAX_SPEED_MM_S 3200.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST10_DIAG_ACCEL_MM_S2    25000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.11：ターンは組 5（3.2m/s）。吸引 700g ほしい */
#define SHORTEST11_MAX_SPEED_MM_S      4500.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST11_ACCEL_MM_S2         30000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST11_DIAG_MAX_SPEED_MM_S 3400.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST11_DIAG_ACCEL_MM_S2    30000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.12：ターンは組 5（3.2m/s）。No.11 の直進を速くしたもの */
#define SHORTEST12_MAX_SPEED_MM_S      5000.0f  /* 縦横の直進の最高速 [mm/s] */
#define SHORTEST12_ACCEL_MM_S2         30000.0f  /* 縦横の直進の加速度 [mm/s²] */
#define SHORTEST12_DIAG_MAX_SPEED_MM_S 3400.0f  /* 斜めの直進の最高速 [mm/s] */
#define SHORTEST12_DIAG_ACCEL_MM_S2    30000.0f  /* 斜めの直進の加速度 [mm/s²] */

/* No.4〜12 の吸引の電圧 [V]（No.1〜3 は吸引しない）。どれも同じ電圧にそろえる（2026-12-24）。
 * 吸う強さで滑り方が変わり、壁切れ・ターンで決めた値が合わなくなるため。変えるときは SUCTION_VOLTAGE_V を変えれば、
 * 最短走行・壁切れテスト・ターンの調整が全部いっしょに変わる（変えたら、滑りの係数を決め直す） */
#define SHORTEST4_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST5_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST6_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST7_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST8_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST9_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST10_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST11_SUCTION_V SUCTION_VOLTAGE_V
#define SHORTEST12_SUCTION_V SUCTION_VOLTAGE_V

/* ゴールにターンで入って終わるときに止まる加速度 [mm/s²] と、止まるまでの距離の上限 [mm]。
 * ゴールの区画のまん中から次の区画の境目までは 90mm なので、80mm 以内で止まる。6000mm/s² で 80mm なら 980mm/s から止まれる
 * （ToraNeko はハーフで 45mm・40mm）。
 * 2026-11-10 から、最短走行はゴールに入ってからもう 1 区画進んで止まる（sys/shortest.c の「■ ゴールで止まるところ」）ので、
 * これを使うのは、もう 1 区画進めないとき（ふつうは起きない）だけ */
#define SHORTEST_STOP_ACCEL_MM_S2  6000.0f
#define SHORTEST_STOP_DISTANCE_MM  80.0f

/* ターンが直進をはさまずに続くとき、前のターンの後距離で、次のターンの速さに近づけるように加速・減速する
 * （sys/shortest.c の先頭のコメントの 3。ToraNeko の 2026-12-20 の変更から。2026-12-25）。
 * MK4 では、同じ組のターンは全部同じ速さなので、効くのは「スタートの区画ですぐ曲がり、そのままターンが続く」ときだけ。
 * スタートから 34mm しか進まずに曲がるので、1 つ目のターンは 1100〜1400mm/s になり、前はその速さのまま続くターンを全部曲がっていた。
 * 後距離で使う加速度は、その No. の直進の加速度（斜めの向きで終わるターンなら、斜めの直進の加速度）。実機ではまだ確かめていない。
 * 1：する、0：しない（前のとおり） */
#define TURN_POST_SPEED_CHANGE_ENABLE 1
/* 後距離のうち、速さを変える計算に使わない分 [mm]。後距離は、スラロームが終わってから次の動きを始めるまでに進んだ分
 * （0.25ms で、3200mm/s なら 0.8mm）だけ短くなる（ctrl/trajectory.c）。変えきれずに速さが飛ばないように、余らせておく */
#define TURN_POST_SPEED_MARGIN_MM     1.0f

/* ---- 探索の前壁補正（ctrl/run.c。2026-10-28） ----
 * 区画の入口で、その区画に前の壁があるとき、前センサで測った壁までの距離が FRONT_WALL_AT_ENTRY_MM からずれていれば、
 * そのぶん、曲がり始め（スラロームの前距離）と、区画のまん中で止まる位置を直す。
 * 走るうちに前後の位置がずれても、前に壁がある区画で毎回もとに戻る。 */

/* 補正を実際にかけるか（1 かける、0 かけない）。0 でも、かけるはずだった量は測って、モード7 No.1 で出す。
 * ToraNeko では 2026-11-03 に 1 にした：前の表を測って直したあと、探索 1 回で 15 回の平均 +1.6mm（−7.0〜+9.3mm）。
 * 同じ場所では前の走りと似たずれが出たので、読み違いではなく本当の前後のずれと考えた。
 * 有効にして探索すると、作者が見て「だいぶ良くなった」（2026-11-03。測ったずれは平均 +2.0mm、−7.0〜+14.8mm。
 * 同じ 2 区画でいつも +8〜+15mm と大きく出る。その前の壁の読み方がずれているらしい）。
 * うまくいかないとき（次の区画で測ったずれが大きくなるなど）は 0 に戻す */
#define FRONT_CORRECTION_ENABLE 1
/* 区画の入口の辺にいるときの、前の壁までの距離 [mm]（区画の半分 90 + 区画のまん中から壁の面まで 84。ToraNeko は 45 + 42 = 87）。
 * 前のセンサ（タイヤの軸の 20.8mm 前）から壁までは約 153mm と遠いので、前の距離の表（ctrl/wall_dist.c）をこの距離まで測っておく */
#define FRONT_WALL_AT_ENTRY_MM   174.0f
/* 左前と右前の距離がこれ以上違うときは、近いほうだけを使う [mm]（2026-11-03）。
 * 探索のログで、片側に横の壁がないと、その側の前センサだけが 10〜17mm 遠く読んでいた（向きのずれは 2° 以下なので、
 * 斜めを向いたせいではない）。前の表は横の壁がある状態で測っていて、横の壁から返ってくる光の分が足りないと、
 * 遠く読む。近いほうは横の壁の光が足りているので、そちらを使う。違いが小さいときは、これまでどおり 2 つの平均 */
#define FRONT_CORRECTION_SENSOR_GAP_MM 6.0f  /* 仮（ToraNeko の値）。MK4 の前のセンサで実機で合わせる */
#define FRONT_CORRECTION_LIMIT_MM 5.0f  /* 直す量の上限 [mm]（センサの読み違いで大きく直さないように。ToraNeko は 1 回ごとのばらつきが ±5mm ほどあったので、2026-11-03 に 10 → 5。仮。実機で合わせる） */

/* ---- 壁切れ（ctrl/run.c・ctrl/side_edge.c。2026-10-28 に作り、2026-11-04 に柱も使えるように作り直した） ----
 * 探索の 1 区画の直進と、最短走行の縦横の直進で、横のセンサで見つけた壁の終わり・柱の端から区画の境目を求め、
 * 思っていた境目とのずれだけ、今の直進の残りの距離を直す。端の見つけ方と、端から境目までの距離は ctrl/side_edge.c。
 * 前は「壁あり」のしきい値を切ったところで見ていた（左 53.5・右 56.0mm で見つかった。しきい値が左右でちがうので
 * 左右で 3mm ちがった）。柱だけの山は低くしきい値に届かないので、山の半分で見るようにした（ctrl/side_edge.c）。 */
#define WALL_EDGE_ENABLE      1      /* 探索で、直進の残りを直すか（1 直す、0 測るだけ。測った量はモード7 No.1 で出す） */
/* 最短走行で、直進の残りを直すか。2026-11-04 に、測るだけで最短走行 No.4 を 3 回走らせ、ずれが 950〜1170mm/s でも
 * 0〜3mm と小さかった（logs/20261104-150708・150735・215001 の result）ので 1 にした */
#define FAST_WALL_EDGE_ENABLE 1

/* ---- 斜めのターンの前距離・後距離でも、斜めの補正を入れる（ctrl/run.c の fast_turn()。ToraNeko の 2026-12-18 の変更から。2026-12-25） ----
 * 斜めの補正（ctrl/control.c の「斜めの直進」。前のセンサで柱に近づいたら離れるように曲げる）は、斜めの直進だけで入れていた。
 * 斜め出 45°・135°、V90 の前距離と、斜め入り 45°・135°、V90 の後距離も斜めの向きで走るので、そこでも入れる。
 * ターンの調整（モード3。広いところ）では入れない（ターンのずれと混ざるため）。
 * test/sim_maze.c では、これと「斜めの補正を入れているあいだは向きを戻さない」を合わせて、柱との余裕が少し広がった。
 * 実機ではまだ確かめていない */
#define DIAG_CONTROL_IN_TURN_ENABLE 1  /* 1：入れる、0：入れない（斜めの直進だけ） */
#define WALL_EDGE_WINDOW_MM   20.0f  /* いちばん近い境目から、これ以上ずれていたら、読み違いとして使わない [mm]（仮。ToraNeko の値。境目どうしは 180mm 離れている） */

/* ---- 探索の横壁合わせ（sys/explore.c・ctrl/run.c。2026-11-02） ----
 * 走っていて、区画の入口で横の壁が SIDE_TOO_CLOSE_MM より近いとわかったら、その区画のまん中で止まり、
 * 近すぎた側の壁のほうへ 90° 回って前壁合わせをし、元の向きに戻ってから探索を続ける（左右のずれと向きを直す）。 */

/* 横壁合わせをするか（1 する、0 しない）。0 でも、近すぎた回数と、いちばん近かった距離は測って、モード7 No.1 で出す。
 * ToraNeko では 2026-11-03 に 1 にした：横の表（L・R）を測った値にしたあと、探索で毎回 1 回ずつ 30.0〜31.7mm まで近づいていた
 * （ターンのあとに横へずれたところ）。読み違いではなく本当に近かったので、止まって直す */
#define SIDE_ALIGN_ENABLE 1
/* 横の壁がこれより近ければ「近すぎる」[mm]（区画のまん中で 84mm。20mm 寄っている。KOGUMA MK3 の Side_Too_Close_mm と同じ）。
 * 機体の幅は 70mm（半分 35mm）なので、64mm のとき、機体の横と壁のすきまは 29mm。仮。実機で合わせる
 * （ToraNeko はハーフで 32mm（まん中の 42mm から 10mm）） */
#define SIDE_TOO_CLOSE_MM 64.0f

/* ---- 吸引（drv/fan.c。2026-10-28） ---- */

/* 吸引ファンにかける電圧 [V]。最短走行 No.4〜12・壁切れテスト・ターンの調整・加速度テストが使う。
 * 7.4V はファンのモーターの定格で、drv/fan.c のふだんの上限 FAN_LIMIT_V と同じ。
 * 2026-12-24 に作者が 8V をかけて 0.6A、吸引 約 700g（見立て。タイヤなし）だったので、7.4V では約 600g の見込み（docs/spec.md） */
#define SUCTION_VOLTAGE_V 7.4f
#define SUCTION_RAMP_MS   500   /* 0 から SUCTION_VOLTAGE_V まで上げるのにかける時間 [ms]（急に回して電池の電圧が落ちないように） */

/* 吸引の力のテスト（モード6 No.4。2026-11-10）：1.0V から 1V ずつ 7.0V まで、1 段 5 秒ずつ回す。
 * 2026-11-10 に作者が測った（袋を貼り直し、一次スカートも変えたあと）：
 * 1V 10g、2V 50g、3V 80g、4V 110g、5V 130g、6V 150g、7V 170g（はかりの表示が減った分）。
 * 3V から上は 1V で約 20〜30g ずつ、電圧にほぼ比例して増える（電圧の 2 乗ではない。MODES.md のモード6 No.4） */
#define SUCTION_TEST_STEP_V   1.0f  /* 1 段で上げる電圧 [V] */
#define SUCTION_TEST_STEPS    7     /* 段の数（7 段目が 7.0V。LED も 7 個。drv/fan.c の上限 FAN_LIMIT_V は 7.4V） */
#define SUCTION_TEST_HOLD_MS  5000  /* 1 段を回す時間 [ms]（はかりの表示が落ち着いてから読めるように） */

/* ---- グリップの上限（最短走行の直進の加速度。2026-11-11。sys/shortest.c の grip_accel_limit_mm_s2()） ----
 * 吸引すると床に押しつけられて、滑りにくくなる。滑り始める加速度は、だいたい
 *   滑り始める加速度 = 吸引なしで滑り始める加速度 ×（機体の重さ + 吸引の力）÷ 機体の重さ
 * （2026-11-03 の加速度テストで、吸引 55g のとき、この式で約 11000mm/s²、測ると 12000mm/s² から滑り始めた）。
 * 最短走行の直進の加速度（No. ごとの SHORTEST*_ACCEL_MM_S2・*_DIAG_ACCEL_MM_S2）は、これに GRIP_MARGIN をかけた値を超えないようにする。
 * 吸引の力は、その No. の吸引の電圧から、下の表で出す（あいだは直線でつなぐ。7V より上は 7V の値）。
 * 今の値だと、吸引なしで約 11900、7.4V で約 83000mm/s²（どの No. の加速度よりも大きいので、今は抑えられない）。
 * 吸引なしの値は、KOGUMA MK3 の走りから見積もった μ 1.52 以上（docs/spec.md）の、いちばん小さい値（1.52 × 9800）。
 * 吸引の力は仮。7.4V で約 600g の見込みのところを、測るまでは控えめに 400g とし、電圧の 2 乗に比例するとした（2026-12-24）。
 * MK4 でモード4（加速度テスト）とモード6 No.4（吸引の力）を測ってから決め直す */
#define GRIP_NO_SUCTION_SLIP_MM_S2 14900.0f  /* 吸引なしで滑り始める加速度 [mm/s²] */
#define GRIP_MARGIN                0.8f     /* 滑り始める加速度の何割まで使うか */
#define SUCTION_FORCE_1V_G  7.0f   /* 吸引の電圧ごとの吸引の力 [g]（仮。400 ×（電圧 ÷ 7.4）²。上の説明） */
#define SUCTION_FORCE_2V_G  29.0f
#define SUCTION_FORCE_3V_G  66.0f
#define SUCTION_FORCE_4V_G  117.0f
#define SUCTION_FORCE_5V_G  183.0f
#define SUCTION_FORCE_6V_G  263.0f
#define SUCTION_FORCE_7V_G  358.0f

/* ---- その場旋回 ---- */

#define PIVOT_OMEGA_DEG_S  720.0f   /* 最高の角速度 [deg/s]（KOGUMA は 2000。まずゆっくり） */
#define PIVOT_ALPHA_DEG_S2 7200.0f  /* 角加速度 [deg/s²]（KOGUMA は 50000。まずゆっくり） */

/* ---- 前壁合わせ ---- */

/* 前の壁との距離と向きが合うまで続ける（ToraNeko の 2026-12-16・18 の変更から。2026-12-24。それまでは 0.5 秒で必ず終わっていた）。
 * 次の 3 つがそろった状態が ALIGN_STILL_TIME_MS 続いたら終わる（ctrl/run.c の run_front_align()）：
 *   - 前の壁との距離のずれが ALIGN_DONE_DISTANCE_MM 以下
 *   - 向きのずれ（左前と右前の距離の差のずれ）が ALIGN_DONE_ANGLE_MM 以下
 *   - その状態が続き始めてから、前後に ALIGN_STILL_MOVE_MM、向きに ALIGN_STILL_ANGLE_DEG より動いていない（止まっている）
 * はじめの ALIGN_MIN_TIME_MS は終わらない（止まったまま始まるので、すぐ「止まっている」になるため）。
 * ALIGN_TIME_MAX_MS たっても合わなければ、あきらめて終わる（その回数を数えて、モード7 No.1 の結果に出す）。
 * 向きは合っているのに、動いてよい距離の端（config/ctrl_gains.h の ALIGN_FORWARD_LIMIT_MM・ALIGN_BACKWARD_LIMIT_MM）で
 * 止められたまま ALIGN_LIMIT_GIVE_UP_MS たったときも、待っても動けないので、あきらめて終わる。
 * MK4 では、左前と右前のセンサは 60.7mm 離れているので、差 0.5mm は向き 0.5° にあたる */
#define ALIGN_TIME_MAX_MS 1500        /* これだけたっても合わなければ終わる [ms] */
#define ALIGN_MIN_TIME_MS 100         /* これより早くは終わらない [ms] */
#define ALIGN_STILL_TIME_MS 50        /* 合って止まっている状態がこれだけ続いたら終わる [ms] */
#define ALIGN_LIMIT_GIVE_UP_MS 100    /* 動いてよい距離の端で止められたまま、これだけ続いたらあきらめて終わる [ms] */
#define ALIGN_DONE_DISTANCE_MM 0.5f   /* 前の壁との距離のずれが、これ以下なら合っている [mm] */
#define ALIGN_DONE_ANGLE_MM 0.5f      /* 左前と右前の距離の差のずれが、これ以下なら合っている [mm] */
#define ALIGN_STILL_MOVE_MM 0.5f      /* 合っている状態のあいだに、前後にこれより動いていなければ止まっている [mm] */
#define ALIGN_STILL_ANGLE_DEG 0.5f    /* 合っている状態のあいだに、向きがこれより変わっていなければ止まっている [deg] */

/* 前壁合わせの守り（2026-12-25。MK4 で足した）。
 * 前の壁がないのに、遠くの壁の光で「前に壁がある」と読み違えると、合う壁を探して回り続け、U ターンの途中で元の壁の向きまで
 * 90° 戻ってしまった（そのあとの 90° で、横の区画へ入った。test/sim_maze.c を --sensor-scale 1.25 で走らせて見つけた）。
 *   - 前の壁が、目標より ALIGN_WALL_FAR_MM より遠ければ、壁はないとみなして合わせない（まん中で止まっていれば、ずれは数 mm のはず）
 *   - 始めた向きから ALIGN_TURN_LIMIT_DEG より回ったら、おかしいとみなしてやめる（合わなかった回数に数える） */
#define ALIGN_WALL_FAR_MM 40.0f
#define ALIGN_TURN_LIMIT_DEG 15.0f

/* 前壁合わせのあとに、迷路の向きの基準を、合わせた向きへ動かすいちばん大きい角度 [deg]（1 回の前壁合わせで。2026-12-25。MK4 で足した）。
 * 前壁合わせの向きは、左前と右前のセンサの値の差で決まる。目標を測ったあとに、温度などで左前と右前の値が逆の向きに 1% ずつ変わると、
 * 仮の表では約 5° 傾いて「合った」になる。それをそのまま迷路の向きとみなすと、傾いたまま走って壁に当たった
 * （test/sim_maze.c の --front-drift。ジャイロの小さいずれも入れて、20 個の迷路のうち、1% で 3 個、2% で 14 個）。
 * ジャイロで覚えている向きは、前壁合わせと前壁合わせのあいだでは、ふつう 1° も狂わない。そこで、直すのは 1 回に 1° までにする
 * （同じ条件で、当たったのは 1% で 0 個、2% で 2 個になった）。
 * 45 にすると、ToraNeko と同じ（合わせた向きを、そのまま迷路の向きにする） */
#define ALIGN_HEADING_FIX_LIMIT_DEG 1.0f

/* 探索のその場の 90° で、迷路の向きからのずれを直すいちばん大きい角度 [deg]（2026-12-25。ctrl/run.c の pivot()）。
 * 前壁合わせを途中でやめたとき（上の ALIGN_TURN_LIMIT_DEG まで回っている）も直せるように、それより大きくする */
#define PIVOT_HEADING_FIX_LIMIT_DEG 20.0f

/* ---- 止まるとき ---- */

#define STOP_SETTLE_MS 100  /* 区画のまん中で止まってから、制御を続けて待つ時間 [ms]（ぴたりと止めるため） */

/* ---- 探索でスタートに戻ったとき、お尻を後ろの壁に当てる（ctrl/run.c の run_search_back_to_wall()。2026-11-10） ----
 * 区画のまん中で北を向いたあと、速さの制御をしながら、まっすぐ後ろへゆっくり下がり、お尻を後ろの壁に押し当てる。
 * まん中から壁までは 34mm（START_OFFSET_MM）なので、それより BACK_TO_WALL_PRESS_MM だけ多く下がるように頼む。
 * 壁に当たって止まると、頼んだ位置との差（数 mm）の分だけ制御が後ろへ押し続けるので、お尻が壁に沿って、向きもそろう。
 * 2026-11-10 に最初は電圧を直接かけていたが、左右の摩擦の違いで片方のタイヤしか回らなかったので、速さの制御にした */
#define BACK_TO_WALL_SPEED_MM_S 50.0f   /* 下がる速さ [mm/s] */
#define BACK_TO_WALL_ACCEL_MM_S2 1000.0f  /* 速くする・遅くする加速度 [mm/s²] */
#define BACK_TO_WALL_PRESS_MM   3.0f    /* 壁まで（START_OFFSET_MM）より多く下がるように頼む分 [mm]（押し当てる強さ） */
#define BACK_TO_WALL_PRESS_MS   200     /* 下がり終わってから、押し当てたまま待つ時間 [ms] */

#endif /* CONFIG_RUN_PARAMS_H */
