/*
 * sim_maze.c
 * 迷路を通しで走るシミュレーション: 探索(行き・帰り)→ 最短走行を、実機と同じコードで、PC の上の迷路と機体のモデルの中で走らせる。
 * MK4 で足したもの(2026-11-29)
 *
 * ■ 何のためか
 * test/sim_control.c は 1 つの動き(直進・ターン)だけを見る。こちらは、探索の手順(sys/explore.c)・走る手順(ctrl/run.c)・
 * 最短走行(sys/shortest.c)・壁センサの読み方(ctrl/wall_ctrl.c・side_edge.c)・制御(ctrl/control.c など)を全部つないで、
 *   - 探索がゴールへ行って帰ってこられるか(壁の読み違いで「道がない」にならないか)
 *   - 壁や柱にぶつからないか(機体の形で調べる)
 *   - 前壁補正・壁の切れ目の補正が、どれくらい効いているか
 *   - 最短走行が、ゴールまで走りきれるか
 * を、基板ができる前に見る。壁センサのしきい値・目標の値は、まだ ToraNeko の値の形だけ直した仮のものなので、
 * それで走れるかも、ここで分かる。
 *
 * ■ 機体のモデル(test/sim_control.c と同じ。値は config/robot_params.h の t24 の機体)
 *   モーター: L × 電流の変わる速さ = duty × 電池 − R × 電流 − Ke × モーターの角速度
 *   前に進む・回る: 有効質量・慣性モーメントで、左右のタイヤの力から(タイヤは滑らない)
 *   迷路の中の位置 (x, y) と向きも進める
 *
 * ■ 壁センサのモデル
 * センサの位置と向き(docs/vehicle.md の「壁センサ」。タイヤの軸の中心を (0, 0)、前を +x、左を +y とする):
 *   左前 FL (20.8, +30.35) から外へ 7°、右前 FR (20.8, −30.35) から外へ 7°
 *   左 L (42, −16) から左前へ 63°(真横から 27°。左右で交差する)、右 R (42, +16) から右前へ 63°
 * 1. センサから光の向きに線を伸ばし、迷路の壁・柱(どちらも厚さ 12mm の四角)のどれに最初に当たるかを求める
 * 2. 当たるまでの長さを、「表を作ったときの距離」に直す(前は タイヤの軸から壁まで = 20.8 + 長さ × cos7°、
 *    横は 機体の中心線から壁まで = 長さ × sin63° − 16)。機体が斜めのときは、本当の距離とずれる(実機と同じ)
 * 3. その距離になる値を、壁までの距離の表(ctrl/wall_dist.c)を逆に引いて求める。表より遠いときは、距離の 2 乗に反比例させる
 * 4. ゆれ(値の 1% + 5)を足す
 * ctrl/wall_dist.c の表は、まだ ToraNeko の値の距離を 2 倍にした仮のものなので、ここでは「表が本当」として走らせる。
 *
 * ■ 時間の進め方
 * 実機では、走る手順(メインの処理)が「動きが終わるまで待つ」あいだも、20kHz・4kHz の割り込みが動き続ける。
 * PC では割り込みがないので、メインの処理が待つときに呼ぶ関数で時間を進める:
 *   - failsafe_is_stopped(): 待ちのループ(ctrl/run.c の wait_until_done など)が毎回呼ぶ。呼ばれるたびに 0.25ms 進める
 *     (割り込みの中の制御から呼ばれたときは進めない)
 *   - timebase_wait_ms()・ui_wait_ms(): その時間だけ進める
 *   - imu_remeasure_offset(): ゼロ点を測る 0.5 秒だけ進める
 * 探索の計算(区画ごとの判断)にかかる時間は 0 になる(実機では数百 µs。その分、少し先へ進んでから次の動きが始まる)。
 *
 * ■ 使い方(test/ で)
 *   make sim_maze && ./sim_maze                           ← mazes/ の迷路を全部走らせて、表を出す(make でも走る)
 *   ./sim_maze mazes/maze16_center2x2.txt --fast 1,4,6     ← 1 つの迷路で、最短走行の No. を選ぶ
 *   ./sim_maze mazes/maze16_center2x2.txt --csv /tmp/run   ← 走った跡を /tmp/run_explore.csv・/tmp/run_fast4.csv … に書く
 *   python3 ../tools/sim_maze_plot.py mazes/maze16_center2x2.txt /tmp/run ../../../docs/img/sim_maze.png   ← 迷路の上に跡を描く
 *   ./sim_maze --no-noise                                   ← センサのゆれをなくす
 *   ./sim_maze --sensor-scale 0.8                           ← 壁センサの値を 0.8 倍にする(表と本当のセンサが合っていないとき)
 *   ./sim_maze --front-drift 0.98 1.02                      ← 前壁合わせの目標を測ったあとに、左前が 0.98 倍・右前が 1.02 倍に変わったことにする
 *   ./sim_maze --side-drift 1.05 0.95                       ← 同じく、左が 1.05 倍・右が 0.95 倍に変わったことにする(横の壁の補正の目標)
 *   ./sim_maze --tire-scale 1.005                           ← 本当のタイヤの直径が、決めた値の 1.005 倍だったことにする
 *   ./sim_maze --battery-v 10.5 --mass-scale 1.1            ← 電池の電圧を 10.5V に、重さと回りにくさを 1.1 倍にする
 *   ./sim_maze --home-reference                             ← 横の壁の補正の目標を、会場で合わせない(家の値のまま)にする
 *   ./sim_maze --gyro-scale 1.01 --gyro-bias-dps 0.14       ← ジャイロの倍率のずれ・かたよりを入れる(初めは どちらもなし)
 *   ./sim_maze --no-heading-reset                           ← 両側の壁で基準の向きをリセットしない(set ctrl.heading_reset 0 と同じ)
 *   ./sim_maze --no-turn-fix                                ← ターンの向きを直さない(set turn.fix_heading 0 と同じ)
 *   ./sim_maze --sensor-noise 0.125                         ← 壁センサのゆれを 0.125 倍にする(初めは 1。実機に近いのは 0.1 くらい)
 *   ./sim_maze --trace                                      ← 探索の区画ごとの判断を全部出す
 *   ./sim_maze --motions                                    ← 最短走行の動き(直進・ターン)と、そのときの本当の位置を出す
 *   ./sim_maze --explore 7                                  ← 探索をモード0 の No.7(吸引探索)で走らせる(初めは No.1 往復)
 *   ./sim_maze --align                                      ← 前壁合わせだけを、ずらした位置・向きから始めて試す(run_align_test()。make でも走る)
 *   ./sim_maze --align --stick 2 --sensor-noise 0.3         ← 静止摩擦を 2 倍、ゆれを 0.3 倍にして試す
 *   python3 ../tools/sim_maze_sweep.py                      ← 迷路をたくさん作り、探索の No.1〜8・最短走行の No.1〜12 を全部走らせる
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config/ctrl_gains.h"
#include "config/robot_params.h"
#include "config/run_params.h"
#include "ctrl/control.h"
#include "ctrl/current_ctrl.h"
#include "ctrl/odometry.h"
#include "ctrl/run.h"
#include "ctrl/trajectory.h"
#include "ctrl/wall_ctrl.h"
#include "ctrl/wall_dist.h"
#include "drv/encoder.h"
#include "sys/log.h"
#include "maze/maze_map.h"
#include "sys/explore.h"
#include "sys/shortest.h"
#include "sys/goal.h"
#include "drv/fan.h"

/* 割り込みを止める・戻す（本物は App/drv/irq.c）。PC では割り込みがないので、何もしない */
void irq_disable(void)
{
}

void irq_enable(void)
{
}

#define PI_VALUE 3.14159265f
#define DEG_TO_RAD (PI_VALUE / 180.0f)
#define SUB_STEPS 10                 /* 50µs を何回に分けてモデルを進めるか */
#define BATTERY_V_DEFAULT 11.5f              /* 電池の電圧 [V] */
#define ADC_MA_PER_COUNT 3.22f       /* 電流の ADC の 1 カウント [mA](drv/current.c) */
#define WALL_HALF_MM 6.0f            /* 壁・柱の厚さの半分 [mm] */
#define RAY_MAX_MM 400.0f            /* センサの光を調べる長さ [mm](これより遠い壁は見えないことにする) */
#define SIM_TIME_LIMIT_S 900.0f      /* 1 回の走行の時間の上限 [s](終わらないときに止める) */
#define FAST_NUMBER_MAX 12           /* 最短走行の No. の数 */

/* 機体の形(ぶつかったかを見る四角)。タイヤの軸の中心から [mm]。
 * 後ろは、スタートでお尻を壁に付けたときにタイヤの軸がスタートの区画のまん中から START_OFFSET_MM 後ろに来る長さ
 * (90 − 34 − 6 = 50mm。1mm 余らせる)。前・横は docs/spec.md の外形(前の滑り板 x ±45、タイヤの外 y ±33.3)からの、だいたいの値 */
#define BODY_FRONT_MM 42.0f
#define BODY_BACK_MM 49.0f
#define BODY_HALF_WIDTH_MM 33.3f

/* ---------------------------------------------------------------------------
 * 設定(コマンドの引数で変えられる)
 * ------------------------------------------------------------------------- */

static bool s_noise = true;               /* センサのゆれを入れるか */
/* 壁センサのゆれの倍率(--sensor-noise)。1 のとき、ゆれの大きさ(標準偏差)は 値の 1% + 5。
 * ToraNeko で止まって測ったゆれは約 2(値 1600 のとき。ToraNeko.Mk3 の software/main-controller/logs/20261024_sensor_center-all-walls.txt)で、1 のときの約 1/10。
 * 走っているときのゆれは、まだ測っていない */
