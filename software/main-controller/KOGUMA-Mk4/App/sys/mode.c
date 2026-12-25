/*
 * mode.c
 * モードを選んで、走らせる（MODES.md の 2・4）
 * ToraNeko.Mk3 の App/sys/mode.c から(2026-11-28。PC・BLE の run・走り終わりに送る・モード4 No.14・15 を足した)
 *
 * ■ 流れ（mode_run_once() の 1 回ぶん）
 *   1. 左タイヤでモード、右タイヤで No. を選ぶ。スイッチで決定する
 *   2. スタート待ち（前センサに手をかざして離すと、1 秒後に始まる。スイッチで 1 に戻る）。
 *      センサ値の表示（モード5 No.1）と壁までの距離の表示（No.3）は、前センサの値を見たいので、スタート待ちをせずにすぐ始める。
 *      モード7（出力と設定）も、どの No. もスタート待ちをしない（動かないので。ToraNeko の 2026-12-15 の変更から。2026-12-24）
 *   3. 選んだモードを走らせる。終わったら、同じモード・No. のまま 1 に戻る
 *      （最後まで走れたら「うまくいった」、フェイルセーフならスイッチで解除するまで待ち、道がなくなったら「できなかった」を出す）
 *   1 に戻るときは、どの道からでも（スタート待ちで取り消したとき、センサ値の表示を終えたとき、走り終わったとき、
 *   フェイルセーフを解除したとき）「ロード中」（約 1 秒）を出す。このあいだはスイッチを押しても何も起きないので、
 *   続けて押したスイッチが、次の決定にならない（2026-10-22 に決定）
 *
 * ■ 今あるモード（ほかのモードは、中身を作ったときにここに足す。2026-11-10 に、番号の穴をなくし、
 *   似たものを同じモードに集めるように並べ直した。作者が決めた）
 *   モード0 No.1〜4  探索（往復・片道・未知壁探索・未知壁探索＋既知区間加速）
 *   モード0 No.7・8  吸引探索(MK4。吸いながら 1000mm/s。No.7 は往復、No.8 は未知壁探索＋既知区間加速)
 *   モード0 No.5・6  全面探索（ゴールのあと、まだ見ていない壁がある区画を、行き止まりのほかは全部見に行ってからスタートへ戻る。
 *                    No.6 は既知区間加速あり。2026-11-21）
 *   モード1 No.1〜12 最短走行（No.1〜3 は曲がるところが探索と同じ小回りで、直進の速さが No.1 → 3 で速くなる。
 *                    No.4〜12 は大回り・斜めのターンで曲がる。No.6 はターンが 7 つとも 1000mm/s、
 *                    No.7 はゆるいターン 1200mm/s・きついターン 1000mm/s、No.8 はターンは No.7 と同じで直進 2000mm/s、
 *                    No.9 は No.8 の直進で、ゆるいターン 1300mm/s・きついターン 1100mm/s〈吸引 7V〉、
 *                    No.10 は No.9 のターンで直進 2500mm/s、No.11 は No.10 の直進でゆるいターン 1400・きついターン 1200mm/s、
 *                    No.12 は No.11 のターンで直進 3000mm/s）。直進の加速度は、吸引の強さから出した
 *                    グリップの上限で抑える（sys/shortest.c）。
 *                    決定したときに道がなければ、「できなかった」を出して選び直す。
 *                    ゴールで止まったら、入ってきた向きを向いて、止まった位置を覚える
 *   モード2 No.1     スラローム 90°（探索の速さで左に曲がり、左の区画のまん中で止まる）
 *   モード2 No.2     U ターン（行き止まりで止まり、前壁合わせ、180°、戻って止まる）
 *   モード2 No.3     その場 180° 旋回（左に回って止まる。旋回の制御の係数を合わせる）
 *   モード2 No.4     壁合わせだけ（前の壁で位置と向きを直す）
 *   モード3 No.1〜7  最短走行のターンを 1 つずつ（大回り 90°・180°、斜め入り 45°・135°、斜め出 45°・135°、V90°。左だけ。
 *                    助走の直進では、最短走行と同じく向きを迷路の向きに戻す。止まるところは今までどおり）
 *   モード3 No.8・9  斜めの直進のテスト（No.8 は斜めの補正なし、No.9 はあり）
 *   モード4 No.1〜13 加速度テスト（No.1〜5 は吸引なし 2000〜4000mm/s²、No.6〜13 は吸引あり 4000〜21000mm/s²）
 *   モード4 No.14    電流のステップの応答(MK4。タイヤを浮かせる。電流のログを取る。sys/motor_test.c)
 *   モード4 No.15    モーターの同定(MK4。タイヤを浮かせて電圧を段ごとにかけ、電流と速さを出す)
 *   モード5 No.1     センサ値の表示（スイッチを押すと終わる）
 *   モード5 No.2     センサ値の記録（区画のまん中で 1 秒測り、平均をモード7 No.1 で出す）
 *   モード5 No.3     壁までの距離の表示（センサの値と距離 [mm] を出し続ける。スイッチを押すと終わる）
 *   モード5 No.4〜6  壁切れ・柱の見え方テスト
 *   モード6 No.1     直進（ゆっくり 574mm 走って止まる。タイヤの直径と、制御の係数を合わせる）
 *   モード6 No.2     壁に沿って直進（横の壁に沿って走る補正を入れて、4 区画走って止まる）
 *   モード6 No.3     吸引 ON（吸引ファンを回し、スイッチを押すまで吸い続ける）
 *   モード6 No.4     吸引の力（吸引の強さを段ごとに上げて回す。はかりで測る）
 *   モード6 No.5     エンコーダの磁界を見る(MK4: AS5147U の AGC・MAG・ERRFL を 10 秒出す。タイヤは手で回してよい。sys/encoder_check.c。
 *                    2026-12-12 に MT6835 の校正から替えた)
 *   モード6 No.6     長い直進（16 区画 2734mm を、横の壁に沿う補正を入れて走って止まる。タイヤの直径を合わせる。2026-11-21）
 *   モード7 No.1     ログ出力（迷路と走行ログを PC へ出す）
 *   モード7 No.2     倍率合わせ（区画の境目で測って、感度の倍率を Flash に保存する。置いた位置がずれないように、
 *                    スタート待ちをせず、決定してから 2 秒後に測る）
 *   モード7 No.3     壁制御の目標（区画の中心で測って、横の壁に沿う補正の目標を Flash に保存する。No.2 と同じく 2 秒後に測る）
 *   モード7 No.4     前壁合わせの目標（3 方に壁がある区画の中心で測って、前壁合わせの目標を Flash に保存する。同じく 2 秒後に測る。2026-12-24）
 *   モード7 No.5     倍率と 2 つの目標を元に戻す（倍率 1、目標は家の値にして保存する。2026-12-24 に No.4 から移した。番号は ToraNeko と同じ）
 *   モード7 No.14    ゴールの位置を入れる
 *   モード7 No.15    迷路呼び出し（Flash に保存した迷路を RAM に戻す）
 *   （ゴールの位置と迷路呼び出しは、2026-11-11 に作者の案で No.14・15 へ移し、あいたところを詰めた）
 * Flash に書く・読む操作（ゴール、倍率、目標、迷路呼び出し）は、モード7 にまとめる（2026-11-10。作者が決めた）。
 * No.0 と、まだ何もない番号では、スイッチを押しても決定しない（何も起きない）。
 */
