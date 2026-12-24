/*
 * turn_test.c
 * 最短走行のターン（大回り・斜め）を 1 つずつ走らせて調整する（モード3 No.1〜7。MODES.md）。
 * 斜めの直進だけを走らせて、斜めの補正を調整する（モード3 No.8・9。下の「■ 斜めの直進のテスト」）
 * ToraNeko.Mk3 の App/sys/turn_test.c から。クラシック（1 区画 180mm）に直した（2026-11-28。距離は config/run_params.h・
 * config/turn_params.h から計算するので、直したのはコメントの数だけ）
 *
 * KOGUMA のターン単体テスト（Move.c の Turn1000_Test など）と同じやり方（2026-11-03 に作り直した）：
 *   - ターンは 1 つだけ走る（ほかのターンをつなげない。つなげると、2 つのターンのずれが混ざってしまう）
 *   - 区画のまん中から入るターン（No.1〜4）は、スタート区画に置いて始める（お尻を後ろの壁に付ける。置き方がそろう）
 *   - 斜めから入るターン（No.5〜7）は、機体を斜めに置いて始め、斜め 1 つぶん進んでから曲がる
 * 曲がるのは左だけ（KOGUMA と同じ）。
 *
 * ■ 流れ
 *   1. 吸引を上げて（0.5 秒）、0.5 秒待つ（最短走行は吸引して走るので、ターンも吸引して合わせる。
 *      ToraNeko は吸引なしでは 4000mm/s² で前後に滑っていて、ハーフの 500mm/s のターンの横向きの加速度 3000〜5800mm/s² では滑った）
 *   2. ジャイロのゼロ点を測り直す（約 0.5 秒。吸ったまま測る）
 *   3. そのターンの速さ（config/turn_params.h の *_SPEED_MM_S。組 1〜5 は 1000・2000・2400・2800・3200mm/s。
 *      どの組かは TURN_TEST_TURN_SET、コマンドなら turn.test_set で選ぶ）まで速くしながら、ターンの始まりまで進む
 *        No.1〜4：スタート区画から、次の区画のまん中まで（START_OFFSET_MM + 1 区画 = 34 + 180 = 214mm）
 *        No.5〜7：区画の辺のまん中から、斜めに 1 つぶん（127.3mm）進んで、次の辺のまん中まで
 *   4. 調べるターンを 1 つ走る
 *   5. 止まる：区画のまん中で終わるターンのあとは 1 区画（180mm）、斜めで終わるターンのあとは
 *      斜めの直進 1 つぶん（127.3mm）進みながら止まる
 *   6. 吸引を止める
 *
 * ■ 速い組は、助走・止まるところを 1 つ長くする（2026-12-24）
 * 1 区画・斜め 1 つぶんでは、TURN_TEST_ACCEL_MM_S2 で上げきれない・止まりきれない速さのときは、2 つぶんにする（steps_needed()）：
 *   - 組 4（2800mm/s）：No.5〜7 の助走と、No.3・4・7 の止まるところ（どちらも斜め）が、2 つぶん
 *   - 組 5（3200mm/s）：上に加えて、No.1・2・5・6 の止まるところ（縦横）が、2 区画
 * 助走が 2 つぶんのときは、機体を斜め 1 つぶんうしろ（南西）に置く。止まるところが 2 つぶんのときは、下の「止まる」位置より
 * 1 つ先で止まる（壁を置く区画も 1 つ先になる）。組 1〜3 は、下の「置き方」のまま
 *
 * 走行ログは 1ms ごと（1 秒ぶん）。モード7 No.1 で出す。
 *
 * ■ 置き方と、どこで止まれば合っているか
 * 始めた区画を (0, 0)、北を前、東を x の + とする。単位は区画（区画のまん中が整数）。PC で計算した位置。
 *   No.1〜4：(0, 0) のスタート区画に、北向きに、お尻を後ろの壁に付けて置く
 *     No.1 大回り 90°  ：(0, 1) のまん中から曲がり、(−1, 2) のまん中で西を向く → 1 区画進んで (−2, 2) のまん中で止まる
 *     No.2 大回り 180° ：(0, 1) のまん中から曲がり、(−1, 1) のまん中で南を向く → 1 区画進んで (−1, 0) のまん中で止まる
 *     No.3 斜め入り 45°：(0, 2) の西の辺のまん中で北西を向く → 斜めに 1 つ進んで (−1, 2) の北の辺のまん中で止まる
 *     No.4 斜め入り 135°：(−1, 2) の南の辺のまん中で南西を向く → 斜めに 1 つ進んで (−1, 1) の西の辺のまん中で止まる
 *   No.5〜7：(0, 0) の南の辺のまん中に、タイヤの軸を置き、北東（右斜め前 45°）を向けて置く
 *     斜めに 1 つ進んで (0, 0) の東の辺のまん中で、曲がり始める
 *     No.5 斜め出 45°  ：(1, 1) のまん中で北を向く → 1 区画進んで (1, 2) のまん中で止まる
 *     No.6 斜め出 135° ：(0, 1) のまん中で西を向く → 1 区画進んで (−1, 1) のまん中で止まる
 *     No.7 V90°        ：(0, 1) の東の辺のまん中で北西を向く → 斜めに 1 つ進んで (0, 1) の北の辺のまん中で止まる
 * 通るところに壁や柱があるとぶつかるので、迷路の中ではなく、柱だけ（または何もない）の広いところで走らせる。
 * ただし、区画のまん中で止まるターン（No.1・2・5・6）は、止まる区画の左・右・前にだけ壁を置く（下の「出口のずれを壁センサで測る」）。
 * 止まった位置・向きがずれていたら、そのターンの前距離・後距離（config/turn_params.h）を直す。
 * ターンの調整（No.1〜7）では、斜めの補正（ctrl/control.c）を入れない（補正で曲がると、ターンのずれと混ざるため）。
 *
 * ■ 向き（2026-11-23。作者の依頼で、最短走行と同じにした）
 * 最短走行は、スタートの向きを 0° として「目標の向き」を持ち続け、壁や柱が使えない直進では、向きを迷路の向き
 * （縦横なら 0°・90° …、斜めなら 45°・135° …）に戻す（ctrl/control.c の「目標の向き」「向きを戻す」）。
 * ターンの調整も同じにする：助走の直進では、横の壁・斜めの補正は入れないまま、向きを迷路の向きに戻す
 * （run_fast_start_open_area()）。ターンの前距離・後距離では、最短走行と同じく戻さない。
 * ターンのあとの止まるところ（後距離のあと）は、今までどおり向きを戻さない（run_fast_end_open_area()）。止まったときの
 * 向きで、ターンの向きのずれを見るため（走行ログでは、ターンの終わりの angle と angle_target の差でも見られる）。
 * No.5〜9 は北東を向けて置くので、置いた向きを斜め（北東）として始める。斜めの直進のテスト（No.8・9）はターンがないので、
 * No.8（補正なし）は止まるまで向きを戻す。No.9（補正あり）は、斜めの補正を入れているあいだは向きを戻さない（2026-12-25。
 * ctrl/control.c の should_hold_heading()）。
 *
 * ■ 斜めの直進のテスト（No.8・9。2026-11-04 に足した）
 * 斜めの通り道（階段のような形に壁を並べたもの）で、斜めに DIAG_TEST_STEPS つぶん（6 つ、764mm）走って止まる。
 * 速さは最短走行 No.4 の斜めの直進と同じ 1500mm/s。吸引する（1 と同じ）。
 *   No.8：斜めの補正を入れない。走行ログに前のセンサの値が残るので、まん中を走ったときの値から、しきい値を決める
 *   No.9：斜めの補正を入れる。柱に近づいたら離れるかを見る
 * 置き方は No.5〜7 と同じ（(0, 0) の南の辺のまん中にタイヤの軸を置き、北東を向ける）。通り道は、
 * (0, 0)・(1, 0)・(1, 1)・(2, 1)・(2, 2)・(3, 2)・(3, 3) の 7 区画。通り道が通る辺（(0, 0) の南（置くところ）・
 * (0, 0) の東・(1, 0) の北・(1, 1) の東・(2, 1) の北・(2, 2) の東・(3, 2) の北）には壁を置かず、7 区画のほかの辺には
 * 全部壁を置く。止まるのは (3, 2) の北の辺のまん中。
 * 迷路の外の壁（南の端）にお尻が当たるので、迷路の角ではなく、まん中のあいているところに作る。
 *
 * ■ 出口のずれを壁センサで測る（MK4 で足した。2026-11-30、ユーザーの決定。docs/ble.md の 5 章）
 * 区画のまん中で止まるターン（No.1 大回り 90°、No.2 大回り 180°、No.5 斜め出 45°、No.6 斜め出 135°）は、
 * **止まる区画の左・右・前に壁を置いて**走らせる（上の「置き方」の止まる区画。そこへ入ってくる辺には置かない）。
 * 止まる直前の 1 区画は横の壁の補正を入れない（stop_after_cell()）ので、ずれは直されずに残る。
 * 止まったら 0.2 秒待ってから 0.2 秒、壁センサの距離と、向きのずれ（目標の向き − ジャイロの角度）を平均して、
 * #BEGIN TURN_EXIT 〜 #END TURN_EXIT で出す（print_exit_result()。モード7 No.1 でも出す）:
 *   left_shift_mm       区画のまん中から、左へずれた量 [mm]（左右の壁があれば (右 − 左) ÷ 2、片方だけならその壁から）
 *   front_gap_mm        前の壁までの距離 − 84mm。+ なら手前で止まった（後距離が短い）、− なら行き過ぎた
 *   wall_angle_deg      前の壁に対する向きのずれ [deg]。+ なら左回りにずれた（左前のほうが前の壁から遠い）
 *   imu_angle_error_deg 目標の向き − ジャイロの角度 [deg]（制御が向きに付いていけたか）
 *   wall_L・wall_R・wall_F  壁を見ていたか（1 = 見ていた。0 の向きの値は使えない）
 * 斜めの上で止まるターン（No.3・4・7）は、まわりの壁が斜めなので、壁センサでは測れない（向きのずれだけ出す）。
 */