static float s_sensor_noise_scale = 1.0f;
static float s_inductance_h = 0.0001f;    /* インダクタンス [H](test/sim_control.c と同じ仮の値) */
static float s_friction_n = 0.04f;        /* 転がりの摩擦の力 [N](test/sim_control.c と同じ) */
static float s_stick_scale = 0.0f;        /* 0 より大きければ、止まっているときに動き出しにくい摩擦も入れる(--align のとき。step_plant()) */
static int s_explore_number = 1;          /* 探索のモード0 の No.(1〜8。--explore) */
static float s_sensor_scale = 1.0f;
/* 前壁合わせの目標を測ったあとに、左前・右前の値が何倍に変わったか(--front-drift。初めは変わらない) */
static float s_front_left_drift = 1.0f;
static float s_front_right_drift = 1.0f;
/* 壁制御の目標を測ったあとに、左・右の値が何倍に変わったか(--side-drift) */
static float s_left_drift = 1.0f;
static float s_right_drift = 1.0f;
/* 本当のタイヤの直径が、config/robot_params.h の TIRE_DIAMETER_MM の何倍か(--tire-scale)。1.01 なら、機体が思うより 1% 長く進む */
static float s_tire_scale = 1.0f;
/* 電池の電圧 [V](--battery-v) */
static float s_battery_v = BATTERY_V_DEFAULT;
/* 本当の重さと回りにくさが、決めた値の何倍か(--mass-scale) */
static float s_mass_scale = 1.0f;
static float s_gyro_scale = 1.0f;         /* ジャイロの倍率のずれ(--gyro-scale。1.01 なら 1% 多く読む) */
static float s_gyro_bias_dps = 0.0f;      /* ジャイロのかたより [deg/s](--gyro-bias-dps。ゼロ点を測ったあとに残る流れ。
                                           * 実機では吸引していると止まっていても 1 秒に約 0.14° 流れた。ctrl/control.c の先頭のコメント) */
/* 横の壁の補正の目標(ctrl/wall_ctrl.c)を、会場で合わせたときと同じく、区画のまん中での値にするか(初めは する)。
 * --home-reference で、合わせない(家の迷路の値 WALL_HOME_CENTER_LEFT・RIGHT のまま)にする。
 * 家の値は ToraNeko で測ったもので、今の距離の表(ctrl/wall_dist.c。これも仮)では、右の 815 が 96mm にあたり、
 * まん中(84mm)の 952 と合わない。合わせないと、機体は右へ 6mm ずれた所をまん中と思い、傾いたまま走る(2026-11-29) */
static bool s_match_reference = true;       /* 壁センサの値にかける倍率(表と本当のセンサが合っていないとき。--sensor-scale) */
static bool s_trace = false;
static bool s_print_motions = false;      /* 最短走行の動き(直進・ターン)を 1 つずつ出すか(--motions) */              /* 探索の判断を全部出すか(--trace) */
static const char *s_csv_prefix = NULL;   /* 走った跡を書くファイルの名前の始め(NULL なら書かない) */
static FILE *s_csv = NULL;

/* ---------------------------------------------------------------------------
 * 本当の迷路(test/test_maze.c の load_maze_file() と同じ読み方)
 * ------------------------------------------------------------------------- */

static bool s_true_wall[MAZE_SIZE][MAZE_SIZE][4];  /* [x][y][向き] 壁があれば true */
static int s_goal_x;
static int s_goal_y;
static int s_goal_width;
static int s_goal_height;

/* テキストの迷路ファイルを読み込む。読めたら true */
static bool load_maze_file(const char *path)
{
  static char lines[2 * MAZE_SIZE + 1][4 * MAZE_SIZE + 8];
  FILE *file = fopen(path, "r");
  if (file == NULL) {
    printf("ファイルが開けない: %s\n", path);
    return false;
  }
  for (int row = 0; row < 2 * MAZE_SIZE + 1; row++) {
    if (fgets(lines[row], sizeof(lines[row]), file) == NULL) {
      printf("ファイルの行が足りない: %s\n", path);
      fclose(file);
      return false;
    }
  }
  fclose(file);
  int goal_min_x = MAZE_SIZE;
  int goal_min_y = MAZE_SIZE;
  int goal_max_x = -1;
  int goal_max_y = -1;
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      int cell_row = 2 * (MAZE_SIZE - 1 - y) + 1;
      int cell_col = 4 * x + 2;
      s_true_wall[x][y][DIR_NORTH] = (lines[cell_row - 1][cell_col] == '-');
      s_true_wall[x][y][DIR_SOUTH] = (lines[cell_row + 1][cell_col] == '-');
      s_true_wall[x][y][DIR_WEST] = (lines[cell_row][cell_col - 2] == '|');
      s_true_wall[x][y][DIR_EAST] = (lines[cell_row][cell_col + 2] == '|');
      if (lines[cell_row][cell_col] == 'G') {
        if (x < goal_min_x) {
          goal_min_x = x;
        }
        if (y < goal_min_y) {
          goal_min_y = y;
        }
        if (x > goal_max_x) {
          goal_max_x = x;
        }
        if (y > goal_max_y) {
          goal_max_y = y;
        }
      }
    }
  }
  if (goal_max_x < 0) {
    printf("ゴール(G)が見つからない: %s\n", path);
    return false;
  }
  s_goal_x = goal_min_x;
  s_goal_y = goal_min_y;
  s_goal_width = goal_max_x - goal_min_x + 1;
  s_goal_height = goal_max_y - goal_min_y + 1;
  return true;
}

/* ---------------------------------------------------------------------------
 * 迷路の壁・柱の四角
 * 迷路の座標 [mm]: 区画 (0, 0) の左下の柱の中心が (0, 0)。区画 (x, y) は x × 180 〜 (x + 1) × 180
 * ------------------------------------------------------------------------- */

typedef struct {
  float min_x;
  float min_y;
  float max_x;
  float max_y;
} box_t;

#define BOX_MAX 128
static box_t s_boxes[BOX_MAX];  /* 調べる四角(機体のまわりのものだけ) */
static int s_box_count = 0;

/* 四角を 1 つ足す */
static void add_box(float min_x, float min_y, float max_x, float max_y)
{
  if (s_box_count >= BOX_MAX) {
    return;
  }
  s_boxes[s_box_count].min_x = min_x;
  s_boxes[s_box_count].min_y = min_y;
  s_boxes[s_box_count].max_x = max_x;
  s_boxes[s_box_count].max_y = max_y;
  s_box_count = s_box_count + 1;
}

/* 区画 (x, y) の北の壁があるか(迷路の外の区画も調べられるように) */
static bool has_north_wall(int x, int y)
{
  if (x < 0 || x >= MAZE_SIZE) {
    return false;
  }
  if (y == -1) {
    return s_true_wall[x][0][DIR_SOUTH];
  }
  if (y < 0 || y >= MAZE_SIZE) {
    return false;
  }
  return s_true_wall[x][y][DIR_NORTH];
}

/* 区画 (x, y) の東の壁があるか */
static bool has_east_wall(int x, int y)
{
  if (y < 0 || y >= MAZE_SIZE) {
    return false;
  }
  if (x == -1) {
    return s_true_wall[0][y][DIR_WEST];
  }
  if (x < 0 || x >= MAZE_SIZE) {
    return false;
  }
  return s_true_wall[x][y][DIR_EAST];
}

/* 機体のいる区画のまわり(前後左右 2 区画)の、柱と壁の四角を集める */
static void collect_boxes(float robot_x_mm, float robot_y_mm)
{
  s_box_count = 0;
  int center_x = (int)floorf(robot_x_mm / CELL_MM);
  int center_y = (int)floorf(robot_y_mm / CELL_MM);
  for (int x = center_x - 2; x <= center_x + 3; x++) {
    for (int y = center_y - 2; y <= center_y + 3; y++) {
      if (x < 0 || x > MAZE_SIZE || y < 0 || y > MAZE_SIZE) {
        continue;
      }
      /* 柱(格子の点 (x, y)) */
      float post_x = x * CELL_MM;
      float post_y = y * CELL_MM;
      add_box(post_x - WALL_HALF_MM, post_y - WALL_HALF_MM, post_x + WALL_HALF_MM, post_y + WALL_HALF_MM);
      /* 区画 (x, y − 1) の北の壁 = 柱 (x, y) から東へ */
      if (has_north_wall(x, y - 1)) {
        add_box(post_x + WALL_HALF_MM, post_y - WALL_HALF_MM, post_x + CELL_MM - WALL_HALF_MM, post_y + WALL_HALF_MM);
      }
      /* 区画 (x − 1, y) の東の壁 = 柱 (x, y) から北へ */
      if (has_east_wall(x - 1, y)) {
        add_box(post_x - WALL_HALF_MM, post_y + WALL_HALF_MM, post_x + WALL_HALF_MM, post_y + CELL_MM - WALL_HALF_MM);
      }
    }
  }
}

/* 点 (px, py) から向き (dx, dy) に進んだとき、四角 box に当たるまでの長さ。当たらなければ -1 */
static float ray_to_box(float px, float py, float dx, float dy, const box_t *box)
{
  float t_min = 0.0f;
  float t_max = RAY_MAX_MM;
  /* x の向き: 光が x の範囲 [min_x, max_x] の中にいるあいだの t を求めて、[t_min, t_max] を狭める */
  if (fabsf(dx) < 1e-6f) {
    if (px < box->min_x || px > box->max_x) {
      return -1.0f;
    }
  } else {
    float t1 = (box->min_x - px) / dx;
    float t2 = (box->max_x - px) / dx;
    if (t1 > t2) {
      float swap = t1;
      t1 = t2;
      t2 = swap;
    }
    if (t1 > t_min) {
      t_min = t1;
    }
    if (t2 < t_max) {
      t_max = t2;
    }
  }
  if (fabsf(dy) < 1e-6f) {
    if (py < box->min_y || py > box->max_y) {
      return -1.0f;
    }
  } else {
    float t1 = (box->min_y - py) / dy;
    float t2 = (box->max_y - py) / dy;
    if (t1 > t2) {
      float swap = t1;
      t1 = t2;
      t2 = swap;
    }
    if (t1 > t_min) {
      t_min = t1;
    }
    if (t2 < t_max) {
      t_max = t2;
    }
  }
  if (t_min > t_max) {
    return -1.0f;
  }
  return t_min;
}