#include "sys/mode.h"

#include <stdio.h>

#include "drv/led.h"
#include "config/run_params.h"
#include "ctrl/run.h"
#include "drv/fan.h"
#include "sys/suction.h"
#include "maze/maze_map.h"
#include "sys/adjust.h"
#include "sys/encoder_check.h"
#include "sys/cmd.h"
#include "sys/explore.h"
#include "sys/failsafe.h"
#include "sys/flash.h"
#include "sys/goal.h"
#include "sys/log.h"
#include "sys/motor_test.h"
#include "sys/output.h"
#include "sys/params.h"
#include "sys/sensor_record.h"
#include "sys/venue.h"
#include "sys/shortest.h"
#include "sys/turn_test.h"
#include "sys/edge_test.h"
#include "sys/sensor_view.h"
#include "sys/ui.h"

/* 選んでいるモードと No.（走り終わっても、そのまま残す） */
static int s_mode = 0;
static bool s_from_command = false;  /* 今のモードは、PC・BLE の run で選んだもの(走り終わったら値を戻す) */
static int s_number = 0;

/* 起動時に 1 回呼ぶ。迷路は空にし、ゴールは Flash から読む。モード0 の No.0 から始める */
void mode_init(void)
{
  ui_init();
  maze_map_init();
  goal_init();
  venue_init();  /* Flash に保存した会場ごとの感度の倍率と、2 つの目標を読む */
  s_mode = 0;
  s_number = 0;
}