#include "sys/turn_test.h"

#include <math.h>
#include <stdbool.h>
#include <stdio.h>

#include "config/run_params.h"
#include "config/turn_params.h"
#include "ctrl/control.h"
#include "ctrl/run.h"
#include "ctrl/wall_ctrl.h"
#include "ctrl/wall_dist.h"
#include "drv/fan.h"
#include "drv/timebase.h"
#include "sys/failsafe.h"
#include "sys/log.h"
#include "sys/output.h"
#include "sys/params.h"
#include "sys/suction.h"
#include "sys/ui.h"

#define TURN_TEST_LOG_INTERVAL_MS 1        /* 走行ログの間隔 [ms](4096 行で約 4 秒ぶん) */
#define TURN_TEST_ACCEL_MM_S2     25000.0f /* 速くする・止まるときの加速度 [mm/s²]（2026-12-24 に 8000 から上げた。2000mm/s まで 80mm、
                                              2400mm/s〈組 3〉まで 115mm で、斜め 1 つぶん 127.3mm に収まる） */
#define TURN_TEST_SUCTION_WAIT_MS 500      /* 吸引を上げてから、走り出す前に待つ時間 [ms]（ファンの回り方を落ち着かせる） */
#define DIAG_TEST_STEPS           6        /* 斜めの直進のテスト（No.8・9）で進む、斜めの直進の数（6 つで 764mm） */
#define DIAG_TEST_SPEED_MM_S      SHORTEST4_DIAG_MAX_SPEED_MM_S  /* 同じく、速さ [mm/s]（最短走行 No.4 の斜めと同じ 1500） */
#define EXIT_SETTLE_MS            200      /* 止まってから測り始めるまで待つ時間 [ms]（機体のゆれが収まるのを待つ） */
#define EXIT_MEASURE_COUNT        100      /* 出口のずれを測る回数（EXIT_MEASURE_STEP_MS ごと。0.2 秒） */
#define EXIT_MEASURE_STEP_MS      2
#define FRONT_SPOT_SPACING_MM     78.0f    /* 前の 2 本が前の壁に当たる所の、左右の間隔 [mm]（区画のまん中で約 ±39mm。docs/spec.md の「壁センサ」） */
#define RAD_TO_DEG                (180.0f / 3.14159265f)