/* 点 (px, py) から向き (dx, dy) に進んで、いちばん近い壁・柱までの長さ [mm](なければ RAY_MAX_MM) */
static float cast_ray(float px, float py, float dx, float dy)
{
  float nearest = RAY_MAX_MM;
  for (int i = 0; i < s_box_count; i++) {
    float t = ray_to_box(px, py, dx, dy, &s_boxes[i]);
    if (t >= 0.0f && t < nearest) {
      nearest = t;
    }
  }
  return nearest;
}

/* 点 (px, py) が、どれかの壁・柱の中にあるか */
static bool point_in_wall(float px, float py)
{
  for (int i = 0; i < s_box_count; i++) {
    const box_t *box = &s_boxes[i];
    if (px > box->min_x && px < box->max_x && py > box->min_y && py < box->max_y) {
      return true;
    }
  }
  return false;
}

/* ---------------------------------------------------------------------------
 * 機体の本当の状態(test/sim_control.c と同じ式。位置は迷路の座標 [mm])
 * ------------------------------------------------------------------------- */

/* 本当の状態は double で足す。5µs ごとの小さな足し算を、探索の何十 m 分も足すので、float では丸めで大きくずれる
 * (20m 走ると、タイヤの進んだ距離の 1 回分が float の 1 目盛りくらいになり、走った距離が 1 割ずれた) */
typedef struct {
  double speed_m_s;
  double omega_rad_s;
  double accel_m_s2;
  double x_mm;
  double y_mm;
  double heading_rad;      /* 向き(+x の向きが 0、左回りが +) */
  double left_wheel_m;
  double right_wheel_m;
  double left_current_a;
  double right_current_a;
} plant_t;

static plant_t s_plant;
static float s_duty_left = 0.0f;
static float s_duty_right = 0.0f;
static float s_measured_left_mA = 0.0f;
static float s_measured_right_mA = 0.0f;
static float s_gyro_dps = 0.0f;
static double s_gyro_angle_deg = 0.0;  /* drv/imu.c と同じく double で足す */
static float s_gyro_filtered_dps = 0.0f;
static float s_fan_v = 0.0f;           /* 吸引の電圧(sys/suction.c の代わり) */
static bool s_failsafe = false;
static bool s_crashed = false;         /* 壁・柱にぶつかった */
static float s_crash_x_mm = 0.0f;
static float s_crash_y_mm = 0.0f;
static bool s_timeout = false;         /* 時間の上限を超えた */
static bool s_in_isr = false;          /* 割り込み(20kHz・4kHz)の処理の中か */
static double s_time_s = 0.0;          /* 走り始めてからの時刻 [s] */
static int32_t s_sensor_value[5];      /* 壁センサの値 [受光の番号 1〜4](4kHz ごとに作る) */
static float s_min_clearance_mm = 1000.0f;  /* 機体の角・辺から、いちばん近い壁までの距離のいちばん小さいもの */

/* 乱数(決まった種から作るので、毎回同じ結果になる。test/sim_control.c と同じ) */
static uint32_t s_random_state = 12345;
static float random_normal(void)
{
  float u1 = 0.0f;
  float u2 = 0.0f;
  do {
    s_random_state = s_random_state * 1103515245u + 12345u;
    u1 = (s_random_state / 65536u % 32768u + 1) / 32769.0f;
    s_random_state = s_random_state * 1103515245u + 12345u;
    u2 = (s_random_state / 65536u % 32768u) / 32768.0f;
  } while (u1 <= 0.0f);
  return sqrtf(-2.0f * logf(u1)) * cosf(2.0f * PI_VALUE * u2);
}

static float noise(float size)
{
  if (!s_noise) {
    return 0.0f;
  }
  return random_normal() * size;
}

/* 1 つのモーターの電流を dt 秒進める */
static float step_current(float current_a, float duty, float wheel_speed_m_s, float dt_s)
{
  float motor_rad_s = wheel_speed_m_s * GEAR_RATIO / (TIRE_DIAMETER_MM / 2000.0f);
  float voltage_v = duty * s_battery_v - MOTOR_RESISTANCE_OHM * current_a - MOTOR_KE_V_PER_RAD_S * motor_rad_s;
  return current_a + voltage_v / s_inductance_h * dt_s;
}

/* 機体を dt 秒進める */
/* speed を amount だけ 0 に近づける(0 を通りこさない)。摩擦で止まる・止まったままになるのを作る */
static float slow_down(float speed, float amount)
{
  if (speed > amount) {
    return speed - amount;
  }
  if (speed < -amount) {
    return speed + amount;
  }
  return 0.0f;
}

static void step_plant(float dt_s)
{
  float half_tread_m = TREAD_MM / 2000.0f;
  float left_speed = s_plant.speed_m_s - s_plant.omega_rad_s * half_tread_m;
  float right_speed = s_plant.speed_m_s + s_plant.omega_rad_s * half_tread_m;
  s_plant.left_current_a = step_current(s_plant.left_current_a, s_duty_left, left_speed, dt_s);
  s_plant.right_current_a = step_current(s_plant.right_current_a, s_duty_right, right_speed, dt_s);

  float force_per_a = MOTOR_KT_NM_PER_A * GEAR_RATIO / (TIRE_DIAMETER_MM / 2000.0f);
  float left_force = force_per_a * s_plant.left_current_a;
  float right_force = force_per_a * s_plant.right_current_a;
  float friction_n = s_friction_n;
  if (s_fan_v > 0.0f) {
    /* 吸引で押し付けられて増える摩擦(config/ctrl_gains.h の FF_SUCTION_FRICTION_MA × 2 輪と同じ大きさにする) */
    friction_n = friction_n + force_per_a * FF_SUCTION_FRICTION_MA / 1000.0f * 2.0f;
  }
  float friction = 0.0f;
  if (s_plant.speed_m_s > 0.001f) {
    friction = friction_n;
  } else if (s_plant.speed_m_s < -0.001f) {
    friction = -friction_n;
  }
  float mass_kg = EFFECTIVE_MASS_G / 1000.0f;
  float inertia = INERTIA_G_CM2 * 1e-7f + 0.0101f * half_tread_m * half_tread_m;
  mass_kg = mass_kg * s_mass_scale;
  inertia = inertia * s_mass_scale;
  s_plant.accel_m_s2 = (left_force + right_force - friction) / mass_kg;
  float alpha = (right_force - left_force) * half_tread_m / inertia;

  s_plant.speed_m_s = s_plant.speed_m_s + s_plant.accel_m_s2 * dt_s;
  s_plant.omega_rad_s = s_plant.omega_rad_s + alpha * dt_s;
  if (s_stick_scale > 0.0f) {
    /* 前壁合わせは、ゆっくり少しだけ動かすので、動き出しにくさ(静止摩擦)が効く。前後と回る向きに分けて、
     * 摩擦が 1 回に減らせる速さより遅くなったら、止まったままにする。回るときは、タイヤが横にこすれる分
     * (制御が見込む FF_TURN_FRICTION_MA と同じ大きさ)の摩擦を受ける。
     * 前後の摩擦は、上の friction が動いているあいだに引いてあるので、止まりかけ(1mm/s より遅い)のときだけ引く */
    float stop_speed = friction_n * s_stick_scale / mass_kg * dt_s;
    if (friction == 0.0f) {
      s_plant.speed_m_s = slow_down(s_plant.speed_m_s, stop_speed);
    }
    float turn_friction_nm = force_per_a * FF_TURN_FRICTION_MA / 1000.0f * 2.0f * half_tread_m * s_stick_scale;
    s_plant.omega_rad_s = slow_down(s_plant.omega_rad_s, turn_friction_nm / inertia * dt_s);
  }
  s_plant.heading_rad = s_plant.heading_rad + s_plant.omega_rad_s * dt_s;
  s_plant.x_mm = s_plant.x_mm + s_plant.speed_m_s * 1000.0f * cosf(s_plant.heading_rad) * dt_s;
  s_plant.y_mm = s_plant.y_mm + s_plant.speed_m_s * 1000.0f * sinf(s_plant.heading_rad) * dt_s;
  s_plant.left_wheel_m = s_plant.left_wheel_m + left_speed * dt_s;
  s_plant.right_wheel_m = s_plant.right_wheel_m + right_speed * dt_s;
  float true_dps = s_plant.omega_rad_s / DEG_TO_RAD;
  s_gyro_filtered_dps = s_gyro_filtered_dps + (true_dps - s_gyro_filtered_dps) * dt_s / (0.0003f + dt_s);
}

/* 機体の座標 (forward_mm, left_mm)(タイヤの軸の中心から)を、迷路の座標にする */
static void body_to_maze(float forward_mm, float left_mm, float *x_mm, float *y_mm)
{
  float c = cosf(s_plant.heading_rad);
  float s = sinf(s_plant.heading_rad);
  *x_mm = s_plant.x_mm + forward_mm * c - left_mm * s;
  *y_mm = s_plant.y_mm + forward_mm * s + left_mm * c;
}

/* 迷路の座標の点 (x, y) を、機体から見た位置(前へ forward、左へ left)にする */
static void maze_to_body(float x_mm, float y_mm, float *forward_mm, float *left_mm)
{
  float dx = x_mm - s_plant.x_mm;
  float dy = y_mm - s_plant.y_mm;
  float c = cosf(s_plant.heading_rad);
  float s = sinf(s_plant.heading_rad);
  *forward_mm = dx * c + dy * s;
  *left_mm = -dx * s + dy * c;
}