/* 今選んでいるモード */
int mode_get_mode(void)
{
  return s_mode;
}

/* 今選んでいる No. */
int mode_get_number(void)
{
  return s_number;
}

/* モード mode の No. number に、することがあるか（決定できるか） */
bool mode_has_action(int mode, int number)
{
  if (mode == 0) {
    if (number >= 1 && number <= 8) {
      return true;  /* 探索（No.5・6 は全面探索、No.7・8 は吸引探索） */
    }
    return false;
  }
  if (mode == 1) {
    if (number >= 1 && number <= 12) {
      return true;  /* 最短走行 */
    }
    return false;
  }
  if (mode == 3) {
    if (number >= 1 && number <= 9) {
      return true;  /* 最短走行のターン（No.1〜7）、斜めの直進のテスト（No.8・9） */
    }
    return false;
  }
  if (mode == 2) {
    if (number >= 1 && number <= 4) {
      return true;  /* スラローム 90°、U ターン、その場 180° 旋回、壁合わせだけ */
    }
    return false;
  }
  if (mode == 4) {
    if (number >= 1 && number <= 15) {
      return true;  /* 加速度テスト(No.1〜5 は吸引なし、No.6〜13 は吸引あり)、電流のステップ(No.14)、モーターの同定(No.15) */
    }
    return false;
  }
  if (mode == 5) {
    if (number >= 1 && number <= 6) {
      return true;  /* センサ値の表示・記録、壁までの距離の表示、壁切れ・柱の見え方テスト */
    }
    return false;
  }
  if (mode == 6) {
    if (number >= 1 && number <= 6) {
      return true;  /* 直進、壁に沿って直進、吸引 ON、吸引の力、エンコーダの磁界、長い直進 */
    }
    return false;
  }
  if (mode == 7) {
    if (number >= 1 && number <= 5) {
      return true;  /* ログ出力、倍率合わせ、壁制御の目標、前壁合わせの目標、元に戻す */
    }
    if (number == 14 || number == 15) {
      return true;  /* ゴールの位置、迷路呼び出し */
    }
    return false;
  }
  return false;  /* ほかのモードは、まだ作っていない */
}

/* value に steps を足して、0〜(count - 1) の中で一周させる（count - 1 の次は 0、0 の前は count - 1） */
static int add_and_wrap(int value, int steps, int count)
{
  value = value + steps;
  while (value >= count) {
    value = value - count;
  }
  while (value < 0) {
    value = value + count;
  }
  return value;
}

/* ---------------------------------------------------------------------------
 * モードを選ぶ
 * ------------------------------------------------------------------------- */

/* 左タイヤでモード、右タイヤで No. を選び、スイッチで決定するまで待つ。選んでいるものは LED に出す。
 * することのない番号（No.0 など）では、スイッチを押しても決定しない */
static void select_mode(void)
{
  ui_forget_tire_rotation();
  s_from_command = false;
  while (true) {
    /* PC・BLE の run で頼まれたら、そのモードを選んだことにする(sys/cmd.c。手をかざして離すと始まるのは同じ) */
    if (cmd_take_run_request(&s_mode, &s_number)) {
      s_from_command = true;
      ui_blink_all(1);
      return;
    }
    s_mode = add_and_wrap(s_mode, ui_read_left_steps(), MODE_COUNT);
    s_number = add_and_wrap(s_number, ui_read_right_steps(), NUMBER_COUNT);
    ui_show_mode_number(s_mode, s_number);

    /* ui_switch_pushed() は、押されたかを毎回読む必要がある（チャタリングを取り除くため）ので、&& の左に置く。
     * && は左が false なら右を調べないので、左右を入れ替えると、することのない番号のあいだスイッチを読まなくなる */
    if (ui_switch_pushed() && mode_has_action(s_mode, s_number)) {
      ui_blink_all(1);  /* 決定の合図 */
      return;
    }
    ui_wait_ms(UI_POLL_MS);
  }
}

