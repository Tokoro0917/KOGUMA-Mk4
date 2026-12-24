/*
 * wall_dist.c
 * 壁センサの値を、壁までの距離 [mm] に直す（表を引いて、表の点のあいだは直線でつなぐ）
 *
 * KOGUMA の WallDistance.c と同じ考え方。HAL を使わないので、PC のテスト（test/test_wall_dist.c）でも動く。
 * ToraNeko.Mk3 の App/ctrl/wall_dist.c から。クラシック（区画のまん中から壁まで 84mm）に直した（2026-11-28）
 *
 * ■ 距離の決め方（区画のまん中にいるとき、どれも 84mm）
 *   横（左・右）：機体の中心線から、横の壁の表面まで
 *   前（左前・右前）：タイヤの軸から、前の壁の表面まで
 *   区画 180mm から壁の厚さ 12mm を引いて 2 で割ると 84mm（WALL_DIST_CENTER_MM）。
 *
 * ■ MK4 の表は、まだ測っていない（2026-11-28）
 * 下の表は仮。センサの値は ToraNeko で測った値のまま、距離だけを 2 倍にした（区画の大きさが 2 倍なので、
 * 区画のまん中で 84mm、区画の入口で前の壁まで 174mm になるように、形だけ合わせた）。
 * MK4 のセンサ（前は (20.8, ±30.35) から外へ 7°、横は (42, ±16) から反対側へ真横から 27°。docs/spec.md の「壁センサ」）で、
 * 下の「表の作り方」で測り直して、表を書き換える。前の表は、区画の入口（174mm）より遠くまで測っておく。
 * 下の「今の表」は、ToraNeko で測ったときの話（距離はハーフのまま）。
 *
 * ■ 表の作り方（2026-11-29。BRINGUP.md の 10 章の 4）
 *   1. 決めた距離に機体を置き、PC で python tools/mouse.py --port COM5 sensor "R 104mm" と打つ（センサの名前と距離）。
 *      機体に触らずに前センサへ手をかざして離すと、センサ値の記録（モード5 No.2）で 1 秒測り、
 *      1 行目にメモを入れて logs/ に保存する。距離を変えて、くり返す
 *   2. 横（左・右）は、区画のまん中（84mm）をはさむ 78mm と 90mm より外にも点を取る（まん中の前後の傾きで、横の壁の補正の
 *      強さを決めるため）。仮の表と同じ 56・68・80・92・104・116・128mm くらい
 *      家の迷路の決まった所でも測る（メモは edge・center・front）
 *   3. python3 tools/wall_table.py に logs/ の sensor のファイルを全部渡すと（BRINGUP.md の命令）、下の表に貼る行と、新しい表に合わせた横の壁の補正の強さ
 *      （config/ctrl_gains.h の WALL_KP など）、家の値（ctrl/wall_ctrl.h の WALL_HOME_EDGE_*・
 *      WALL_HOME_CENTER_*、ctrl/wall_ctrl.c の FRONT_*_REFERENCE・*_WALL_CONTROL_MIN）が出る
 *   4. 新しい表を書き込んだら、表に使っていない距離で "check R 84mm" のように測り、python3 tools/wall_table.py --check で確かめる
 *   ビューアで測るときは、ToraNeko と同じく「メモ」の欄に「R 104mm」と書いてから、モード5 No.2 で測る(2026-11-29 にビューアに足した)
 *
 * ■ 表の書き方
 *   - 距離の近い順に並べる。センサの値は、距離が遠くなるほど小さくなること（同じ値が続いてもよい）
 *   - 表より近い（値が大きい）ときは表のいちばん近い距離、表より遠い（値が小さい）ときはいちばん遠い距離を返す
 *
 * ■ 今の表（ToraNeko。ここの距離はハーフのもの。表の距離はこれを 2 倍にしてある）
 *   右（R）・左（L）：2026-11-03 に作者が測った値（センサを付け直したあと）。左右に壁がある区画で、機体の横に壁の板（6mm）を
 *     0〜6 枚はさんで反対側へずらし、**板を抜いてから**測った（板が機体にくっついていると、もれた光が跳ね返って値が上がるため）。
 *     22mm（7 枚）は測っていないので、28mm より近いときは 28mm を返す。42mm は 46mm と 40mm のあいだ（右 約 950、左 約 1490）になり、
 *     区画のまん中で測った値（右 863〜961、左 1426〜1495）と合う
 *   左前・右前：2026-11-03 に作者が測った値。お尻を後ろの壁に付けたところ（52mm）から、後ろに板をはさんで近づけた
 *     （46・40・34mm、板は抜いて測る。左右の壁なし）・板 1 枚ずつ遠ざけた（8 点。**左右の壁あり**で測り直した値）。
 *     探索で前の壁を見るときは、たいてい左右にも壁があるので、遠いほうは左右の壁ありの値にした
 *     （左右の壁なしでは 58mm で 2361・2612 と、ありより大きかった。近いほうは 3000 を超えていて、差は小さい）。
 *     42mm は 約 3325・3350 になり、区画のまん中で測った値（3334・3392）と合う。
 *     **遠いほうの距離は +9mm 直した**（2026-11-03）：探索で、区画の入口（87mm）で前の壁を見ると、いつも約 9mm 近く読んでいた
 *     （16 回の平均 −8.8mm。走った距離では増えない）。止めて、ものさしで 87mm（基板の前の端と前の壁のすきま 55mm）に置き、
 *     モード5 No.3 で見ると約 78mm と出た。遠いほうを測ったときの出発点が、思っていたより約 9mm 先だったらしい。
 *     そこで、遠いほうの 8 点の距離を 58〜100mm から 67〜109mm にした。こうすると 52mm の点から
 *     「値は距離の 2 乗に反比例する」で計算した値とも合う（67mm で 左前 1771（測った値 1845）、右前 1890（2106））。
 *     109mm より遠い点は測っていないので、それより小さい値は 109mm を返す
 */