/* 機体から見た点 (forward, left) と、機体の四角とのあいだの距離(中なら 0。test/test_turn.c と同じ) */
static float distance_to_body(float forward_mm, float left_mm)
{
  float out_forward = 0.0f;
  if (forward_mm > BODY_FRONT_MM) {
    out_forward = forward_mm - BODY_FRONT_MM;
  } else if (forward_mm < -BODY_BACK_MM) {
    out_forward = -BODY_BACK_MM - forward_mm;
  }
  float out_left = 0.0f;
  if (left_mm > BODY_HALF_WIDTH_MM) {
    out_left = left_mm - BODY_HALF_WIDTH_MM;
  } else if (left_mm < -BODY_HALF_WIDTH_MM) {
    out_left = -BODY_HALF_WIDTH_MM - left_mm;
  }
  return sqrtf(out_forward * out_forward + out_left * out_left);
}

static float s_min_post_gap_mm = 1000.0f;  /* 機体の四角と柱(12mm 角)のすきまのいちばん小さいもの(柱の中心からの距離 − 6mm) */
static void check_collision_crash(float x_mm, float y_mm);

/* 壁・柱の四角の角が、機体の四角の中に入っていないかを見る(機体のまわりの 12 点だけでは、点のあいだから
 * 柱が食い込んでも気づかないため)。あわせて、柱とのすきまを覚える。
 * 後ろへ下がっているときの、後ろの辺のそばの角は見ない(お尻を後ろの壁に押し当てる動きのため) */
static void check_box_corners(bool backing)
{
  for (int i = 0; i < s_box_count; i++) {
    const box_t *box = &s_boxes[i];
    float corner_x[4] = {box->min_x, box->max_x, box->min_x, box->max_x};
    float corner_y[4] = {box->min_y, box->min_y, box->max_y, box->max_y};
    for (int k = 0; k < 4; k++) {
      float forward_mm = 0.0f;
      float left_mm = 0.0f;
      maze_to_body(corner_x[k], corner_y[k], &forward_mm, &left_mm);
      bool near_rear = forward_mm < -BODY_BACK_MM + 5.0f;
      if (backing && near_rear) {
        continue;
      }
      if (distance_to_body(forward_mm, left_mm) <= 0.0f) {
        check_collision_crash(corner_x[k], corner_y[k]);
      }
    }
    /* 柱(12mm 角の四角)なら、中心から機体の四角までの距離 − 6mm を、柱とのすきまとして覚える(test/test_turn.c と同じ) */
    bool is_post = box->max_x - box->min_x < 13.0f && box->max_y - box->min_y < 13.0f;
    if (is_post) {
      float forward_mm = 0.0f;
      float left_mm = 0.0f;
      maze_to_body((box->min_x + box->max_x) / 2.0f, (box->min_y + box->max_y) / 2.0f, &forward_mm, &left_mm);
      bool behind_while_backing = backing && forward_mm < -BODY_BACK_MM + 5.0f;
      float gap = distance_to_body(forward_mm, left_mm) - WALL_HALF_MM;
      if (!behind_while_backing && gap < s_min_post_gap_mm) {
        s_min_post_gap_mm = gap;
      }
    }
  }
}

/* 前の 4kHz の回の位置(後ろの壁に押し当てたとき、そこへ戻す) */
static float s_prev_x_mm = 0.0f;
static float s_prev_y_mm = 0.0f;
static float s_prev_heading_rad = 0.0f;

/* ぶつかったことにする(最初の 1 回の場所を覚える) */
static void check_collision_crash(float x_mm, float y_mm)
{
  if (s_crashed) {
    return;
  }
  s_crashed = true;
  s_crash_x_mm = x_mm;
  s_crash_y_mm = y_mm;
  s_failsafe = true;  /* 実機なら、ぶつかったあとはどうなるかわからないので、ここで止める */
}

/* 機体の四角のまわりの 12 点が、壁・柱の中に入っていないかを見る。入っていたら、ぶつかったことにする。
 * ただし、後ろへ下がっていて後ろの辺(3 点)だけが壁に入ったときは、お尻を後ろの壁に押し当てる動き
 * (ctrl/run.c の run_search_back_to_wall)なので、ぶつかったことにはせず、壁で止まったことにする(前の回の位置に戻し、速さを 0 にする)。
 * あわせて、機体の横から壁までの、いちばん近い距離を覚える(よけたときの余裕) */
static void check_collision(void)
{
  bool backing = s_plant.speed_m_s <= 0.0005f;
  const float forward[12] = {BODY_FRONT_MM, BODY_FRONT_MM, BODY_FRONT_MM, -BODY_BACK_MM, -BODY_BACK_MM, -BODY_BACK_MM,
                             0.0f, 0.0f, 20.0f, 20.0f, -25.0f, -25.0f};
  const float left[12] = {BODY_HALF_WIDTH_MM, 0.0f, -BODY_HALF_WIDTH_MM, BODY_HALF_WIDTH_MM, 0.0f, -BODY_HALF_WIDTH_MM,
                          BODY_HALF_WIDTH_MM, -BODY_HALF_WIDTH_MM, BODY_HALF_WIDTH_MM, -BODY_HALF_WIDTH_MM,
                          BODY_HALF_WIDTH_MM, -BODY_HALF_WIDTH_MM};
  for (int i = 0; i < 12; i++) {
    float x_mm = 0.0f;
    float y_mm = 0.0f;
    body_to_maze(forward[i], left[i], &x_mm, &y_mm);
    bool is_rear = i >= 3 && i <= 5;
    if (point_in_wall(x_mm, y_mm) && is_rear && backing) {
      s_plant.x_mm = s_prev_x_mm;
      s_plant.y_mm = s_prev_y_mm;
      s_plant.heading_rad = s_prev_heading_rad;
      s_plant.speed_m_s = 0.0f;
      s_plant.omega_rad_s = 0.0f;
      break;
    }
    if (point_in_wall(x_mm, y_mm)) {
      check_collision_crash(x_mm, y_mm);
    }
  }
  check_box_corners(backing);
  s_prev_x_mm = s_plant.x_mm;
  s_prev_y_mm = s_plant.y_mm;
  s_prev_heading_rad = s_plant.heading_rad;
  /* 余裕: 機体の左右の辺の中ほどから、横へ光を出して壁までの距離を測る(前後は前壁合わせで近づくので見ない) */
  float side_points[2] = {BODY_HALF_WIDTH_MM, -BODY_HALF_WIDTH_MM};
  for (int i = 0; i < 2; i++) {
    float x_mm = 0.0f;
    float y_mm = 0.0f;
    body_to_maze(0.0f, side_points[i], &x_mm, &y_mm);
    float direction = s_plant.heading_rad + PI_VALUE / 2.0f;
    if (i == 1) {
      direction = s_plant.heading_rad - PI_VALUE / 2.0f;
    }
    float clearance = cast_ray(x_mm, y_mm, cosf(direction), sinf(direction));
    if (clearance < s_min_clearance_mm) {
      s_min_clearance_mm = clearance;
    }
  }
}

/* ---------------------------------------------------------------------------
 * 壁センサ(先頭のコメントの「壁センサのモデル」)
 * ------------------------------------------------------------------------- */

#define TABLE_STEP_MM 0.25f
#define TABLE_COUNT 2400              /* 0〜600mm を 0.25mm ごと */
static int32_t s_value_of_mm[5][TABLE_COUNT];  /* [受光の番号][距離 / 0.25mm] → センサの値 */

/* 受光 num の、値 → 距離の表(ctrl/wall_dist.c)を引く */
static float table_mm(int num, int32_t value)
{
  if (num == 1) {
    return wall_dist_front_left_mm(value);
  }
  if (num == 2) {
    return wall_dist_right_mm(value);
  }
  if (num == 3) {
    return wall_dist_left_mm(value);
  }
  return wall_dist_front_right_mm(value);
}

/* 距離 → 値の表を作る(値 → 距離の表を逆に引く。表より遠いときは、距離の 2 乗に反比例させる) */
static void build_value_tables(void)
{
  for (int num = 1; num <= 4; num++) {
    float far_mm = table_mm(num, 0);     /* 表のいちばん遠い距離(値が小さいと、この距離を返す) */
    int32_t far_value = 0;               /* その距離になる、いちばん小さい値 */
    for (int32_t value = 0; value <= 4095; value++) {
      if (table_mm(num, value) < far_mm - 0.01f) {
        far_value = value;
        break;
      }
    }
    for (int i = 0; i < TABLE_COUNT; i++) {
      float mm = i * TABLE_STEP_MM;
      if (mm >= far_mm) {
        s_value_of_mm[num][i] = (int32_t)(far_value * (far_mm / mm) * (far_mm / mm));
        continue;
      }
      /* 表の距離が mm 以下になる、いちばん小さい値を探す(値が大きいほど近い) */
      int32_t low = 0;
      int32_t high = 4095;
      while (low < high) {
        int32_t middle = (low + high) / 2;
        if (table_mm(num, middle) <= mm) {
          high = middle;
        } else {
          low = middle + 1;
        }
      }
      s_value_of_mm[num][i] = low;
    }
  }
}

/* 距離 mm [mm] になるセンサの値 */
static int32_t value_of_mm(int num, float mm)
{
  int index = (int)(mm / TABLE_STEP_MM);
  if (index < 0) {
    index = 0;
  }
  if (index >= TABLE_COUNT) {
    index = TABLE_COUNT - 1;
  }
  return s_value_of_mm[num][index];
}

/* 1 つのセンサの値を作る。センサの位置 (forward_mm, left_mm)・向き angle_deg(前が 0、左回りが +)、
 * 光の長さを表の距離に直す式は is_front で選ぶ */
static int32_t sense(int num, float forward_mm, float left_mm, float angle_deg, bool is_front)
{
  float x_mm = 0.0f;
  float y_mm = 0.0f;
  body_to_maze(forward_mm, left_mm, &x_mm, &y_mm);
  float direction = s_plant.heading_rad + angle_deg * DEG_TO_RAD;
  float length_mm = cast_ray(x_mm, y_mm, cosf(direction), sinf(direction));
  float table_distance_mm = 0.0f;
  if (is_front) {
    table_distance_mm = forward_mm + length_mm * cosf(fabsf(angle_deg) * DEG_TO_RAD);
  } else {
    table_distance_mm = length_mm * sinf(fabsf(angle_deg) * DEG_TO_RAD) - fabsf(left_mm);
  }
  float value = value_of_mm(num, table_distance_mm) * s_sensor_scale;
  value = value + noise((value * 0.01f + 5.0f) * s_sensor_noise_scale);
  if (value < 0.0f) {
    value = 0.0f;
  }
  return (int32_t)value;
}

