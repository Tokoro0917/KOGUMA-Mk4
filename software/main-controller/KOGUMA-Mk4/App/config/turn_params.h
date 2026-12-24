/*
 * turn_params.h
 * 最短走行のターン（大回り・斜め）の値。ctrl/run.c と sys/turn_test.c（モード3）が使う
 * ToraNeko.Mk3 の App/config/turn_params.h から。クラシック（1 区画 180mm）に直した（2026-11-28）
 *
 * ■ クラシックの速さ（2026-12-24 に作り直した）
 * 2026-11-28 からは ToraNeko（ハーフ）と同じ速さ（600〜1400mm/s）だったが、クラシックでは遅すぎた。KOGUMA MK3 は 2000・2400mm/s で
 * 曲がっていた（作者: 最低 2m だった）ので、2000mm/s から上の組を作り、いちばん遅い 1000mm/s だけを初めの確認用に残した。
 * 角加速度は、どの速さでも同じ形になるように、10000 ×（速さ ÷ 1000）² にする（KOGUMA MK3 の大回り 90°〈2000mm/s、40000deg/s²〉も同じ式）。
 * 最高角速度・前距離・後距離は test/test_turn.c --calc で計算した（前距離・後距離の短いほうは 6mm）。
 * 実機で足す前距離・後距離（*_ADJUST_MM）と大回り 180° の幅に足す分は 0。滑りの分は、tools/tune.py fit で係数を決めて機体に足させる。
 *
 * ターンは「前距離（まっすぐ）→ スラローム（前に進む速さは一定、角速度は台形）→ 後距離（まっすぐ）」。
 * 曲がる角度・始めと終わりの位置は迷路の形で決まる（test/test_turn.c の先頭のコメント）。
 *
 * ■ ターンごとの速さ
 * ターンごとに「そのターンを曲がる速さ」（*_SPEED_MM_S）と角加速度（*_ALPHA_DEG_S2）を決める。今は、どの組も 7 つとも同じ速さ。
 * 曲がると横向きに「速さ × 角速度」の加速度がかかる。形が同じなら、速さの 2 乗で増える：
 *   - ゆるいターン（大回り 90°・斜め入り 45°・斜め出 45°）：1000mm/s で約 6400mm/s²、2000mm/s で約 26000mm/s²、3200mm/s で約 66000mm/s²
 *   - きついターン（大回り 180°・斜め入り 135°・斜め出 135°・V90）：同じく約 11600、約 46000、約 118000mm/s²
 * 滑るターンがあれば、そのターンの *_SPEED_MM_S だけを下げ、角加速度を 10000 ×（速さ ÷ 1000）² にして、--calc をやり直す。
 *
 * ■ 決めた速さより遅く曲がるとき
 * ctrl/run.c の fast_turn() は、決めた速さより遅いときは、最高角速度を k 倍、角加速度を k² 倍にして
 * （k = 速さ ÷ 決めた速さ）、同じ形で曲がる。最短走行（sys/shortest.c）は、ターンごとの速さで曲がる。
 * ただし、上げきれないとき・ターンが続くとき・ゴールで止まるときは、遅く曲がる（sys/shortest.c の先頭のコメント）。
 *
 * ■ 値の決め方
 *   1. ターンごとの速さと角加速度を決める
 *   2. software/main-controller/test で make test_turn && ./test_turn --calc を実行し、出た行を下に貼る
 *      （最高角速度は、前距離・後距離の短いほうが 6mm になるように計算する。ToraNeko はハーフで 3mm）
 *   3. 実機でモード3 の No. ごとに走らせて、ずれる分を、下の「実機で足す前距離・後距離」（*_PRE_ADJUST_MM・
 *      *_POST_ADJUST_MM）に入れる。2 の計算の値はそのままにしておく（test_turn が、計算の値でターンの形を確かめるため）。
 *      前距離を足すと、曲がり始めが前にずれる（止まる位置が、始めの向きに進む）。後距離を足すと、曲がったあとが長くなる
 * MK4 は、まだ合わせていない（足す分は 0）。
 *
 * ■ ターンの組
 * ターンの値は 5 組ある。どの組で曲がるかは、ctrl/run.c の run_fast_set_turn_set() で選ぶ。どの組も、7 つのターンが同じ速さ。
 *   - 組 1（BIG90_… などの名前）  ：1000mm/s。最短走行 No.4（初めの確認用）
 *   - 組 2（T2000_BIG90_… の名前）：2000mm/s。最短走行 No.5・6（壁切れと滑りの値を、この速さで決める）
 *   - 組 3（T2400_…）            ：2400mm/s。最短走行 No.7・8（決めた値を確かめる）
 *   - 組 4（T2800_…）            ：2800mm/s。最短走行 No.9・10
 *   - 組 5（T3200_…）            ：3200mm/s。最短走行 No.11・12
 * モード3（ターンの調整）がどの組を走らせるかは、TURN_TEST_TURN_SET で選ぶ（下）。
 */