/* 最後に測った出口のずれ（先頭のコメントの「出口のずれを壁センサで測る」）。電源を切ると消える */
typedef struct {
  bool valid;               /* 測ったか（フェイルセーフで止まったときは測らない） */
  int number;               /* モード3 の No. */
  int turn_set;             /* 走らせた組 */
  bool on_diag;             /* 斜めの上で止まった（壁センサでは測れない） */
  bool wall_left;           /* 左・右・前の壁を見ていたか */
  bool wall_right;
  bool wall_front;
  float left_mm;            /* 壁までの距離 [mm]（平均） */
  float right_mm;
  float front_left_mm;
  float front_right_mm;
  float imu_angle_error_deg;  /* 目標の向き − ジャイロの角度 [deg]（平均） */
} exit_result_t;

static exit_result_t s_exit = {0};

/* 吸引を上げ、制御とログを始める（まだ動かない）。start_on_diagonal は、北東を向けて置いたか（No.5〜9） */
static void prepare(bool start_on_diagonal)
{
  run_fast_set_turn_set((int)params_get(PARAM_TURN_TEST_SET));  /* 走らせる組(初めは config/turn_params.h の TURN_TEST_TURN_SET。set turn.test_set で変えられる) */
  run_fast_set_diag_correction(false);  /* ターンの調整では、斜めの補正を入れない（先頭のコメント） */
  suction_ramp_up_to(TURN_TEST_SUCTION_V);  /* 0.5 秒かけて吸引を上げる（sys/suction.c。電圧は config/turn_params.h） */
  ui_wait_ms(TURN_TEST_SUCTION_WAIT_MS);
  run_fast_start_open_area(start_on_diagonal);  /* ジャイロのゼロ点を測り直してから、制御を始める（向きは最短走行と同じ。先頭のコメント） */
  log_start(TURN_TEST_LOG_INTERVAL_MS);  /* ターンを細かく見たいので、ログは 1ms ごとにし直す */
}