#include "ctrl/wall_dist.h"

/* ---- 左前（FL）の表（ToraNeko で 2026-11-03 に測った。52mm まで左右の壁なし、58mm から左右の壁あり） ---- */
#define FRONT_LEFT_POINT_COUNT 12
static const float FRONT_LEFT_MM[FRONT_LEFT_POINT_COUNT] = {68, 80, 92, 104, 134, 146, 158, 170, 182, 194, 206, 218};  /* 仮（ToraNeko の距離の 2 倍） */
static const int32_t FRONT_LEFT_VALUE[FRONT_LEFT_POINT_COUNT] = {3460, 3367, 3240, 2941, 1845, 1417, 1084, 954, 807, 755, 660, 576};

/* ---- 左（L）の表（ToraNeko で 2026-11-03 に測った） ---- */
#define LEFT_POINT_COUNT 7
static const float LEFT_MM[LEFT_POINT_COUNT] = {56, 68, 80, 92, 104, 116, 128};  /* 仮（ToraNeko の距離の 2 倍） */
static const int32_t LEFT_VALUE[LEFT_POINT_COUNT] = {2560, 2020, 1600, 1270, 1070, 890, 757};

/* ---- 右（R）の表（ToraNeko で 2026-11-03 に測った） ---- */
#define RIGHT_POINT_COUNT 7
static const float RIGHT_MM[RIGHT_POINT_COUNT] = {56, 68, 80, 92, 104, 116, 128};  /* 仮（ToraNeko の距離の 2 倍） */
static const int32_t RIGHT_VALUE[RIGHT_POINT_COUNT] = {1775, 1255, 975, 905, 645, 530, 362};

/* ---- 右前（FR）の表（ToraNeko で 2026-11-03 に測った。52mm まで左右の壁なし、58mm から左右の壁あり） ---- */
#define FRONT_RIGHT_POINT_COUNT 12
static const float FRONT_RIGHT_MM[FRONT_RIGHT_POINT_COUNT] = {68, 80, 92, 104, 134, 146, 158, 170, 182, 194, 206, 218};  /* 仮（ToraNeko の距離の 2 倍） */
static const int32_t FRONT_RIGHT_VALUE[FRONT_RIGHT_POINT_COUNT] = {3490, 3398, 3287, 3138, 2106, 1782, 1533, 1303, 1159, 1130, 1012, 920};

/* センサの値 value を、表（距離 mm_table と値 value_table、point_count 点）で距離 [mm] に直す。
 * 表の i 番目と i+1 番目のあいだに value があれば、その 2 点を直線でつないだところの距離を返す */
static float value_to_mm(int32_t value, const float mm_table[], const int32_t value_table[], int point_count)
{
  int last = point_count - 1;
  if (value >= value_table[0]) {
    return mm_table[0];  /* 表よりも近い */
  }
  if (value <= value_table[last]) {
    return mm_table[last];  /* 表よりも遠い */
  }
  for (int i = 0; i < last; i++) {
    if (value >= value_table[i + 1]) {
      /* value は、i 番目（近いほう）と i+1 番目（遠いほう）のあいだ。
       * ratio は、i+1 番目から i 番目へ、どれだけ近づいたか（0〜1） */
      float value_span = value_table[i] - value_table[i + 1];
      if (value_span <= 0.0f) {
        return mm_table[i];  /* 同じ値が続いている（割り算ができない）ので、近いほうの距離にする */
      }
      float ratio = (value - value_table[i + 1]) / value_span;
      return mm_table[i + 1] + ratio * (mm_table[i] - mm_table[i + 1]);
    }
  }
  return mm_table[last];  /* ここには来ない（表が近い順に並んでいれば、上のどれかで戻る） */
}

/* 左前のセンサの値 → 前の壁までの距離 [mm] */
float wall_dist_front_left_mm(int32_t value)
{
  return value_to_mm(value, FRONT_LEFT_MM, FRONT_LEFT_VALUE, FRONT_LEFT_POINT_COUNT);
}

/* 左のセンサの値 → 左の壁までの距離 [mm] */
float wall_dist_left_mm(int32_t value)
{
  return value_to_mm(value, LEFT_MM, LEFT_VALUE, LEFT_POINT_COUNT);
}

/* 右のセンサの値 → 右の壁までの距離 [mm] */
float wall_dist_right_mm(int32_t value)
{
  return value_to_mm(value, RIGHT_MM, RIGHT_VALUE, RIGHT_POINT_COUNT);
}

/* 右前のセンサの値 → 前の壁までの距離 [mm] */
float wall_dist_front_right_mm(int32_t value)
{
  return value_to_mm(value, FRONT_RIGHT_MM, FRONT_RIGHT_VALUE, FRONT_RIGHT_POINT_COUNT);
}