/* 4 つのセンサの値を作る(4kHz ごと) */
static void update_sensors(void)
{
  collect_boxes(s_plant.x_mm, s_plant.y_mm);
  s_sensor_value[1] = sense(1, 20.8f, 30.35f, 7.0f, true);     /* 左前 */
  s_sensor_value[4] = sense(4, 20.8f, -30.35f, -7.0f, true);   /* 右前 */
  s_sensor_value[3] = sense(3, 42.0f, -16.0f, 63.0f, false);   /* 左(右側から左前を見る) */
  s_sensor_value[2] = sense(2, 42.0f, 16.0f, -63.0f, false);   /* 右(左側から右前を見る) */
  check_collision();
}

/* ---------------------------------------------------------------------------
 * 走るコードが使う関数の、モデルにつないだもの(drv/・sys/ の代わり)
 * ------------------------------------------------------------------------- */

static int32_t wheel_count(double wheel_m)
{
  double revolutions = wheel_m * 1000.0 / (TIRE_DIAMETER_MM * s_tire_scale * PI_VALUE);
  return (int32_t)floor(revolutions * ENCODER_COUNT_PER_REV);
}
int32_t encoder_get_left_total(void) { return wheel_count(s_plant.left_wheel_m); }
int32_t encoder_get_right_total(void) { return wheel_count(s_plant.right_wheel_m); }
uint32_t encoder_get_left_error_count(void) { return 0; }
uint32_t encoder_get_right_error_count(void) { return 0; }

float imu_get_gyro_z_dps(void) { return s_gyro_dps; }
float imu_get_angle_deg(void) { return s_gyro_angle_deg; }
float imu_get_accel_y_mps2(void) { return s_plant.accel_m_s2 + noise(0.05f); }

float current_get_left_mA(void) { return s_measured_left_mA; }
float current_get_right_mA(void) { return s_measured_right_mA; }
float current_get_battery_v(void) { return s_battery_v; }

void motor_set_duty(float left_duty, float right_duty)
{
  s_duty_left = left_duty;
  s_duty_right = right_duty;
}
void motor_stop(void)
{
  s_duty_left = 0.0f;
  s_duty_right = 0.0f;
}
void motor_enable(bool on) { (void)on; }
bool motor_is_fault(void) { return false; }

float fan_get_voltage(void) { return s_fan_v; }
float fan_get_current_mA(void) { return 0.0f; }
void fan_stop(void) { s_fan_v = 0.0f; }
void suction_ramp_up_to(float voltage_v) { s_fan_v = voltage_v; }

/* 壁センサ: 受光 1〜4(drv/wall.h)。update_sensors() が作った値 */
int32_t wall_get_lit_minus_dark(int num) { return s_sensor_value[num]; }

void failsafe_stop(void) { s_failsafe = true; }

void log_start(int interval_ms) { (void)interval_ms; }
void log_stop(void) {}

/* 大回り・斜めのターン 1 つのあいだに、「斜めの直進」(斜めの補正を入れるところ)として走った制御の回数。
 * 斜めのターンの前距離・後距離で斜めの補正が入っているかを、__wrap_run_fast_turn() で確かめる(2026-12-25) */
static int s_turn_diag_ticks = 0;
#define TURN_END_SPEED_GOOD_MM_S 5.0f         /* ターンの終わりの速さが、頼んだ速さからこれより離れていたら失敗 [mm/s] */
static int s_turn_end_speed_error_count = 0;  /* 終わりの速さが、頼んだ速さと違ったターンの数 */
static int s_turn_diag_error_count = 0;  /* 入るはずなのに入らなかった・入らないはずなのに入ったターンの数 */

void log_record(log_values_t values)
{
  if (values.phase == LOG_PHASE_DIAG) {
    s_turn_diag_ticks = s_turn_diag_ticks + 1;
  }
}
void log_explore_start(void) {}
/* 探索が区画ごとの判断を残すとき(sys/log.c の代わり)。機体が思っている区画・見た壁と、本当の区画・壁をくらべ、
 * 最初に食い違ったところを出す(どこで数え間違え・読み違えが始まったかを見るため) */
static bool s_reported_mismatch = false;
static int s_explore_decisions = 0;
/* 判断のときのセンサの値の幅 [0 = 左前、1 = 左、2 = 右、3 = 右前]。壁ありのいちばん小さい値と、壁なしのいちばん大きい値。
 * この 2 つのあいだが広いほど、しきい値(ctrl/wall_ctrl.c)に余裕がある。左前・右前は、前の壁があるかで分ける
 * (ファームウェアは、左前と右前が両方ともしきい値を超えたら前に壁があるとみなす。2026-11-29 に、前を 1 つにまとめていたのを分けた) */
#define RANGE_COUNT 4
static int32_t s_min_with_wall[RANGE_COUNT];
static int32_t s_max_without_wall[RANGE_COUNT];

/* 判断のときの値を、壁あり・なしの幅に足す */
static void add_to_range(int index, int32_t value, bool exists)
{
  if (exists && value < s_min_with_wall[index]) {
    s_min_with_wall[index] = value;
  }
  if (!exists && value > s_max_without_wall[index]) {
    s_max_without_wall[index] = value;
  }
}
void log_record_explore(int x, int y, int dir, bool wall_front, bool wall_left, bool wall_right, int action, uint32_t calc_us)
{
  (void)action;
  (void)calc_us;
  s_explore_decisions = s_explore_decisions + 1;
  /* 探索は、次の区画の入口の少し手前で、その区画の判断をする。そこで、機体の 30mm 前の点がある区画を「本当の区画」とする */
  float ahead_x_mm = 0.0f;
  float ahead_y_mm = 0.0f;
  body_to_maze(30.0f, 0.0f, &ahead_x_mm, &ahead_y_mm);
  int true_x = (int)floorf(ahead_x_mm / CELL_MM);
  int true_y = (int)floorf(ahead_y_mm / CELL_MM);
  bool position_ok = true_x == x && true_y == y;
  bool walls_ok = true;
  if (x >= 0 && x < MAZE_SIZE && y >= 0 && y < MAZE_SIZE) {
    direction_t facing = (direction_t)dir;
    walls_ok = wall_front == s_true_wall[x][y][facing] && wall_left == s_true_wall[x][y][maze_turn_left(facing)]
               && wall_right == s_true_wall[x][y][maze_turn_right(facing)];
    add_to_range(0, s_sensor_value[1], s_true_wall[x][y][facing]);
    add_to_range(1, s_sensor_value[3], s_true_wall[x][y][maze_turn_left(facing)]);
    add_to_range(2, s_sensor_value[2], s_true_wall[x][y][maze_turn_right(facing)]);
    add_to_range(3, s_sensor_value[4], s_true_wall[x][y][facing]);
  }
  if (s_trace) {
    /* 機体の思っている区画の入口までの、本当の残りの距離(+ ならまだ手前)。判断はふつう、入口の数 mm 手前でする */
    float entry_x_mm = x * CELL_MM + HALF_CELL_MM;
    float entry_y_mm = y * CELL_MM + HALF_CELL_MM;
    float heading_x = cosf(s_plant.heading_rad);
    float heading_y = sinf(s_plant.heading_rad);
    float to_center_mm = (entry_x_mm - s_plant.x_mm) * heading_x + (entry_y_mm - s_plant.y_mm) * heading_y;
    printf("    判断 %3d %7.2f 秒 (%2d,%2d) 向き %d 動き %d、区画のまん中まで %6.1f mm、壁 前%d 左%d 右%d\n", s_explore_decisions,
           s_time_s, x, y, dir, action, to_center_mm, wall_front, wall_left, wall_right);
  }
  if ((!position_ok || !walls_ok) && !s_reported_mismatch) {
    s_reported_mismatch = true;
    printf("    食い違い(%d 回目の判断、%.2f 秒): 機体は (%d,%d) 向き %d・壁 前%d 左%d 右%d、本当は (%d,%d)・壁 前%d 左%d 右%d、"
           "本当の位置 (%.1f, %.1f) mm、向き %.1f°\n",
           s_explore_decisions, s_time_s, x, y, dir, wall_front, wall_left, wall_right, true_x, true_y,
           s_true_wall[x][y][dir], s_true_wall[x][y][maze_turn_left((direction_t)dir)],
           s_true_wall[x][y][maze_turn_right((direction_t)dir)], s_plant.x_mm, s_plant.y_mm,
           s_plant.heading_rad / DEG_TO_RAD);
  }
}
bool flash_save_maze(void) { return true; }

/* ---------------------------------------------------------------------------
 * 最短走行の動きを 1 つずつ出す(--motions)。
 * リンカの --wrap(Makefile)で、sys/shortest.c から ctrl/run.c の関数を呼ぶところに割り込み、
 * 名前と、そのときの本当の位置を出してから、本当の関数(__real_…)を呼ぶ。ファームウェアは変えない
 * ------------------------------------------------------------------------- */

void __real_run_fast_turn(run_fast_turn_t turn, bool is_left, float speed_mm_s, float end_speed_mm_s, float post_accel_mm_s2);
void __real_run_fast_straight(float distance_mm, float max_speed_mm_s, float end_speed_mm_s, float accel_mm_s2,
                              float start_in_cell_mm);
void __real_run_fast_diag_straight(float distance_mm, float max_speed_mm_s, float end_speed_mm_s, float accel_mm_s2);

/* ターンの名前 */
static const char *fast_turn_name(run_fast_turn_t turn)
{
  const char *names[7] = {"大回り90", "大回り180", "斜め入り45", "斜め入り135", "斜め出45", "斜め出135", "V90"};
  if ((int)turn >= 0 && (int)turn < 7) {
    return names[turn];
  }
  return "?";
}