/* 止まったところから速さ speed_mm_s にする（または、その速さから止まる）のに、長さ step_mm の直進が何個要るか（1 か 2） */
static int steps_needed(float speed_mm_s, float step_mm)
{
  float distance_mm = speed_mm_s * speed_mm_s / (2.0f * TURN_TEST_ACCEL_MM_S2);  /* 速くする・止まるのに要る距離 */
  if (distance_mm > step_mm) {
    return 2;
  }
  return 1;
}

/* No.1〜4：スタート区画から、次の区画のまん中まで進みながら、速さ speed_mm_s にする（214mm あるので、組 5 の 3200mm/s でも足りる）。
 * 迷路の外の広いところで走るので、横の壁に沿う補正は入れない（2026-11-04 に、補正を入れる run_fast_straight から変えた。
 * 止まるときに、横のセンサが何かを見て補正が入り、0.5° 回った）。向きは迷路の向き（北）に戻す（先頭のコメントの「向き」。
 * 2026-11-23 までは、補正のない直進として斜めの直進 run_fast_diag_straight を使っていた） */
static void approach_from_start(float speed_mm_s)
{
  run_fast_open_straight(START_OFFSET_MM + CELL_MM, speed_mm_s, speed_mm_s, TURN_TEST_ACCEL_MM_S2);
}