#ifndef CONFIG_TURN_PARAMS_H
#define CONFIG_TURN_PARAMS_H

/* 最短走行 No.4 の経路を選ぶとき（maze/dijkstra.c の走る時間の見積もり）に、どのターンも曲がるとする速さ [mm/s]。
 * 組 1 のターンの速さと同じ。ほかの組は、下の T2000_PATH_TURN_SPEED_MM_S など */
#define FAST_TURN_SPEED_MM_S   1000.0f

#define DIAG_STEP_MM 127.28f  /* 斜めの直進の 1 つぶん [mm]（壁の辺のまん中から、となりの辺のまん中まで = 区画の半分 90 × √2。ToraNeko は 45 × √2 = 63.64） */

/* ターンごとの速さ [mm/s] と角加速度 [deg/s²]（先頭のコメント） */
#define BIG90_SPEED_MM_S    1000.0f
#define BIG90_ALPHA_DEG_S2  10000.0f
#define BIG180_SPEED_MM_S   1000.0f
#define BIG180_ALPHA_DEG_S2 10000.0f
#define IN45_SPEED_MM_S     1000.0f
#define IN45_ALPHA_DEG_S2   10000.0f
#define IN135_SPEED_MM_S    1000.0f
#define IN135_ALPHA_DEG_S2  10000.0f
#define OUT45_SPEED_MM_S    1000.0f
#define OUT45_ALPHA_DEG_S2  10000.0f
#define OUT135_SPEED_MM_S   1000.0f
#define OUT135_ALPHA_DEG_S2 10000.0f
#define V90_SPEED_MM_S      1000.0f
#define V90_ALPHA_DEG_S2    10000.0f

/* 実機で足す前距離・後距離 [mm]（先頭のコメントの 3。計算の値に足して走る）。
 * MK4 はまだ実機で合わせていないので 0。モード3 で走らせて合わせる。
 * ToraNeko（ハーフ）では、大回り 180° を除くと、どのターンも前距離・後距離とも +1〜+10mm 足していて、引いたものはなかった
 * （曲がっているあいだにタイヤが少しずつ空回りして、計算より短く進むため。test/test_turn.c --slip の「空回りの式」）。
 * MK4 も、足す向きになる見込み。前距離を足すと、曲がり始めが前にずれる（止まる位置が、始めの向きに進む）。
 * 後距離を足すと、曲がったあとが長くなる。計算の値（下の *_PRE_MM・*_POST_MM）は変えない（test_turn がターンの形を確かめるため） */
#define BIG90_PRE_ADJUST_MM   0.0f
#define BIG90_POST_ADJUST_MM  0.0f
#define BIG180_PRE_ADJUST_MM  0.0f
#define BIG180_POST_ADJUST_MM 0.0f
/* 大回り 180° の左右の幅に足す分 [mm]。大回り 180° は、前距離・後距離では前後しか動かず、左右の幅（ふつうは 1 区画 180mm）は
 * 最高角速度だけで決まる。なので、実機で幅がずれたら、ここに足す分を入れ、test_turn --calc で、
 * 幅が「180mm + この値」になる最高角速度を計算し直して、BIG180_OMEGA_DEG_S に貼る。
 * MK4 はまだ測っていないので 0（ToraNeko は 600mm/s で 8mm 内側を走ったので 8mm 足していた） */