/* ---------------------------------------------------------------------------
 * モード0：探索
 * ------------------------------------------------------------------------- */

/* 探索走行をする（No.1 往復、No.2 片道、No.3 未知壁探索、No.4 未知壁探索＋既知区間加速、
 * No.5 全面探索、No.6 全面探索＋既知区間加速、No.7 吸引探索 往復、No.8 吸引探索 未知壁探索＋既知区間加速） */
static void run_explore(int number)
{
  explore_type_t type = EXPLORE_ROUND_TRIP;
  if (number == 2) {
    type = EXPLORE_ONE_WAY;
  } else if (number == 3) {
    type = EXPLORE_UNKNOWN_WALLS;
  } else if (number == 4) {
    type = EXPLORE_UNKNOWN_WALLS_KNOWN;
  } else if (number == 5) {
    type = EXPLORE_FULL;
  } else if (number == 6) {
    type = EXPLORE_FULL_KNOWN;
  } else if (number == 7) {
    type = EXPLORE_ROUND_TRIP;           /* 吸引探索 往復 */
  } else if (number == 8) {
    type = EXPLORE_UNKNOWN_WALLS_KNOWN;  /* 吸引探索 未知壁探索 + 既知区間加速 */
  }

  /* 吸引探索(No.7・8。MK4。KOGUMA MK3 の SEARCH_SUCTION と同じ考え): 吸いながら速く探索する */
  bool suction = (number == 7 || number == 8);
  if (suction) {
    suction_ramp_up_to(SUCTION_SEARCH_VOLTAGE_V);
    run_set_search_speed(SUCTION_SEARCH_SPEED_MM_S, SUCTION_SEARCH_ACCEL_MM_S2);
  }
  explore_result_t result = explore_run(type, goal_get_x(), goal_get_y(), GOAL_WIDTH, GOAL_HEIGHT);
  if (suction) {
    fan_stop();
    run_set_search_speed(SEARCH_SPEED_MM_S, SEARCH_ACCEL_MM_S2);
  }

  if (result == EXPLORE_RESULT_DONE) {
    ui_signal_ok();  /* 走り終わった（迷路の保存は explore_run() の中で済んでいる） */
  } else if (result == EXPLORE_RESULT_FAILSAFE) {
    /* 7 個全部を点滅させて、スイッチが押されるまで待ち、フェイルセーフを解除する（「ロード中」は mode_run_once() が出す） */
    ui_wait_failsafe_reset();
    failsafe_clear();
  } else if (result == EXPLORE_RESULT_NO_ROUTE) {
    /* 道がなくなった（行き・帰りのどちらか）か、動きすぎた。迷路は保存しない。
     * RAM の迷路は、読み間違えたかもしれない最後の 5 区画を戻してある（explore.c。2026-12-24 に ToraNeko と同じにした。
     * もっと前の読み間違いで、次も道がなければ、モード7 で保存した迷路を呼び出す） */
    ui_signal_error();
  } else if (result == EXPLORE_RESULT_SAVE_FAILED) {
    ui_signal_error();  /* 走り終わったが、迷路を Flash に保存できなかった。電源を切らなければ、RAM の迷路で最短走行はできる */
  }
}

/* ---------------------------------------------------------------------------
 * モード1：最短走行
 * ------------------------------------------------------------------------- */

/* 最短走行をする（No. で直進の速さを選ぶ） */
static void run_shortest(int number)
{
  shortest_result_t result = shortest_run(number, goal_get_x(), goal_get_y());

  if (result == SHORTEST_RESULT_DONE) {
    ui_signal_ok();  /* ゴールで止まり、入ってきた向きを向いた。スタートへは手で戻す */
  } else if (result == SHORTEST_RESULT_FAILSAFE) {
    /* 7 個全部を点滅させて、スイッチが押されるまで待ち、フェイルセーフを解除する */
    ui_wait_failsafe_reset();
    failsafe_clear();
  } else {
    ui_signal_error();  /* 道がない（決定したときに調べているので、ふつうは起きない） */
  }
}

/* ---------------------------------------------------------------------------
 * モード7：設定
 * ------------------------------------------------------------------------- */

/* ゴールの x か y を 1 つ入れる（0〜value_max）。右タイヤで 1 ずつ変え、スイッチで決める。
 * 値は LED3〜LED7 に 2 進数で出す。value は最初の値 */