/* 斜めの向きで走る前距離か後距離があるターンか(大回り 90°・180° のほかは全部ある) */
static bool turn_has_diagonal_part(run_fast_turn_t turn)
{
  if (turn == RUN_FAST_TURN_BIG90 || turn == RUN_FAST_TURN_BIG180) {
    return false;
  }
  return true;
}

void __wrap_run_fast_turn(run_fast_turn_t turn, bool is_left, float speed_mm_s, float end_speed_mm_s, float post_accel_mm_s2)
{
  if (s_print_motions) {
    const char *side = "右";
    if (is_left) {
      side = "左";
    }
    /* ジャイロの角度は、スタートの向き(北 = 90°)からの角度なので、90° を足すと本当の向きとくらべられる */
    printf("    %7.3f 秒 (%7.1f, %7.1f) 向き %6.1f°(ジャイロ %6.1f°): %s%s %.0fmm/s(終わり %.0fmm/s)\n", s_time_s, s_plant.x_mm,
           s_plant.y_mm, s_plant.heading_rad / DEG_TO_RAD, s_gyro_angle_deg + 90.0, side, fast_turn_name(turn), speed_mm_s,
           end_speed_mm_s);
  }
  s_turn_diag_ticks = 0;
  __real_run_fast_turn(turn, is_left, speed_mm_s, end_speed_mm_s, post_accel_mm_s2);
  /* 後距離の終わりで、頼んだ速さになっているか(ターンが続くとき、後距離で次のターンの速さまで変える。2026-12-25) */
  if (!s_failsafe && !s_crashed && fabsf(trajectory_get_speed_mm_s() - end_speed_mm_s) > TURN_END_SPEED_GOOD_MM_S) {
    s_turn_end_speed_error_count = s_turn_end_speed_error_count + 1;
  }
  bool was_corrected = s_turn_diag_ticks > 0;
  if (!s_failsafe && !s_crashed && was_corrected != turn_has_diagonal_part(turn)) {
    s_turn_diag_error_count = s_turn_diag_error_count + 1;
  }
}

void __wrap_run_fast_straight(float distance_mm, float max_speed_mm_s, float end_speed_mm_s, float accel_mm_s2,
                              float start_in_cell_mm)
{
  if (s_print_motions) {
    printf("    %7.3f 秒 (%7.1f, %7.1f) 向き %6.1f°: 直進 %.1fmm(終わり %.0fmm/s)\n", s_time_s, s_plant.x_mm, s_plant.y_mm,
           s_plant.heading_rad / DEG_TO_RAD, distance_mm, end_speed_mm_s);
  }
  __real_run_fast_straight(distance_mm, max_speed_mm_s, end_speed_mm_s, accel_mm_s2, start_in_cell_mm);
}

void __wrap_run_fast_diag_straight(float distance_mm, float max_speed_mm_s, float end_speed_mm_s, float accel_mm_s2)
{
  if (s_print_motions) {
    printf("    %7.3f 秒 (%7.1f, %7.1f) 向き %6.1f°: 斜めの直進 %.1fmm(終わり %.0fmm/s)\n", s_time_s, s_plant.x_mm,
           s_plant.y_mm, s_plant.heading_rad / DEG_TO_RAD, distance_mm, end_speed_mm_s);
  }
  __real_run_fast_diag_straight(distance_mm, max_speed_mm_s, end_speed_mm_s, accel_mm_s2);
}

/* ---------------------------------------------------------------------------
 * 時間を進める(先頭のコメントの「時間の進め方」)
 * ------------------------------------------------------------------------- */

static int s_tick_count = 0;
static int s_csv_divider = 0;

/* 走った跡を 1 行書く(2ms ごと) */
static void write_csv(void)
{
  if (s_csv == NULL) {
    return;
  }
  s_csv_divider = s_csv_divider + 1;
  if (s_csv_divider < 8) {
    return;
  }
  s_csv_divider = 0;
  fprintf(s_csv, "%.4f,%.2f,%.2f,%.2f,%.1f,%.1f,%d,%d,%d,%d\n", s_time_s, s_plant.x_mm, s_plant.y_mm,
          s_plant.heading_rad / DEG_TO_RAD, s_plant.speed_m_s * 1000.0f, s_plant.omega_rad_s / DEG_TO_RAD,
          s_sensor_value[1], s_sensor_value[3], s_sensor_value[2], s_sensor_value[4]);
}

/* 4kHz の処理(sys/scheduler.c の run_control と同じ順) */
static void sim_tick_control(void)
{
  s_gyro_dps = s_gyro_filtered_dps * s_gyro_scale + s_gyro_bias_dps + noise(0.2f);
  s_gyro_angle_deg = s_gyro_angle_deg + s_gyro_dps * CTRL_PERIOD_S;
  update_sensors();
  odometry_update();
  current_ctrl_set_wheel_speed(odometry_get_left_speed_mm_s(), odometry_get_right_speed_mm_s());
  control_update();
  write_csv();
}

static float measure_current_mA(float current_a)
{
  float mA = current_a * 1000.0f + noise(5.0f);
  return roundf(mA / ADC_MA_PER_COUNT) * ADC_MA_PER_COUNT;
}

/* 20kHz の 1 回 */
static void sim_tick(void)
{
  s_in_isr = true;
  s_measured_left_mA = measure_current_mA(s_plant.left_current_a);
  s_measured_right_mA = measure_current_mA(s_plant.right_current_a);
  current_ctrl_update();
  s_tick_count = s_tick_count + 1;
  if (s_tick_count >= 5) {
    s_tick_count = 0;
    sim_tick_control();
  }
  s_in_isr = false;
  for (int i = 0; i < SUB_STEPS; i++) {
    step_plant(CURRENT_CTRL_PERIOD_S / SUB_STEPS);
  }
  s_time_s = s_time_s + CURRENT_CTRL_PERIOD_S;
  if (s_time_s > SIM_TIME_LIMIT_S && !s_timeout) {
    s_timeout = true;
    s_failsafe = true;  /* 終わらないので止める(走る手順は、フェイルセーフを見て抜ける) */
  }
}

/* 4kHz の 1 周期ぶん(20kHz の 5 回)進める */
static void advance_one_control_period(void)
{
  for (int i = 0; i < 5; i++) {
    sim_tick();
  }
}

/* 待ちのループが毎回呼ぶ。メインの処理から呼ばれたときだけ、時間を 0.25ms 進める */
bool failsafe_is_stopped(void)
{
  if (!s_in_isr) {
    advance_one_control_period();
  }
  return s_failsafe;
}

void timebase_wait_ms(uint32_t wait_ms)
{
  for (uint32_t i = 0; i < wait_ms * 4; i++) {
    advance_one_control_period();
  }
}

void ui_wait_ms(uint32_t wait_ms)
{
  timebase_wait_ms(wait_ms);
}

uint32_t timebase_get_ms(void)
{
  return (uint32_t)(s_time_s * 1e3);
}

uint32_t timebase_get_us(void)
{
  return (uint32_t)(s_time_s * 1e6);
}

/* ジャイロのゼロ点を測り直す(0.5 秒。終わったら角度を 0 にする。drv/imu.c と同じ) */
void imu_remeasure_offset(void)
{
  timebase_wait_ms(500);
  s_gyro_angle_deg = 0.0;
}

/* ---------------------------------------------------------------------------
 * 走らせる
 * ------------------------------------------------------------------------- */

/* 機体をスタートに置く(お尻を南の壁に付けて北向き。タイヤの軸はスタートの区画のまん中から START_OFFSET_MM 後ろ) */
static void place_at_start(void)
{
  s_random_state = 12345;  /* 乱数を初めからにする(走らせる順で結果が変わらないように) */
  memset(&s_plant, 0, sizeof(s_plant));
  s_plant.x_mm = HALF_CELL_MM;
  s_plant.y_mm = HALF_CELL_MM - START_OFFSET_MM;
  s_plant.heading_rad = PI_VALUE / 2.0f;
  s_duty_left = 0.0f;
  s_duty_right = 0.0f;
  s_gyro_dps = 0.0f;
  s_gyro_filtered_dps = 0.0f;
  s_gyro_angle_deg = 0.0;
  s_failsafe = false;
  s_crashed = false;
  s_timeout = false;
  s_time_s = 0.0;
  s_min_clearance_mm = 1000.0f;
  s_min_post_gap_mm = 1000.0f;
  s_turn_diag_error_count = 0;
  s_turn_end_speed_error_count = 0;
  s_fan_v = 0.0f;
  current_ctrl_stop();
  current_ctrl_unlock();
  odometry_init();
  update_sensors();
}

/* 走った跡のファイルを開く(--csv のとき) */
static void open_csv(const char *name)
{
  if (s_csv_prefix == NULL) {
    return;
  }
  char path[512];
  snprintf(path, sizeof(path), "%s_%s.csv", s_csv_prefix, name);
  s_csv = fopen(path, "w");
  if (s_csv != NULL) {
    fprintf(s_csv, "t,x,y,heading,v,w,s_FL,s_L,s_R,s_FR\n");
  }
}

static void close_csv(void)
{
  if (s_csv != NULL) {
    fclose(s_csv);
    s_csv = NULL;
  }
}

/* 調べた区画の数(探索で見た区画) */
static int visited_count(void)
{
  int count = 0;
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      if (maze_map_is_visited(x, y)) {
        count = count + 1;
      }
    }
  }
  return count;
}

/* 地図の壁が本当の壁と違う所の数(探索で読み違えた壁。「まだわからない」は数えない) */
static int wrong_wall_count(void)
{
  int count = 0;
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      for (int dir = 0; dir < 4; dir++) {
        wall_state_t state = maze_map_get_wall(x, y, (direction_t)dir);
        if (state == WALL_UNKNOWN) {
          continue;
        }
        bool exists = state == WALL_EXIST;
        if (exists != s_true_wall[x][y][dir]) {
          count = count + 1;
        }
      }
    }
  }
  return count;
}