#define BIG180_WIDTH_ADJUST_MM 0.0f
/* 大回り 180° の前距離・後距離 [mm](2026-11-29)。大回り 180° は前後に進まずに戻ってくる形なので、前距離と後距離が同じなら
 * いくつでも終わりの位置は変わらない。ほかのターンと同じ 6mm だと、曲がっているあいだに内側の柱へ 3mm 食い込んでいた
 * (区画のまん中から曲がり始めると、通り道の頂上が柱のすぐ上に来る。test/test_turn.c の「柱とのすきま」、test/sim_maze.c で
 * 片道の探索のあとの最短走行が柱に当たった)。長くすると、曲がる所が前へずれて柱から離れる。
 * ほかのきついターン(斜め入り 135°・斜め出 135°・V90°。約 12mm)と同じくらいのすきまになる長さにした。どの組も同じ。
 * 後距離は、スラロームだけで前へずれる分(1mm 以下)を打ち消すために、これより少し長い(test/test_turn.c の solve_pre_post()) */
#define BIG180_STRAIGHT_MIN_MM 21.0f
/* 斜め出 45° の、前距離・後距離の短いほうの長さ [mm]（ほかのターンと同じ 6mm。test/test_turn.c の TURN_MARGIN_MM）。
 * 短くするほど、最高角速度が下がって大きく回る（旋回半径が大きくなる） */
#define OUT45_STRAIGHT_MIN_MM 6.0f
#define IN45_PRE_ADJUST_MM    0.0f
#define IN45_POST_ADJUST_MM   0.0f
#define IN135_PRE_ADJUST_MM   0.0f
#define IN135_POST_ADJUST_MM  0.0f
#define OUT45_PRE_ADJUST_MM   0.0f
#define OUT45_POST_ADJUST_MM  0.0f
#define OUT135_PRE_ADJUST_MM  0.0f
#define OUT135_POST_ADJUST_MM 0.0f
#define V90_PRE_ADJUST_MM     0.0f
#define V90_POST_ADJUST_MM    0.0f

/* 最高角速度・前距離・後距離（test_turn --calc の出力の、組 1 の行） */
/* 前距離・後距離の短いほう 6.0mm で計算（斜め出 45° は OUT45_STRAIGHT_MIN_MM。test/test_turn.c --calc） */
/* 大回り 90°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 6432mm/s²） */
#define BIG90_OMEGA_DEG_S 368.5f
#define BIG90_PRE_MM 6.0f
#define BIG90_POST_MM 6.3f
/* 大回り 180°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 11362mm/s²） */
#define BIG180_OMEGA_DEG_S 651.0f
#define BIG180_PRE_MM 21.0f
#define BIG180_POST_MM 21.3f
/* 斜め入り 45°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 6257mm/s²） */
#define IN45_OMEGA_DEG_S 358.5f
#define IN45_PRE_MM 6.0f
#define IN45_POST_MM 43.6f
/* 斜め入り 135°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 11402mm/s²） */
#define IN135_OMEGA_DEG_S 653.3f
#define IN135_PRE_MM 21.2f
#define IN135_POST_MM 6.2f
/* 斜め出 45°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 6220mm/s²） */
#define OUT45_OMEGA_DEG_S 356.4f
#define OUT45_PRE_MM 43.0f
#define OUT45_POST_MM 6.1f
/* 斜め出 135°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 11421mm/s²） */
#define OUT135_OMEGA_DEG_S 654.4f
#define OUT135_PRE_MM 6.0f
#define OUT135_POST_MM 21.7f
/* V90°（1000mm/s、角加速度 10000deg/s²。横向きの加速度はいちばん大きいとき 11563mm/s²） */
#define V90_OMEGA_DEG_S 662.5f
#define V90_PRE_MM 6.0f
#define V90_POST_MM 6.3f
/* ===========================================================================
 * 組 2：7 つとも 2000mm/s のターン（2026-12-24。最短走行 No.5・6 が使う）
 * 壁切れと滑りの値を決める(推定の本番)
 * 角加速度は 10000 ×（速さ ÷ 1000）² = 40000deg/s²（組 1 と同じ形）
 * =========================================================================== */

/* ターンごとの速さ [mm/s] と角加速度 [deg/s²] */
#define T2000_BIG90_SPEED_MM_S 2000.0f
#define T2000_BIG90_ALPHA_DEG_S2 40000.0f
#define T2000_BIG180_SPEED_MM_S 2000.0f
#define T2000_BIG180_ALPHA_DEG_S2 40000.0f
#define T2000_IN45_SPEED_MM_S 2000.0f
#define T2000_IN45_ALPHA_DEG_S2 40000.0f
#define T2000_IN135_SPEED_MM_S 2000.0f
#define T2000_IN135_ALPHA_DEG_S2 40000.0f
#define T2000_OUT45_SPEED_MM_S 2000.0f
#define T2000_OUT45_ALPHA_DEG_S2 40000.0f
#define T2000_OUT135_SPEED_MM_S 2000.0f
#define T2000_OUT135_ALPHA_DEG_S2 40000.0f
#define T2000_V90_SPEED_MM_S 2000.0f
#define T2000_V90_ALPHA_DEG_S2 40000.0f