/* No.5〜7：区画の辺のまん中から、斜めに 1 つぶん（速い組は 2 つぶん）進みながら、速さ speed_mm_s にする */
static void approach_on_diag(float speed_mm_s)
{
  run_fast_diag_straight(steps_needed(speed_mm_s, DIAG_STEP_MM) * DIAG_STEP_MM, speed_mm_s, speed_mm_s, TURN_TEST_ACCEL_MM_S2);
}

/* 区画のまん中から、1 区画（速い組は 2 区画）進みながら止まる（速さ speed_mm_s から）。横の壁に沿う補正は入れない（approach_from_start と同じ）。
 * 向きは戻さない（run_fast_end_open_area() のあとに呼ぶ。先頭のコメントの「向き」） */
static void stop_after_cell(float speed_mm_s)
{
  run_fast_open_stop(steps_needed(speed_mm_s, CELL_MM) * CELL_MM, speed_mm_s, TURN_TEST_ACCEL_MM_S2);
}

/* 斜めの上（壁の辺のまん中）から、斜めの直進 1 つぶん（速い組は 2 つぶん）進みながら止まる（速さ speed_mm_s から） */
static void stop_after_diag(float speed_mm_s)
{
  run_fast_diag_stop(steps_needed(speed_mm_s, DIAG_STEP_MM) * DIAG_STEP_MM, speed_mm_s, TURN_TEST_ACCEL_MM_S2);
}

/* ターン turn を、そのターンの速さで、左に 1 つ走る */
static void run_one_turn(run_fast_turn_t turn)
{
  float speed_mm_s = run_fast_turn_speed_mm_s(turn);
  run_fast_turn(turn, true, speed_mm_s, speed_mm_s, TURN_TEST_ACCEL_MM_S2);  /* 後距離でも速さを変えない */
}

/* 止まったところで、出口のずれを測って s_exit に入れる（先頭のコメントの「出口のずれを壁センサで測る」） */
static void measure_exit(int number, bool on_diag)
{
  ui_wait_ms(EXIT_SETTLE_MS);
  float left_mm = 0.0f;
  float right_mm = 0.0f;
  float front_left_mm = 0.0f;
  float front_right_mm = 0.0f;
  float imu_error_deg = 0.0f;
  for (int i = 0; i < EXIT_MEASURE_COUNT; i++) {
    left_mm = left_mm + wall_ctrl_get_left_mm();
    right_mm = right_mm + wall_ctrl_get_right_mm();
    front_left_mm = front_left_mm + wall_ctrl_get_front_left_mm();
    front_right_mm = front_right_mm + wall_ctrl_get_front_right_mm();
    imu_error_deg = imu_error_deg + control_get_angle_error_deg();
    ui_wait_ms(EXIT_MEASURE_STEP_MS);
  }
  s_exit.valid = true;
  s_exit.number = number;
  s_exit.turn_set = (int)params_get(PARAM_TURN_TEST_SET);
  s_exit.on_diag = on_diag;
  s_exit.wall_left = wall_ctrl_has_wall_left();
  s_exit.wall_right = wall_ctrl_has_wall_right();
  s_exit.wall_front = wall_ctrl_has_wall_front();
  s_exit.left_mm = left_mm / EXIT_MEASURE_COUNT;
  s_exit.right_mm = right_mm / EXIT_MEASURE_COUNT;
  s_exit.front_left_mm = front_left_mm / EXIT_MEASURE_COUNT;
  s_exit.front_right_mm = front_right_mm / EXIT_MEASURE_COUNT;
  s_exit.imu_angle_error_deg = imu_error_deg / EXIT_MEASURE_COUNT;
}