/* 失敗のわけ(表に出す) */
static const char *failure_text(void)
{
  if (s_crashed) {
    return "ぶつかった";
  }
  if (s_timeout) {
    return "時間切れ";
  }
  if (s_failsafe) {
    return "フェイルセーフ";
  }
  return "";
}

/* 前壁補正のまとめを出す */
static void print_front_correction(void)
{
  int count = run_get_front_correction_count();
  if (count == 0) {
    printf("    前壁補正: なし\n");
    return;
  }
  printf("    前壁補正: %d 回、平均 %+.2f mm(%+.2f 〜 %+.2f)\n", count, run_get_front_correction_average_mm(),
         run_get_front_correction_min_mm(), run_get_front_correction_max_mm());
}

/* 壁の切れ目の補正のまとめを出す */
static void print_edge_correction(void)
{
  int count = run_get_edge_count();
  int used = 0;
  float sum = 0.0f;
  float worst = 0.0f;
  for (int i = 0; i < count; i++) {
    if (run_get_edge_used(i)) {
      used = used + 1;
      sum = sum + run_get_edge_error_mm(i);
      if (fabsf(run_get_edge_error_mm(i)) > fabsf(worst)) {
        worst = run_get_edge_error_mm(i);
      }
    }
  }
  if (used == 0) {
    printf("    壁の切れ目の補正: 見つけた %d 回、使った 0 回\n", count);
    return;
  }
  printf("    壁の切れ目の補正: 見つけた %d 回、使った %d 回、平均 %+.2f mm、いちばん大きい %+.2f mm\n", count, used,
         sum / used, worst);
}

static int s_fail_count = 0;

/* 探索の No. から、探索の走り方を決める(sys/mode.c の run_explore() と同じ対応) */
static explore_type_t explore_type_of(int number)
{
  if (number == 2) {
    return EXPLORE_ONE_WAY;
  }
  if (number == 3) {
    return EXPLORE_UNKNOWN_WALLS;
  }
  if (number == 4 || number == 8) {
    return EXPLORE_UNKNOWN_WALLS_KNOWN;
  }
  if (number == 5) {
    return EXPLORE_FULL;
  }
  if (number == 6) {
    return EXPLORE_FULL_KNOWN;
  }
  return EXPLORE_ROUND_TRIP;  /* No.1・7 */
}

/* 探索をする(sys/mode.c の run_explore() と同じく、No.7・8 は吸いながら速く走る) */
static explore_result_t run_explore(int number)
{
  bool suction = number == 7 || number == 8;
  if (suction) {
    suction_ramp_up_to(SUCTION_SEARCH_VOLTAGE_V);
    run_set_search_speed(SUCTION_SEARCH_SPEED_MM_S, SUCTION_SEARCH_ACCEL_MM_S2);
  }
  /* ゴールの大きさは、実機と同じ GOAL_WIDTH × GOAL_HEIGHT(2×2。sys/goal.h)。迷路のファイルの G の大きさは使わない
   * (実機の探索・最短走行は、どちらも 2×2 で走る。sys/mode.c) */
  explore_result_t result = explore_run(explore_type_of(number), s_goal_x, s_goal_y, GOAL_WIDTH, GOAL_HEIGHT);
  if (suction) {
    fan_stop();
    run_set_search_speed(SEARCH_SPEED_MM_S, SEARCH_ACCEL_MM_S2);
  }
  return result;
}

/* 1 つの迷路で、探索(往復)と最短走行を走らせる。fast_numbers[0..fast_count) は最短走行の No. */
static void run_maze(const char *path, const int fast_numbers[], int fast_count)
{
  if (!load_maze_file(path)) {
    s_fail_count = s_fail_count + 1;
    return;
  }
  printf("■ %s(ゴール (%d,%d) %dx%d)\n", path, s_goal_x, s_goal_y, s_goal_width, s_goal_height);
  maze_map_init();
  s_reported_mismatch = false;
  s_explore_decisions = 0;
  for (int i = 0; i < RANGE_COUNT; i++) {
    s_min_with_wall[i] = 100000;
    s_max_without_wall[i] = 0;
  }

  /* 1. 探索(モード0 の --explore の No.。初めは No.1 往復) */
  place_at_start();
  open_csv("explore");
  explore_result_t result = run_explore(s_explore_number);
  close_csv();
  const char *result_text = "最後まで走った";
  if (result == EXPLORE_RESULT_FAILSAFE) {
    result_text = "フェイルセーフ";
  } else if (result == EXPLORE_RESULT_NO_ROUTE) {
    result_text = "道がない";
  }
  printf("  探索 No.%d: %s %s、%.1f 秒、調べた区画 %d、読み違えた壁 %d、横の余裕 %.1f mm、柱との余裕 %.1f mm\n", s_explore_number,
         result_text, failure_text(), s_time_s, visited_count(), wrong_wall_count(), s_min_clearance_mm, s_min_post_gap_mm);
  if (s_crashed) {
    printf("    ぶつかった所 (%.0f, %.0f) mm = 区画 (%d, %d)\n", s_crash_x_mm, s_crash_y_mm,
           (int)(s_crash_x_mm / CELL_MM), (int)(s_crash_y_mm / CELL_MM));
  }
  print_front_correction();
  printf("    向きの基準の自動リセット(両側の壁): %d 回\n", control_get_heading_auto_reset_count());
  print_edge_correction();
  printf("    判断のときのセンサの値(壁なしのいちばん大きい値 〜 壁ありのいちばん小さい値): 左前 %d〜%d、右前 %d〜%d、左 %d〜%d、右 %d〜%d\n",
         s_max_without_wall[0], s_min_with_wall[0], s_max_without_wall[3], s_min_with_wall[3], s_max_without_wall[1],
         s_min_with_wall[1], s_max_without_wall[2], s_min_with_wall[2]);
  /* しきい値の案:2 つのまん中(ctrl/wall_ctrl.c の *_WALL_THRESHOLD をくらべる。壁までの距離の表を測り直したら、ここを見て決める) */
  printf("    しきい値の案(2 つのまん中): 左前 %d、右前 %d、左 %d、右 %d(今の ctrl/wall_ctrl.h は 左前 %d・右前 %d・左 %d・右 %d)\n",
         (s_max_without_wall[0] + s_min_with_wall[0]) / 2, (s_max_without_wall[3] + s_min_with_wall[3]) / 2,
         (s_max_without_wall[1] + s_min_with_wall[1]) / 2, (s_max_without_wall[2] + s_min_with_wall[2]) / 2,
         FRONT_LEFT_WALL_THRESHOLD, FRONT_RIGHT_WALL_THRESHOLD, LEFT_WALL_THRESHOLD, RIGHT_WALL_THRESHOLD);
  if (result != EXPLORE_RESULT_DONE || s_crashed) {
    s_fail_count = s_fail_count + 1;
    return;
  }

  /* 2. 最短走行(機体を手でスタートに置き直す。実機と同じ) */
  for (int i = 0; i < fast_count; i++) {
    int number = fast_numbers[i];
    place_at_start();
    char name[32];
    snprintf(name, sizeof(name), "fast%d", number);
    open_csv(name);
    shortest_result_t fast_result = shortest_run(number, s_goal_x, s_goal_y);
    close_csv();
    const char *fast_text = "ゴールで止まった";
    bool good = fast_result == SHORTEST_RESULT_DONE && !s_crashed;
    if (fast_result == SHORTEST_RESULT_FAILSAFE) {
      fast_text = "フェイルセーフ";
    } else if (fast_result == SHORTEST_RESULT_NO_ROUTE) {
      fast_text = "道がない";
    }
    int end_x = (int)floorf(s_plant.x_mm / CELL_MM);
    int end_y = (int)floorf(s_plant.y_mm / CELL_MM);
    bool in_goal = end_x >= s_goal_x && end_x < s_goal_x + GOAL_WIDTH && end_y >= s_goal_y && end_y < s_goal_y + GOAL_HEIGHT;
    const char *goal_text = "";
    if (!in_goal) {
      good = false;
      goal_text = "(ゴールの外)";
    }
    printf("  最短 No.%-2d: %s %s、%.2f 秒、止まった区画 (%d,%d)%s、横の余裕 %.1f mm、柱との余裕 %.1f mm\n", number, fast_text,
           failure_text(), s_time_s, end_x, end_y, goal_text, s_min_clearance_mm, s_min_post_gap_mm);
    printf("    向きの基準の自動リセット(両側の壁): %d 回\n", control_get_heading_auto_reset_count());
    if (s_crashed) {
      printf("    ぶつかった所 (%.0f, %.0f) mm = 区画 (%d, %d)\n", s_crash_x_mm, s_crash_y_mm,
             (int)(s_crash_x_mm / CELL_MM), (int)(s_crash_y_mm / CELL_MM));
    }
    if (s_turn_end_speed_error_count > 0) {
      printf("    失敗: 終わりの速さが頼んだ速さと違ったターン %d 回\n", s_turn_end_speed_error_count);
      good = false;
    }
    if (s_turn_diag_error_count > 0) {
      printf("    失敗: 斜めの補正の入り方がおかしいターン %d 回(斜めのターンの前距離・後距離で入り、大回りでは入らないはず)\n",
             s_turn_diag_error_count);
      good = false;
    }
    if (!good) {
      s_fail_count = s_fail_count + 1;
    }
  }
}

/* ---------------------------------------------------------------------------
 * 前壁合わせだけの試し(--align。2026-12-24)
 * 前・左・右に壁がある区画のまん中から、前後・向きをずらして置き、run_front_align() を呼ぶ。
 * ゆれは、実機に近い 0.1 倍(s_sensor_noise_scale のコメント)。静止摩擦も入れる
 * ------------------------------------------------------------------------- */

#define ALIGN_TEST_X 5
#define ALIGN_TEST_Y 5
#define ALIGN_GOOD_MM 0.8f    /* 終わったときに、まん中からこれより離れていたら失敗 [mm] */
#define ALIGN_GOOD_DEG 0.8f   /* 終わったときに、向きがこれより傾いていたら失敗 [deg] */
#define ALIGN_GOOD_MS 700     /* これより長くかかったら失敗 [ms] */