/* 実機で足す前距離・後距離 [mm]。まだ合わせていないので、組 1 と同じ（0）。滑りの分は slip.creep・slip.angle で足す */
#define T2000_BIG90_PRE_ADJUST_MM BIG90_PRE_ADJUST_MM
#define T2000_BIG90_POST_ADJUST_MM BIG90_POST_ADJUST_MM
#define T2000_BIG180_PRE_ADJUST_MM BIG180_PRE_ADJUST_MM
#define T2000_BIG180_POST_ADJUST_MM BIG180_POST_ADJUST_MM
#define T2000_IN45_PRE_ADJUST_MM IN45_PRE_ADJUST_MM
#define T2000_IN45_POST_ADJUST_MM IN45_POST_ADJUST_MM
#define T2000_IN135_PRE_ADJUST_MM IN135_PRE_ADJUST_MM
#define T2000_IN135_POST_ADJUST_MM IN135_POST_ADJUST_MM
#define T2000_OUT45_PRE_ADJUST_MM OUT45_PRE_ADJUST_MM
#define T2000_OUT45_POST_ADJUST_MM OUT45_POST_ADJUST_MM
#define T2000_OUT135_PRE_ADJUST_MM OUT135_PRE_ADJUST_MM
#define T2000_OUT135_POST_ADJUST_MM OUT135_POST_ADJUST_MM
#define T2000_V90_PRE_ADJUST_MM V90_PRE_ADJUST_MM
#define T2000_V90_POST_ADJUST_MM V90_POST_ADJUST_MM
#define T2000_BIG180_WIDTH_ADJUST_MM BIG180_WIDTH_ADJUST_MM  /* 大回り 180° の幅に足す分（組 1 と同じ使い方） */
#define T2000_OUT45_STRAIGHT_MIN_MM OUT45_STRAIGHT_MIN_MM    /* 斜め出 45° の前距離・後距離の短いほう（組 1 と同じ） */

/* 最高角速度・前距離・後距離（test_turn --calc の出力の、組 2 の行） */
/* 前距離・後距離の短いほう 6.0mm で計算（斜め出 45° は OUT45_STRAIGHT_MIN_MM。test/test_turn.c --calc） */
/* 大回り 90°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 25677mm/s²） */
#define T2000_BIG90_OMEGA_DEG_S 735.6f
#define T2000_BIG90_PRE_MM 6.0f
#define T2000_BIG90_POST_MM 6.5f
/* 大回り 180°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 45441mm/s²） */
#define T2000_BIG180_OMEGA_DEG_S 1301.8f
#define T2000_BIG180_PRE_MM 21.0f
#define T2000_BIG180_POST_MM 21.6f
/* 斜め入り 45°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 24892mm/s²） */
#define T2000_IN45_OMEGA_DEG_S 713.1f
#define T2000_IN45_PRE_MM 6.0f
#define T2000_IN45_POST_MM 43.6f
/* 斜め入り 135°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 45508mm/s²） */
#define T2000_IN135_OMEGA_DEG_S 1303.7f
#define T2000_IN135_PRE_MM 21.1f
#define T2000_IN135_POST_MM 6.4f
/* 斜め出 45°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 24682mm/s²） */
#define T2000_OUT45_OMEGA_DEG_S 707.1f
#define T2000_OUT45_PRE_MM 42.9f
#define T2000_OUT45_POST_MM 6.2f
/* 斜め出 135°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 45609mm/s²） */
#define T2000_OUT135_OMEGA_DEG_S 1306.6f
#define T2000_OUT135_PRE_MM 6.0f
#define T2000_OUT135_POST_MM 21.9f
/* V90°（2000mm/s、角加速度 40000deg/s²。横向きの加速度はいちばん大きいとき 45989mm/s²） */
#define T2000_V90_OMEGA_DEG_S 1317.5f
#define T2000_V90_PRE_MM 6.0f
#define T2000_V90_POST_MM 6.4f
/* 最短走行 No.5・6 の経路を選ぶときに、どのターンも曲がるとする速さ [mm/s] */
#define T2000_PATH_TURN_SPEED_MM_S 2000.0f