static int input_goal_value(int value, int value_max)
{
  ui_forget_tire_rotation();
  while (true) {
    value = add_and_wrap(value, ui_read_right_steps(), value_max + 1);
    ui_show_value(value);

    if (ui_switch_pushed()) {
      return value;
    }
    ui_wait_ms(UI_POLL_MS);
  }
}

/* ゴールの位置（左下の区画の x・y）を入れて、Flash に保存する（MODES.md のモード7 No.14）。
 * 使えない位置（スタートの区画を含む）なら、保存せずに x の入力に戻る */
static void input_goal(void)
{
  bool first_time = true;
  while (true) {
    /* x の入力の合図（1 回の点滅）。最初は、決定の合図（select_mode() の 1 回の点滅）が、そのまま x の入力の合図になるので
     * 点滅させない（スタート待ちをしないので、続けて点滅させると 2 回に見え、y の入力の合図と同じになるため） */
    if (!first_time) {
      ui_blink_all(1);  /* 使えない位置を入れて、x の入力に戻ったとき */
    }
    first_time = false;
    int goal_x = input_goal_value(goal_get_x(), GOAL_X_MAX);
    ui_blink_all(2);  /* y の入力 */
    int goal_y = input_goal_value(goal_get_y(), GOAL_Y_MAX);

    if (!goal_is_valid(goal_x, goal_y)) {
      ui_signal_error();  /* 使えない位置：もう一度、x から入れる */
      continue;
    }
    if (goal_set(goal_x, goal_y)) {
      ui_signal_ok();
    } else {
      ui_signal_error();  /* Flash に保存できなかった（ゴールは変わったが、電源を切ると前のゴールに戻る） */
    }
    return;
  }
}

/* Flash に保存した迷路を RAM に戻す（MODES.md のモード7 No.15 迷路呼び出し） */
static void load_maze(void)
{
  if (flash_load_maze()) {
    ui_signal_ok();
  } else {
    ui_signal_error();  /* 保存した迷路がない */
  }
}

/* 出力と設定（モード7。No.1 ログ出力、No.2 倍率合わせ、No.3 壁制御の目標、No.4 前壁合わせの目標、No.5 元に戻す、
 * No.14 ゴールの位置、No.15 迷路呼び出し）。どれもスタート待ちをせずに、mode_run_once() から呼ぶ */
static void run_setting(int number)
{
  if (number == 1) {
    adjust_print_last_result();  /* 最後に走らせた調整の動きの結果（走ったときはケーブルを挿していないので、ここで出す） */
    sensor_record_print();       /* 最後に測ったセンサ値の記録（モード5 No.2） */
    turn_test_print_last_result();  /* 最後に走らせたターンの出口のずれ（モード3 No.1〜7。sys/turn_test.c） */
    venue_print();               /* 今の会場ごとの感度の倍率と、2 つの目標（モード7 No.2〜4） */
    output_all(goal_get_x(), goal_get_y());
    ui_signal_ok();  /* 出し終わった */
  } else if (number == 2) {
    venue_measure_scale_run();  /* 置いた位置がずれないように、手をかざさない（決定して 2 秒後に測る） */
  } else if (number == 3) {
    venue_measure_reference_run();  /* 同じ */
  } else if (number == 4) {
    venue_measure_front_reference_run();  /* 同じ */
  } else if (number == 5) {
    venue_reset_run();
  } else if (number == 14) {
    input_goal();
  } else if (number == 15) {
    load_maze();
  }
}

/* ---------------------------------------------------------------------------
 * 1 回ぶん
 * ------------------------------------------------------------------------- */