/* 1 回試して、1 行出す。forward_mm: まん中から前へのずれ、angle_deg: 向きのずれ(左回りが +)。
 * expect_aligned が false なら、動いてよい距離の端であきらめるのが正しい(まん中までは戻れない) */
static void run_align_once(float forward_mm, float angle_deg, float fan_v, bool expect_aligned)
{
  place_at_start();
  s_plant.x_mm = ALIGN_TEST_X * CELL_MM + HALF_CELL_MM;
  s_plant.y_mm = ALIGN_TEST_Y * CELL_MM + HALF_CELL_MM + forward_mm;
  s_plant.heading_rad = (90.0f + angle_deg) * DEG_TO_RAD;
  s_fan_v = fan_v;
  imu_remeasure_offset();
  control_set_wall_control(false);
  control_start();
  run_clear_align_record();
  double start_s = s_time_s;
  bool aligned = run_front_align();
  int used_ms = (s_time_s - start_s) * 1000.0;
  float end_mm = s_plant.y_mm - (ALIGN_TEST_Y * CELL_MM + HALF_CELL_MM);
  float end_deg = s_plant.heading_rad / DEG_TO_RAD - 90.0f;
  control_stop();

  bool good = aligned == expect_aligned && used_ms <= ALIGN_GOOD_MS && fabsf(end_deg) <= ALIGN_GOOD_DEG && !s_failsafe;
  if (expect_aligned && fabsf(end_mm) > ALIGN_GOOD_MM) {
    good = false;
  }
  if (!expect_aligned && run_get_align_limit_count() != 1) {
    good = false;
  }
  const char *result_text = "合った";
  if (!aligned) {
    result_text = "あきらめた";
  }
  const char *good_text = "";
  if (!good) {
    good_text = "  ← 失敗";
    s_fail_count = s_fail_count + 1;
  }
  printf("  ファン %.1fV 始め %+5.1f mm・%+5.1f° → 終わり %+5.2f mm・%+5.2f°、%4d ms、%s%s\n", fan_v, forward_mm, angle_deg, end_mm,
         end_deg, used_ms, result_text, good_text);
}

static void run_align_test(void)
{
  memset(s_true_wall, 0, sizeof(s_true_wall));
  s_true_wall[ALIGN_TEST_X][ALIGN_TEST_Y][DIR_NORTH] = true;
  s_true_wall[ALIGN_TEST_X][ALIGN_TEST_Y + 1][DIR_SOUTH] = true;
  s_true_wall[ALIGN_TEST_X][ALIGN_TEST_Y][DIR_WEST] = true;
  s_true_wall[ALIGN_TEST_X - 1][ALIGN_TEST_Y][DIR_EAST] = true;
  s_true_wall[ALIGN_TEST_X][ALIGN_TEST_Y][DIR_EAST] = true;
  s_true_wall[ALIGN_TEST_X + 1][ALIGN_TEST_Y][DIR_WEST] = true;
  if (s_stick_scale == 0.0f) {
    s_stick_scale = 1.0f;  /* --stick で変えられる */
  }

  printf("■ 前壁合わせ(区画のまん中 = 0mm・0° に直るか。前へのずれが +、左回りが +)\n");
  float fans[2] = {0.0f, SUCTION_SEARCH_VOLTAGE_V};
  for (int i = 0; i < 2; i++) {
    run_align_once(0.0f, 0.0f, fans[i], true);
    run_align_once(-3.0f, 0.0f, fans[i], true);
    run_align_once(3.0f, 0.0f, fans[i], true);
    run_align_once(0.0f, 5.0f, fans[i], true);
    run_align_once(0.0f, -5.0f, fans[i], true);
    run_align_once(-8.0f, 3.0f, fans[i], true);
    run_align_once(4.0f, -3.0f, fans[i], true);
    run_align_once(9.0f, 2.0f, fans[i], false);  /* 後ろへは 5mm までしか下がらない。端で早くあきらめる */
  }
}

/* "1,4,6" のような No. の並びを読む。読めた数を返す */
static int parse_numbers(const char *text, int numbers[], int max_count)
{
  int count = 0;
  int i = 0;
  while (text[i] != '\0' && count < max_count) {
    numbers[count] = atoi(&text[i]);  /* i 文字目から数を読む */
    count = count + 1;
    while (text[i] != '\0' && text[i] != ',') {
      i = i + 1;
    }
    if (text[i] == ',') {
      i = i + 1;
    }
  }
  return count;
}

int main(int argc, char *argv[])
{
  const char *maze_paths[16];
  int maze_count = 0;
  int fast_numbers[FAST_NUMBER_MAX] = {1, 2, 4, 6};
  int fast_count = 4;
  bool align_test = false;
  for (int i = 1; i < argc; i++) {
    if (strcmp(argv[i], "--no-noise") == 0) {
      s_noise = false;
    } else if (strcmp(argv[i], "--align") == 0) {
      align_test = true;
      s_sensor_noise_scale = 0.1f;  /* 実機に近いゆれ(このあとの --sensor-noise で変えられる) */
    } else if (strcmp(argv[i], "--stick") == 0 && i + 1 < argc) {
      s_stick_scale = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--trace") == 0) {
      s_trace = true;
    } else if (strcmp(argv[i], "--motions") == 0) {
      s_print_motions = true;
    } else if (strcmp(argv[i], "--explore") == 0 && i + 1 < argc) {
      s_explore_number = atoi(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--gyro-scale") == 0 && i + 1 < argc) {
      s_gyro_scale = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--gyro-bias-dps") == 0 && i + 1 < argc) {
      s_gyro_bias_dps = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--home-reference") == 0) {
      s_match_reference = false;
    } else if (strcmp(argv[i], "--no-turn-fix") == 0) {
      run_set_turn_heading_fix(false);  /* ctrl/run.c に残るので、このあとの最短走行のどれにも効く */
    } else if (strcmp(argv[i], "--sensor-noise") == 0 && i + 1 < argc) {
      s_sensor_noise_scale = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--no-heading-reset") == 0) {
      run_set_heading_auto_reset(false);  /* ctrl/run.c に残るので、このあとの探索・最短走行のどれにも効く */
    } else if (strcmp(argv[i], "--sensor-scale") == 0 && i + 1 < argc) {
      s_sensor_scale = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--front-drift") == 0 && i + 2 < argc) {
      s_front_left_drift = atof(argv[i + 1]);
      s_front_right_drift = atof(argv[i + 2]);
      i = i + 2;
    } else if (strcmp(argv[i], "--side-drift") == 0 && i + 2 < argc) {
      s_left_drift = atof(argv[i + 1]);
      s_right_drift = atof(argv[i + 2]);
      i = i + 2;
    } else if (strcmp(argv[i], "--tire-scale") == 0 && i + 1 < argc) {
      s_tire_scale = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--battery-v") == 0 && i + 1 < argc) {
      s_battery_v = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--mass-scale") == 0 && i + 1 < argc) {
      s_mass_scale = atof(argv[i + 1]);
      i++;
    } else if (strcmp(argv[i], "--csv") == 0 && i + 1 < argc) {
      s_csv_prefix = argv[i + 1];
      i++;
    } else if (strcmp(argv[i], "--fast") == 0 && i + 1 < argc) {
      fast_count = parse_numbers(argv[i + 1], fast_numbers, FAST_NUMBER_MAX);
      i++;
    } else if (strcmp(argv[i], "--inductance-uH") == 0 && i + 1 < argc) {
      s_inductance_h = atof(argv[i + 1]) * 1e-6f;
      i++;
    } else if (strcmp(argv[i], "--friction-scale") == 0 && i + 1 < argc) {
      s_friction_n = s_friction_n * atof(argv[i + 1]);
      i++;
    } else if (maze_count < 16) {
      maze_paths[maze_count] = argv[i];
      maze_count = maze_count + 1;
    }
  }
  if (maze_count == 0) {
    maze_paths[0] = "mazes/maze16_center2x2.txt";
    maze_paths[1] = "mazes/maze16_offset3x3.txt";
    maze_paths[2] = "mazes/maze16_turn_start.txt";  /* スタートですぐ曲がり、後距離で速くなる経路(2026-12-25) */
    maze_count = 3;
  }
  build_value_tables();
  if (s_match_reference) {
    /* 会場で合わせたとき(モード7 No.3・4)と同じ: 区画のまん中(壁まで 84mm)での、そのままの値を目標にする */
    wall_reference_t reference;
    reference.is_set = true;
    /* 目標のほうを倍率で割ると、あとから今の値だけがその倍率で変わったのと同じになる */
    reference.left = value_of_mm(3, WALL_DIST_CENTER_MM) * s_sensor_scale / s_left_drift;
    reference.right = value_of_mm(2, WALL_DIST_CENTER_MM) * s_sensor_scale / s_right_drift;
    wall_ctrl_set_wall_reference(reference);
    front_reference_t front_reference;
    front_reference.is_set = true;
    front_reference.front_left = value_of_mm(1, WALL_DIST_CENTER_MM) * s_sensor_scale / s_front_left_drift;
    front_reference.front_right = value_of_mm(4, WALL_DIST_CENTER_MM) * s_sensor_scale / s_front_right_drift;
    wall_ctrl_set_front_reference(front_reference);
    printf("横の壁の補正の目標: 左 %.0f・右 %.0f(区画のまん中の値。--home-reference で家の値 %d・%d)\n", reference.left,
           reference.right, WALL_HOME_CENTER_LEFT, WALL_HOME_CENTER_RIGHT);
  }
  if (align_test) {
    run_align_test();
    maze_count = 0;  /* 迷路は走らせない */
  }
  for (int i = 0; i < maze_count; i++) {
    run_maze(maze_paths[i], fast_numbers, fast_count);
  }
  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗 %d 件\n", s_fail_count);
  return 1;
}