/* ===========================================================================
 * 組 3：7 つとも 2400mm/s のターン（2026-12-24。最短走行 No.7・8 が使う）
 * 決めた値が、速くしても合うかを確かめる
 * 角加速度は 10000 ×（速さ ÷ 1000）² = 57600deg/s²（組 1 と同じ形）
 * =========================================================================== */

/* ターンごとの速さ [mm/s] と角加速度 [deg/s²] */
#define T2400_BIG90_SPEED_MM_S 2400.0f
#define T2400_BIG90_ALPHA_DEG_S2 57600.0f
#define T2400_BIG180_SPEED_MM_S 2400.0f
#define T2400_BIG180_ALPHA_DEG_S2 57600.0f
#define T2400_IN45_SPEED_MM_S 2400.0f
#define T2400_IN45_ALPHA_DEG_S2 57600.0f
#define T2400_IN135_SPEED_MM_S 2400.0f
#define T2400_IN135_ALPHA_DEG_S2 57600.0f
#define T2400_OUT45_SPEED_MM_S 2400.0f
#define T2400_OUT45_ALPHA_DEG_S2 57600.0f
#define T2400_OUT135_SPEED_MM_S 2400.0f
#define T2400_OUT135_ALPHA_DEG_S2 57600.0f
#define T2400_V90_SPEED_MM_S 2400.0f
#define T2400_V90_ALPHA_DEG_S2 57600.0f

/* 実機で足す前距離・後距離 [mm]。まだ合わせていないので、組 1 と同じ（0）。滑りの分は slip.creep・slip.angle で足す */
#define T2400_BIG90_PRE_ADJUST_MM BIG90_PRE_ADJUST_MM
#define T2400_BIG90_POST_ADJUST_MM BIG90_POST_ADJUST_MM
#define T2400_BIG180_PRE_ADJUST_MM BIG180_PRE_ADJUST_MM
#define T2400_BIG180_POST_ADJUST_MM BIG180_POST_ADJUST_MM
#define T2400_IN45_PRE_ADJUST_MM IN45_PRE_ADJUST_MM
#define T2400_IN45_POST_ADJUST_MM IN45_POST_ADJUST_MM
#define T2400_IN135_PRE_ADJUST_MM IN135_PRE_ADJUST_MM
#define T2400_IN135_POST_ADJUST_MM IN135_POST_ADJUST_MM
#define T2400_OUT45_PRE_ADJUST_MM OUT45_PRE_ADJUST_MM
#define T2400_OUT45_POST_ADJUST_MM OUT45_POST_ADJUST_MM
#define T2400_OUT135_PRE_ADJUST_MM OUT135_PRE_ADJUST_MM
#define T2400_OUT135_POST_ADJUST_MM OUT135_POST_ADJUST_MM
#define T2400_V90_PRE_ADJUST_MM V90_PRE_ADJUST_MM
#define T2400_V90_POST_ADJUST_MM V90_POST_ADJUST_MM
#define T2400_BIG180_WIDTH_ADJUST_MM BIG180_WIDTH_ADJUST_MM  /* 大回り 180° の幅に足す分（組 1 と同じ使い方） */
#define T2400_OUT45_STRAIGHT_MIN_MM OUT45_STRAIGHT_MIN_MM    /* 斜め出 45° の前距離・後距離の短いほう（組 1 と同じ） */