/* 区画のまん中から、左へずれた量 [mm]。左右の壁があれば両方から、片方だけならその壁から。どちらもなければ 0 */
static float exit_left_shift_mm(void)
{
  if (s_exit.wall_left && s_exit.wall_right) {
    return (s_exit.right_mm - s_exit.left_mm) / 2.0f;
  }
  if (s_exit.wall_left) {
    return WALL_DIST_CENTER_MM - s_exit.left_mm;
  }
  if (s_exit.wall_right) {
    return s_exit.right_mm - WALL_DIST_CENTER_MM;
  }
  return 0.0f;
}

/* 前の壁までの距離 − 84mm(+ なら手前で止まった)。前の壁がなければ 0 */
static float exit_front_gap_mm(void)
{
  if (!s_exit.wall_front) {
    return 0.0f;
  }
  return (s_exit.front_left_mm + s_exit.front_right_mm) / 2.0f - WALL_DIST_CENTER_MM;
}

/* 前の壁に対する向きのずれ [deg](+ なら左回りにずれた)。左前と右前の距離の差を、当たる所の間隔で割って角度にする。
 * 前の壁がなければ 0 */
static float exit_wall_angle_deg(void)
{
  if (!s_exit.wall_front) {
    return 0.0f;
  }
  return atan2f(s_exit.front_left_mm - s_exit.front_right_mm, FRONT_SPOT_SPACING_MM) * RAD_TO_DEG;
}

/* bool を 0・1 にする(printf で出すため) */
static int to_01(bool value)
{
  if (value) {
    return 1;
  }
  return 0;
}

/* 最後に測った出口のずれを出す（ターンのあとすぐと、モード7 No.1）。斜めの上で止まったときは、壁の値を 0 にする */
void turn_test_print_last_result(void)
{
  if (!s_exit.valid) {
    return;
  }
  float left_shift_mm = 0.0f;
  float front_gap_mm = 0.0f;
  float wall_angle_deg = 0.0f;
  int wall_left = 0;
  int wall_right = 0;
  int wall_front = 0;
  if (!s_exit.on_diag) {
    left_shift_mm = exit_left_shift_mm();
    front_gap_mm = exit_front_gap_mm();
    wall_angle_deg = exit_wall_angle_deg();
    wall_left = to_01(s_exit.wall_left);
    wall_right = to_01(s_exit.wall_right);
    wall_front = to_01(s_exit.wall_front);
  }
  printf("\r\n#BEGIN TURN_EXIT no=%d set=%d diag=%d\r\n", s_exit.number, s_exit.turn_set, to_01(s_exit.on_diag));
  output_block_start();  /* ここから確かめの数を数える(#END の行の crc・len。docs/ble.md の 4.1) */
  printf("left_shift_mm,front_gap_mm,wall_angle_deg,imu_angle_error_deg,wall_L,wall_R,wall_F,"
         "left_mm,right_mm,front_left_mm,front_right_mm\r\n");
  printf("%.1f,%.1f,%.2f,%.2f,%d,%d,%d,%.1f,%.1f,%.1f,%.1f\r\n",
         left_shift_mm, front_gap_mm, wall_angle_deg, s_exit.imu_angle_error_deg,
         wall_left, wall_right, wall_front,
         s_exit.left_mm, s_exit.right_mm, s_exit.front_left_mm, s_exit.front_right_mm);
  output_block_end("TURN_EXIT");
}

/* 終わったことを LED で知らせる。フェイルセーフで止まったときは、スイッチが押されるまで待って解除する */
static void signal_end(void)
{
  if (failsafe_is_stopped()) {
    ui_wait_failsafe_reset();
    failsafe_clear();
  } else {
    ui_signal_ok();
  }
}

/* No. で、調べるターンを決める（1 大回り 90°、2 大回り 180°、3 斜め入り 45°、4 斜め入り 135°、
 * 5 斜め出 45°、6 斜め出 135°、7 V90°） */