/* 選んだモードを走らせる（スタートしたあと） */
static void run_selected(void)
{
  if (s_mode == 0) {
    run_explore(s_number);
  } else if (s_mode == 1) {
    run_shortest(s_number);
  } else if (s_mode == 2 && s_number == 1) {
    adjust_slalom_90();
  } else if (s_mode == 2 && s_number == 2) {
    adjust_uturn();
  } else if (s_mode == 2 && s_number == 3) {
    adjust_pivot_180();
  } else if (s_mode == 2 && s_number == 4) {
    adjust_front_align();
  } else if (s_mode == 3) {
    turn_test_run(s_number);
  } else if (s_mode == 4 && s_number == 14) {
    motor_test_current_step();
  } else if (s_mode == 4 && s_number == 15) {
    motor_test_identify();
  } else if (s_mode == 4) {
    adjust_accel_test(s_number);
  } else if (s_mode == 5 && s_number == 2) {
    sensor_record_run();
  } else if (s_mode == 5 && s_number >= 4 && s_number <= 6) {
    edge_test_run(s_number);
  } else if (s_mode == 6 && s_number == 1) {
    adjust_straight();
  } else if (s_mode == 6 && s_number == 2) {
    adjust_straight_along_wall();
  } else if (s_mode == 6 && s_number == 3) {
    adjust_suction_on();
  } else if (s_mode == 6 && s_number == 4) {
    adjust_suction_force();
  } else if (s_mode == 6 && s_number == 5) {
    encoder_check_run();
  } else if (s_mode == 6 && s_number == 6) {
    adjust_straight_long();
  }
}

/* 走り終わったら、ログを Flash に残す(電源を切っても、あとで get log・モード7 No.1 で見られる。sys/log.c)。
 * 書いているあいだ(1〜2 秒)は外側の 4 個の LED を点けておく(ToraNeko の迷路の保存と同じ合図) */
static void save_logs(void)
{
  if (!log_is_run_log_new() && !log_is_explore_log_new()) {
    return;  /* この走行では、新しいログを取っていない(前のログは Flash に残っている) */
  }
  led_set(1, true);
  led_set(2, true);
  led_set(6, true);
  led_set(7, true);
  log_save_to_flash();
  ui_all_off();
}

/* 走り終わったときに、PC と BLE でつながっていれば、結果を送る(docs/ble.md の 3 章)。
 * 探索は #EVENT explore_done と迷路と探索の判断とログ、ほかは #EVENT run_done とログ。
 * ログは、この走行で取ったとき(new_log)だけ送る(前の走行のログを、今の走行のものとして送らないため) */
static void send_after_run(bool new_log)
{
  if (!cmd_is_link_up() || params_get(PARAM_LINK_AUTO_SEND) < 0.5f) {
    return;
  }
  if (s_mode == 0) {
    printf("#EVENT explore_done\r\n");
    output_maze(goal_get_x(), goal_get_y());
    log_print_explore();
  } else {
    printf("#EVENT run_done\r\n");
  }
  if (new_log && log_has_data()) {
    log_print();
  }
}

/* モードを選んで、スタートして、走らせる。走り終わったら戻る（起動後、繰り返し呼ぶ）。
 * スタート待ちでスイッチが押されたときは、走らずに戻る（次に呼ばれたときに選び直す）。
 * どの道から戻るときも、最後に「ロード中」を出す */
void mode_run_once(void)
{
  select_mode();

  if (s_mode == 1 && !shortest_has_route(s_number, goal_get_x(), goal_get_y())) {
    ui_signal_error();  /* 最短走行で、スタートからゴールへの道がない。走らずに選び直す */
  } else if (s_mode == 5 && s_number == 1) {
    sensor_view_run();  /* スタート待ちをしない */
  } else if (s_mode == 5 && s_number == 3) {
    sensor_view_distance_run();  /* スタート待ちをしない（前センサの値を見たいので） */
  } else if (s_mode == 7) {
    run_setting(s_number);  /* 出力と設定は、どの No. もスタート待ちをしない（動かないので） */
  } else if (ui_wait_start(s_mode, s_number)) {
    cmd_set_running(true);
    run_selected();
    cmd_set_running(false);
    if (failsafe_is_stopped()) {
      /* 探索・最短走行のほかのモード（テスト・調整）がフェイルセーフで止まったまま戻ってきたとき。
       * 解除しないと、次に走らせたモードがすぐ止まってしまう（探索・最短走行は自分で解除している） */
      ui_wait_failsafe_reset();
      failsafe_clear();
    }
    bool new_log = log_is_run_log_new();  /* save_logs() で「残した」になるので、先に見ておく */
    save_logs();
    send_after_run(new_log);
  }
  if (s_from_command) {
    params_restore();  /* run の 名前=値 は、その 1 回だけ(sys/cmd.c) */
    s_from_command = false;
    cmd_end_run_request();  /* また run を受けられる */
  }

  ui_show_loading();
}