/* 最高角速度・前距離・後距離（test_turn --calc の出力の、組 3 の行） */
/* 前距離・後距離の短いほう 6.0mm で計算（斜め出 45° は OUT45_STRAIGHT_MIN_MM。test/test_turn.c --calc） */
/* 大回り 90°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 36949mm/s²） */
#define T2400_BIG90_OMEGA_DEG_S 882.1f
#define T2400_BIG90_PRE_MM 6.0f
#define T2400_BIG90_POST_MM 6.2f
/* 大回り 180°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 65429mm/s²） */
#define T2400_BIG180_OMEGA_DEG_S 1562.0f
#define T2400_BIG180_PRE_MM 21.0f
#define T2400_BIG180_POST_MM 21.8f
/* 斜め入り 45°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 35768mm/s²） */
#define T2400_IN45_OMEGA_DEG_S 853.9f
#define T2400_IN45_PRE_MM 6.0f
#define T2400_IN45_POST_MM 43.9f
/* 斜め入り 135°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 65345mm/s²） */
#define T2400_IN135_OMEGA_DEG_S 1560.0f
#define T2400_IN135_PRE_MM 20.7f
#define T2400_IN135_POST_MM 6.1f
/* 斜め出 45°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 35513mm/s²） */
#define T2400_OUT45_OMEGA_DEG_S 847.8f
#define T2400_OUT45_PRE_MM 42.9f
#define T2400_OUT45_POST_MM 5.7f
/* 斜め出 135°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 65630mm/s²） */
#define T2400_OUT135_OMEGA_DEG_S 1566.8f
#define T2400_OUT135_PRE_MM 6.0f
#define T2400_OUT135_POST_MM 22.3f
/* V90°（2400mm/s、角加速度 57600deg/s²。横向きの加速度はいちばん大きいとき 66078mm/s²） */
#define T2400_V90_OMEGA_DEG_S 1577.5f
#define T2400_V90_PRE_MM 6.0f
#define T2400_V90_POST_MM 6.4f
/* 最短走行 No.7・8 の経路を選ぶときに、どのターンも曲がるとする速さ [mm/s] */
#define T2400_PATH_TURN_SPEED_MM_S 2400.0f

/* ===========================================================================
 * 組 4：7 つとも 2800mm/s のターン（2026-12-24。最短走行 No.9・10 が使う）
 * 角加速度は 10000 ×（速さ ÷ 1000）² = 78400deg/s²（組 1 と同じ形）
 * =========================================================================== */

/* ターンごとの速さ [mm/s] と角加速度 [deg/s²] */
#define T2800_BIG90_SPEED_MM_S 2800.0f
#define T2800_BIG90_ALPHA_DEG_S2 78400.0f
#define T2800_BIG180_SPEED_MM_S 2800.0f
#define T2800_BIG180_ALPHA_DEG_S2 78400.0f
#define T2800_IN45_SPEED_MM_S 2800.0f
#define T2800_IN45_ALPHA_DEG_S2 78400.0f
#define T2800_IN135_SPEED_MM_S 2800.0f
#define T2800_IN135_ALPHA_DEG_S2 78400.0f
#define T2800_OUT45_SPEED_MM_S 2800.0f
#define T2800_OUT45_ALPHA_DEG_S2 78400.0f
#define T2800_OUT135_SPEED_MM_S 2800.0f
#define T2800_OUT135_ALPHA_DEG_S2 78400.0f
#define T2800_V90_SPEED_MM_S 2800.0f
#define T2800_V90_ALPHA_DEG_S2 78400.0f

/* 実機で足す前距離・後距離 [mm]。まだ合わせていないので、組 1 と同じ（0）。滑りの分は slip.creep・slip.angle で足す */
#define T2800_BIG90_PRE_ADJUST_MM BIG90_PRE_ADJUST_MM
#define T2800_BIG90_POST_ADJUST_MM BIG90_POST_ADJUST_MM
#define T2800_BIG180_PRE_ADJUST_MM BIG180_PRE_ADJUST_MM
#define T2800_BIG180_POST_ADJUST_MM BIG180_POST_ADJUST_MM
#define T2800_IN45_PRE_ADJUST_MM IN45_PRE_ADJUST_MM
#define T2800_IN45_POST_ADJUST_MM IN45_POST_ADJUST_MM
#define T2800_IN135_PRE_ADJUST_MM IN135_PRE_ADJUST_MM
#define T2800_IN135_POST_ADJUST_MM IN135_POST_ADJUST_MM
#define T2800_OUT45_PRE_ADJUST_MM OUT45_PRE_ADJUST_MM
#define T2800_OUT45_POST_ADJUST_MM OUT45_POST_ADJUST_MM
#define T2800_OUT135_PRE_ADJUST_MM OUT135_PRE_ADJUST_MM
#define T2800_OUT135_POST_ADJUST_MM OUT135_POST_ADJUST_MM
#define T2800_V90_PRE_ADJUST_MM V90_PRE_ADJUST_MM
#define T2800_V90_POST_ADJUST_MM V90_POST_ADJUST_MM
#define T2800_BIG180_WIDTH_ADJUST_MM BIG180_WIDTH_ADJUST_MM  /* 大回り 180° の幅に足す分（組 1 と同じ使い方） */
#define T2800_OUT45_STRAIGHT_MIN_MM OUT45_STRAIGHT_MIN_MM    /* 斜め出 45° の前距離・後距離の短いほう（組 1 と同じ） */