static run_fast_turn_t turn_of_number(int number)
{
  if (number == 1) {
    return RUN_FAST_TURN_BIG90;
  }
  if (number == 2) {
    return RUN_FAST_TURN_BIG180;
  }
  if (number == 3) {
    return RUN_FAST_TURN_IN45;
  }
  if (number == 4) {
    return RUN_FAST_TURN_IN135;
  }
  if (number == 5) {
    return RUN_FAST_TURN_OUT45;
  }
  if (number == 6) {
    return RUN_FAST_TURN_OUT135;
  }
  return RUN_FAST_TURN_V90;
}

/* ターン turn が、斜めの上（壁の辺のまん中）で終わるか（斜め入り 45°・135°、V90°）。
 * そうでなければ、区画のまん中で終わる（大回り、斜め出） */
static bool ends_on_diag(run_fast_turn_t turn)
{
  if (turn == RUN_FAST_TURN_IN45 || turn == RUN_FAST_TURN_IN135 || turn == RUN_FAST_TURN_V90) {
    return true;
  }
  return false;
}

/* No.8・9：斜めの直進のテストを走らせる（先頭のコメントの「■ 斜めの直進のテスト」）。
 * use_correction が true なら斜めの補正を入れる（No.9）、false なら入れない（No.8） */
static void run_diag_test(bool use_correction)
{
  prepare(true);  /* No.5〜7 と同じく、北東を向けて置く */
  run_fast_set_diag_correction(use_correction);
  run_fast_diag_stop(DIAG_TEST_STEPS * DIAG_STEP_MM, DIAG_TEST_SPEED_MM_S, TURN_TEST_ACCEL_MM_S2);
  run_fast_set_diag_correction(true);  /* ふつうの「入れる」に戻す（最短走行のため） */
  run_fast_set_turn_set(1);            /* 組 1 に戻す */
  fan_stop();
  signal_end();
}

/* モード3 No.number のターンを走らせる（流れは先頭のコメント）。No.8・9 は斜めの直進のテスト */
void turn_test_run(int number)
{
  if (number == 8) {
    run_diag_test(false);
    return;
  }
  if (number == 9) {
    run_diag_test(true);
    return;
  }

  run_fast_turn_t turn = turn_of_number(number);
  bool start_on_diagonal = number >= 5;  /* No.5〜7 は北東を向けて置く */
  prepare(start_on_diagonal);
  /* ターンの速さは、prepare() で組を選んだあとに読む（2026-12-24 に直した。前は選ぶ前に読んでいて、
   * 組 1 以外でも、組 1 の速さで助走していた） */
  float speed_mm_s = run_fast_turn_speed_mm_s(turn);

  /* ターンの始まりまで進む（No.1〜4 は区画のまん中から、No.5〜7 は斜めから入る） */
  if (number <= 4) {
    approach_from_start(speed_mm_s);
  } else {
    approach_on_diag(speed_mm_s);
  }

  run_one_turn(turn);
  run_fast_end_open_area();  /* 止まるところでは、今までどおり向きを戻さない（止まったときの向きでターンを見る） */

  /* 止まる */
  bool on_diag = ends_on_diag(turn);
  if (on_diag) {
    stop_after_diag(speed_mm_s);
  } else {
    stop_after_cell(speed_mm_s);
  }

  /* 出口のずれを測って出す（吸ったまま、止まった形で測る。フェイルセーフで止まったときは測らない） */
  s_exit.valid = false;
  if (!failsafe_is_stopped()) {
    measure_exit(number, on_diag);
    turn_test_print_last_result();
  }

  fan_stop();  /* 吸引を止める（フェイルセーフで止まったときは、もう止まっている） */
  run_fast_set_diag_correction(true);  /* ふつうの「入れる」に戻す（最短走行のため） */
  run_fast_set_turn_set(1);            /* 組 1 に戻す */
  signal_end();
}