/* 最高角速度・前距離・後距離（test_turn --calc の出力の、組 4 の行） */
/* 前距離・後距離の短いほう 6.0mm で計算（斜め出 45° は OUT45_STRAIGHT_MIN_MM。test/test_turn.c --calc） */
/* 大回り 90°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 50257mm/s²） */
#define T2800_BIG90_OMEGA_DEG_S 1028.4f
#define T2800_BIG90_PRE_MM 6.0f
#define T2800_BIG90_POST_MM 6.4f
/* 大回り 180°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 89054mm/s²） */
#define T2800_BIG180_OMEGA_DEG_S 1822.3f
#define T2800_BIG180_PRE_MM 21.0f
#define T2800_BIG180_POST_MM 21.8f
/* 斜め入り 45°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 48581mm/s²） */
#define T2800_IN45_OMEGA_DEG_S 994.1f
#define T2800_IN45_PRE_MM 6.0f
#define T2800_IN45_POST_MM 43.8f
/* 斜め入り 135°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 89006mm/s²） */
#define T2800_IN135_OMEGA_DEG_S 1821.3f
#define T2800_IN135_PRE_MM 21.0f
#define T2800_IN135_POST_MM 5.8f
/* 斜め出 45°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 48464mm/s²） */
#define T2800_OUT45_OMEGA_DEG_S 991.7f
#define T2800_OUT45_PRE_MM 43.2f
#define T2800_OUT45_POST_MM 6.6f
/* 斜め出 135°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 89269mm/s²） */
#define T2800_OUT135_OMEGA_DEG_S 1826.7f
#define T2800_OUT135_PRE_MM 6.0f
#define T2800_OUT135_POST_MM 22.0f
/* V90°（2800mm/s、角加速度 78400deg/s²。横向きの加速度はいちばん大きいとき 89739mm/s²） */
#define T2800_V90_OMEGA_DEG_S 1836.3f
#define T2800_V90_PRE_MM 6.0f
#define T2800_V90_POST_MM 6.4f
/* 最短走行 No.9・10 の経路を選ぶときに、どのターンも曲がるとする速さ [mm/s] */
#define T2800_PATH_TURN_SPEED_MM_S 2800.0f

/* ===========================================================================
 * 組 5：7 つとも 3200mm/s のターン（2026-12-24。最短走行 No.11・12 が使う）
 * 角加速度は 10000 ×（速さ ÷ 1000）² = 102400deg/s²（組 1 と同じ形）
 * =========================================================================== */

/* ターンごとの速さ [mm/s] と角加速度 [deg/s²] */
#define T3200_BIG90_SPEED_MM_S 3200.0f
#define T3200_BIG90_ALPHA_DEG_S2 102400.0f
#define T3200_BIG180_SPEED_MM_S 3200.0f
#define T3200_BIG180_ALPHA_DEG_S2 102400.0f
#define T3200_IN45_SPEED_MM_S 3200.0f
#define T3200_IN45_ALPHA_DEG_S2 102400.0f
#define T3200_IN135_SPEED_MM_S 3200.0f
#define T3200_IN135_ALPHA_DEG_S2 102400.0f
#define T3200_OUT45_SPEED_MM_S 3200.0f
#define T3200_OUT45_ALPHA_DEG_S2 102400.0f
#define T3200_OUT135_SPEED_MM_S 3200.0f
#define T3200_OUT135_ALPHA_DEG_S2 102400.0f
#define T3200_V90_SPEED_MM_S 3200.0f
#define T3200_V90_ALPHA_DEG_S2 102400.0f

/* 実機で足す前距離・後距離 [mm]。まだ合わせていないので、組 1 と同じ（0）。滑りの分は slip.creep・slip.angle で足す */
#define T3200_BIG90_PRE_ADJUST_MM BIG90_PRE_ADJUST_MM
#define T3200_BIG90_POST_ADJUST_MM BIG90_POST_ADJUST_MM
#define T3200_BIG180_PRE_ADJUST_MM BIG180_PRE_ADJUST_MM
#define T3200_BIG180_POST_ADJUST_MM BIG180_POST_ADJUST_MM
#define T3200_IN45_PRE_ADJUST_MM IN45_PRE_ADJUST_MM
#define T3200_IN45_POST_ADJUST_MM IN45_POST_ADJUST_MM
#define T3200_IN135_PRE_ADJUST_MM IN135_PRE_ADJUST_MM
#define T3200_IN135_POST_ADJUST_MM IN135_POST_ADJUST_MM
#define T3200_OUT45_PRE_ADJUST_MM OUT45_PRE_ADJUST_MM
#define T3200_OUT45_POST_ADJUST_MM OUT45_POST_ADJUST_MM
#define T3200_OUT135_PRE_ADJUST_MM OUT135_PRE_ADJUST_MM
#define T3200_OUT135_POST_ADJUST_MM OUT135_POST_ADJUST_MM
#define T3200_V90_PRE_ADJUST_MM V90_PRE_ADJUST_MM
#define T3200_V90_POST_ADJUST_MM V90_POST_ADJUST_MM
#define T3200_BIG180_WIDTH_ADJUST_MM BIG180_WIDTH_ADJUST_MM  /* 大回り 180° の幅に足す分（組 1 と同じ使い方） */
#define T3200_OUT45_STRAIGHT_MIN_MM OUT45_STRAIGHT_MIN_MM    /* 斜め出 45° の前距離・後距離の短いほう（組 1 と同じ） */

/* 最高角速度・前距離・後距離（test_turn --calc の出力の、組 5 の行） */
/* 前距離・後距離の短いほう 6.0mm で計算（斜め出 45° は OUT45_STRAIGHT_MIN_MM。test/test_turn.c --calc） */
/* 大回り 90°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 65591mm/s²） */
#define T3200_BIG90_OMEGA_DEG_S 1174.4f
#define T3200_BIG90_PRE_MM 6.0f
#define T3200_BIG90_POST_MM 6.3f
/* 大回り 180°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 116309mm/s²） */
#define T3200_BIG180_OMEGA_DEG_S 2082.5f
#define T3200_BIG180_PRE_MM 21.0f
#define T3200_BIG180_POST_MM 21.9f
/* 斜め入り 45°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 63318mm/s²） */
#define T3200_IN45_OMEGA_DEG_S 1133.7f
#define T3200_IN45_PRE_MM 6.0f
#define T3200_IN45_POST_MM 43.3f
/* 斜め入り 135°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 115856mm/s²） */
#define T3200_IN135_OMEGA_DEG_S 2074.4f
#define T3200_IN135_PRE_MM 20.5f
#define T3200_IN135_POST_MM 5.3f
/* 斜め出 45°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 62782mm/s²） */
#define T3200_OUT45_OMEGA_DEG_S 1124.1f
#define T3200_OUT45_PRE_MM 42.9f
#define T3200_OUT45_POST_MM 5.6f
/* 斜め出 135°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 116515mm/s²） */
#define T3200_OUT135_OMEGA_DEG_S 2086.2f
#define T3200_OUT135_PRE_MM 6.0f
#define T3200_OUT135_POST_MM 22.5f
/* V90°（3200mm/s、角加速度 102400deg/s²。横向きの加速度はいちばん大きいとき 116951mm/s²） */
#define T3200_V90_OMEGA_DEG_S 2094.0f
#define T3200_V90_PRE_MM 6.0f
#define T3200_V90_POST_MM 6.5f
/* 最短走行 No.11・12 の経路を選ぶときに、どのターンも曲がるとする速さ [mm/s] */
#define T3200_PATH_TURN_SPEED_MM_S 3200.0f

/* モード3（ターンの調整。sys/turn_test.c）で走らせる組（1〜5。初めの値。コマンドの turn.test_set で変えられる）。
 * 壁切れと滑りの値は 2000mm/s で決めるので 2（2026-12-24） */
#define TURN_TEST_TURN_SET 2

/* モード3（ターンの調整）で吸う電圧 [V]。最短走行と同じ電圧にする（config/run_params.h）。
 * 吸う強さで滑り方が変わり、前距離・後距離に足す分も変わるため */
#define TURN_TEST_SUCTION_V SUCTION_VOLTAGE_V

#endif /* CONFIG_TURN_PARAMS_H */
