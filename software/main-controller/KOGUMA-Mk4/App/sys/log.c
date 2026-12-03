/*
 * log.c
 * ログ: 走っているあいだの機体の状態を記録し、あとで PC へ出す。ToraNeko.Mk3 の App/sys/log.c から(2026-11-28)
 * 何を取るか・列の中身は docs/log.md。
 *
 * ■ 持ち方(ToraNeko・KOGUMA と同じ考え)
 * RAM を減らすため、走った距離のほかは、単位を決めた 2 バイトの整数(int16)にして持つ
 * (例: 角速度は 0.1 deg/s 単位。12.34 deg/s なら 123)。出すときに元の単位に戻す。
 *
 * ■ 置き場所と、直前をいつも残す(MK4)
 * 4 つの種類(run・tune・current・sensor)は、同じ 256KB の場所 s_area(SRAM3)を使う。1 回にどれか 1 つ。
 * 1 行の大きさは種類で違うので、s_area をバイトの並びとして持ち、行の番号 × 1 行の大きさ の所に memcpy で写す
 * (memcpy は「決めたバイト数を、そのまま写す」関数)。
 * いっぱいになったら、いちばん古い行から上書きしていく(輪のように使う)。
 *   - s_write_row: 次に書く行の番号。最後(s_capacity)まで来たら 0 に戻す
 *   - s_count    : 書いた行の数(s_capacity まで)
 *   - 出すときは、いちばん古い行(まだ一周していなければ 0、一周していれば s_write_row)から順に出す
 *
 * ■ 割り込みとの受け渡し(ToraNeko と同じ)
 * log_record() は 4kHz の処理、log_record_current() は 20kHz の処理の割り込みの中から呼ぶ。
 * log_start()・log_stop()・log_print() は普通の処理から呼ぶ。両方から読み書きする変数には volatile を付ける。
 *   - log_start() は、ほかの変数を全部書いてから、最後に s_recording を true にする
 *   - log_print() は、log_stop() のあと(記録していないとき)に呼ぶ
 *
 * ■ Flash に残す(log_save_to_flash()。走り終わったら sys/mode.c が呼ぶ)
 * 電源を切っても見られるように、最後のログと探索の判断のログを Flash(バンク 2。drv/flash_memory.h)に写す。
 * 電源を入れたら log_load_from_flash() で RAM に戻す(get log でまた出せる)。形:
 *   ログ: 先頭の 32 バイトが見出し(目印・種類・行数・次に書く行・間隔・何回に 1 行・確かめの数)、32 バイト目から RAM の中身そのまま
 *   探索の判断: 先頭の 16 バイトが見出し(目印・行数・確かめの数)、16 バイト目から行の並びそのまま
 * 見出しは最後に書く(書いている途中で電源が切れたら、目印がないので読まない)。確かめの数は、中身のバイトを全部足したもの。
 *
 * ■ 出力の形(ビューア software/viewer/viewer.html で読める。KOGUMA・ToraNeko と同じ形に kind を足した)
 *   #BEGIN LOG kind=種類 dt=間隔[s] n=行数 div=間隔[ms] full=一周したか(1/0)
 *   列名の行
 *   値の行(CSV)
 *   #END LOG
 */
#include "sys/log.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "config/memory_place.h"
#include "config/robot_params.h"
#include "ctrl/current_ctrl.h"
#include "ctrl/odometry.h"
#include "ctrl/wall_ctrl.h"
#include "drv/current.h"
#include "drv/flash_memory.h"
#include "drv/imu.h"
#include "drv/timebase.h"
#include "drv/uart.h"
#include "drv/wall.h"
#include "sys/params.h"
#include "sys/output.h"

#define LOG_AREA_BYTES (256 * 1024)  /* ログの場所の大きさ [バイト] */

/* 値を int16 にするときに掛ける数 */
#define SCALE_SPEED 1.0f    /* 速度: 1 mm/s */
#define SCALE_ACCEL 0.1f    /* 加速度: 10 mm/s²(±327000 mm/s² まで入る) */
#define SCALE_OMEGA 10.0f   /* 角速度: 0.1 deg/s、角度: 0.1 deg */
#define SCALE_DIST  10.0f   /* 壁までの距離: 0.1 mm */
#define SCALE_ERROR 10.0f   /* 横壁制御の誤差: 0.1 */
#define SCALE_DUTY  1000.0f /* duty: 0.1 %(±1000) */
#define SCALE_BATT  1000.0f /* 電池: 1 mV */

/* 1 行の長さの上限 [文字]。出す前に、UART の送信待ちバッファにこれだけの空きができるのを待つ */
#define LINE_LENGTH_MAX 300

/* run・tune の 1 行(64 バイト。列は docs/log.md の 2 章) */
typedef struct {
  float distance_mm;       /* x: 記録を始めてから走った距離 [mm] */
  int16_t speed;           /* v [1 mm/s] */
  int16_t speed_target;    /* v_target [1 mm/s] */
  int16_t accel;           /* a [10 mm/s²] */
  int16_t accel_target;    /* a_target [10 mm/s²] */
  int16_t speed_left;      /* v_L [1 mm/s] */
  int16_t speed_right;     /* v_R [1 mm/s] */
  int16_t omega;           /* w [0.1 deg/s] */
  int16_t omega_target;    /* w_target [0.1 deg/s] */
  int16_t angle;           /* angle [0.1 deg] */
  int16_t angle_target;    /* angle_target [0.1 deg] */
  int16_t current_target_left;   /* i_L_target [mA] */
  int16_t current_target_right;  /* i_R_target [mA] */
  int16_t current_left;    /* i_L [mA] */
  int16_t current_right;   /* i_R [mA] */
  int16_t duty_left;       /* duty_L [0.1 %] */
  int16_t duty_right;      /* duty_R [0.1 %] */
  int16_t battery;         /* batt [mV] */
  int16_t sensor_fl;       /* s_FL */
  int16_t sensor_l;        /* s_L */
  int16_t sensor_r;        /* s_R */
  int16_t sensor_fr;       /* s_FR */
  int16_t dist_left;       /* dist_L [0.1 mm] */
  int16_t dist_right;      /* dist_R [0.1 mm] */
  int16_t dist_front;      /* dist_F [0.1 mm] */
  int16_t wall_error;      /* wall_err [0.1] */
  int16_t wall_out;        /* wall_out [0.1 deg/s] */
  int16_t fan_current;     /* fan_i [mA] */
  int8_t wall_used;        /* wall */
  int8_t phase;            /* phase */
  int8_t flags;            /* flags */
} run_row_t;

/* current の 1 行(18 バイト。docs/log.md の 3 章) */
typedef struct {
  int16_t current_target_left;   /* i_L_target [mA] */
  int16_t current_left;          /* i_L [mA] */
  int16_t current_target_right;  /* i_R_target [mA] */
  int16_t current_right;         /* i_R [mA] */
  int16_t duty_left;             /* duty_L [0.1 %] */
  int16_t duty_right;            /* duty_R [0.1 %] */
  int16_t battery;               /* batt [mV] */
  int16_t speed_left;            /* v_L [1 mm/s] */
  int16_t speed_right;           /* v_R [1 mm/s] */
} current_row_t;

/* sensor の 1 行(28 バイト。docs/log.md の 4 章) */
typedef struct {
  int16_t off[4];          /* 消灯: FL・L・R・FR */
  int16_t on_fl;           /* 組A を点けたときの FL */
  int16_t on_r;            /* 組A を点けたときの R */
  int16_t on_l;            /* 組B を点けたときの L */
  int16_t on_fr;           /* 組B を点けたときの FR */
  int16_t extra[4];        /* 順番 3: FL・L・R・FR */
  int16_t distance;        /* x [0.1 mm](記録を始めてから) */
  int16_t angle;           /* angle [0.1 deg] */
} sensor_row_t;

static uint8_t s_area[LOG_AREA_BYTES] SRAM3_DATA;

/* 探索の判断の 1 行(24 バイト。docs/log.md の 5 章) */
typedef struct {
  uint32_t time_ms;        /* t_ms: 探索の始めからの時刻 [ms] */
  int16_t sensor[4];       /* s_FL・s_L・s_R・s_FR */
  uint16_t calc_us;        /* calc_us: 行き先の計算にかかった時間 [µs](65535 で頭打ち) */
  int16_t speed;           /* v: そのときの速度 [mm/s] */
  int8_t x;                /* cell_x */
  int8_t y;                /* cell_y */
  int8_t dir;              /* dir(0 北、1 東、2 南、3 西) */
  int8_t walls[3];         /* wall_F・wall_L・wall_R(1 あり、0 なし) */
  int8_t action;           /* action(0 直進、1 左、2 右、3 反転、4 止まる、5 既知区間をまとめて走る) */
  int8_t reserved;         /* そろえるための空き */
} explore_row_t;

/* 探索の判断の行の場所。s_area と同じく、バイトの並びとして持ち、行の番号 × 24 の所に memcpy で写す */
static uint8_t s_explore_area[LOG_EXPLORE_ROW_MAX * sizeof(explore_row_t)] SRAM3_DATA;
static int s_explore_count = 0;           /* 書いた行の数(いっぱいになったら、それより先は残さない) */
static uint32_t s_explore_start_ms = 0;   /* 探索を始めた時刻 [ms] */

/* 割り込み(log_record など)と普通の処理の両方から使う変数 */
static volatile bool s_recording = false;         /* 記録中か */
static volatile log_kind_t s_kind = LOG_KIND_RUN; /* 次に取る(今取っている)種類 */
static volatile log_kind_t s_recorded_kind = LOG_KIND_RUN;  /* 記録してある種類 */
static volatile int s_row_bytes = sizeof(run_row_t);        /* 1 行の大きさ [バイト] */
static volatile int s_capacity = LOG_AREA_BYTES / sizeof(run_row_t);  /* 入る行の数 */
static volatile int s_write_row = 0;              /* 次に書く行の番号 */
static volatile int s_count = 0;                  /* 書いた行の数 */
static bool s_run_log_is_new = false;     /* log_start() してから、まだ Flash に残していない(メインの処理だけが使う) */
static bool s_explore_log_is_new = false; /* 同じく、探索の判断のログ */
static volatile int s_interval_ms = 1;            /* 何 ms ごとに 1 行残すか(run だけ) */
static volatile int s_periods_per_row = 4;        /* 何回の 4kHz の処理ごとに 1 行残すか */
static volatile int s_period_count = 0;           /* 前に残してから、何回呼ばれたか */
static volatile float s_start_distance_mm = 0.0f; /* 記録を始めたときの距離 [mm] */
static volatile bool s_first_row = true;          /* 次が最初の行か */

/* 次に取るログの種類を決める(記録していないときに呼ぶ。docs/log.md の 6 章の log <種類>) */
void log_set_kind(log_kind_t kind)
{
  s_kind = kind;
}

/* 次に取るログの種類 */
log_kind_t log_get_kind(void)
{
  return s_kind;
}

/* 種類の名前(出力の kind=) */
const char *log_get_kind_name(log_kind_t kind)
{
  if (kind == LOG_KIND_TUNE) {
    return "tune";
  }
  if (kind == LOG_KIND_CURRENT) {
    return "current";
  }
  if (kind == LOG_KIND_SENSOR) {
    return "sensor";
  }
  return "run";
}

/* 名前で種類を決める(コマンドの log <種類>)。知らない名前なら false */
bool log_set_kind_by_name(const char *name)
{
  if (strcmp(name, "run") == 0) {
    log_set_kind(LOG_KIND_RUN);
  } else if (strcmp(name, "tune") == 0) {
    log_set_kind(LOG_KIND_TUNE);
  } else if (strcmp(name, "current") == 0) {
    log_set_kind(LOG_KIND_CURRENT);
  } else if (strcmp(name, "sensor") == 0) {
    log_set_kind(LOG_KIND_SENSOR);
  } else {
    return false;
  }
  return true;
}

/* 種類 kind の 1 行の大きさ [バイト] */
static int row_bytes_of(log_kind_t kind)
{
  if (kind == LOG_KIND_CURRENT) {
    return sizeof(current_row_t);
  }
  if (kind == LOG_KIND_SENSOR) {
    return sizeof(sensor_row_t);
  }
  return sizeof(run_row_t);
}

/* 記録を始める。run なら interval_ms [ms] ごとに 1 行残す(コマンドの log div で決めた間隔があれば、そちら)(4kHz の処理の何回ぶんかに直す。1ms = 4 回)。
 * tune・current・sensor は毎回残す(interval_ms は使わない)。前のログは消える */
void log_start(int interval_ms)
{
  s_recording = false;
  s_run_log_is_new = true;  /* Flash にまだ残していない新しいログ(log_save_to_flash() で false に戻る) */

  /* コマンドの log div <ms> で間隔を決めてあれば、それを使う(sys/params.c の log.div_ms。0 なら走り方ごとの間隔) */
  int div_ms = (int)params_get(PARAM_LOG_DIV_MS);
  if (div_ms >= 1) {
    interval_ms = div_ms;
  }
  if (interval_ms < 1) {
    interval_ms = 1;
  }
  int periods = interval_ms * CTRL_FREQ_HZ / 1000;
  if (periods < 1) {
    periods = 1;
  }
  if (s_kind != LOG_KIND_RUN) {
    periods = 1;
  }
  s_interval_ms = interval_ms;
  s_periods_per_row = periods;
  s_period_count = periods - 1;  /* 最初に呼ばれたときに 1 行目を残す */
  s_recorded_kind = s_kind;
  s_row_bytes = row_bytes_of(s_kind);
  s_capacity = LOG_AREA_BYTES / s_row_bytes;
  s_write_row = 0;
  s_count = 0;
  s_first_row = true;

  s_recording = true;  /* 最後に記録中にする */
}

/* value × scale を四捨五入して、2 バイトの整数にする。入りきらない値は、入る値の端にそろえる */
static int16_t to_int16(float value, float scale)
{
  float scaled = value * scale;
  if (scaled > 32767.0f) {
    scaled = 32767.0f;
  }
  if (scaled < -32767.0f) {
    scaled = -32767.0f;
  }
  /* (int16_t) は、小数を切り捨てて整数にする。0.5 を足して(負なら引いて)から切り捨てると四捨五入になる */
  if (scaled >= 0.0f) {
    return (int16_t)(scaled + 0.5f);
  }
  return (int16_t)(scaled - 0.5f);
}

/* 1 行ぶんのデータ(row_bytes バイト)を、次の行の場所に写して、次へ進める(いっぱいなら古い行の上に書く) */
static void store_row(const void *row, int row_bytes)
{
  memcpy(&s_area[s_write_row * row_bytes], row, row_bytes);
  s_write_row = s_write_row + 1;
  if (s_write_row >= s_capacity) {
    s_write_row = 0;
  }
  if (s_count < s_capacity) {
    s_count = s_count + 1;
  }
}

/* run・tune の今の値を記録する。4kHz の処理から毎回呼ぶ(ctrl/control.c)。間隔の回数に 1 回だけ、1 行残す */
void log_record(log_values_t values)
{
  if (!s_recording) {
    return;
  }
  if (s_recorded_kind != LOG_KIND_RUN && s_recorded_kind != LOG_KIND_TUNE) {
    return;
  }

  /* 間隔の回数に 1 回だけ残す */
  s_period_count = s_period_count + 1;
  if (s_period_count < s_periods_per_row) {
    return;
  }
  s_period_count = 0;

  if (s_first_row) {
    s_start_distance_mm = values.distance_mm;
    s_first_row = false;
  }
  run_row_t row;
  row.distance_mm = values.distance_mm - s_start_distance_mm;
  row.speed = to_int16(values.speed_mm_s, SCALE_SPEED);
  row.speed_target = to_int16(values.speed_target_mm_s, SCALE_SPEED);
  row.accel = to_int16(values.accel_mm_s2, SCALE_ACCEL);
  row.accel_target = to_int16(values.accel_target_mm_s2, SCALE_ACCEL);
  row.speed_left = to_int16(values.speed_left_mm_s, SCALE_SPEED);
  row.speed_right = to_int16(values.speed_right_mm_s, SCALE_SPEED);
  row.omega = to_int16(values.omega_deg_s, SCALE_OMEGA);
  row.omega_target = to_int16(values.omega_target_deg_s, SCALE_OMEGA);
  row.angle = to_int16(values.angle_deg, SCALE_OMEGA);
  row.angle_target = to_int16(values.angle_target_deg, SCALE_OMEGA);
  row.current_target_left = to_int16(values.current_target_left_mA, 1.0f);
  row.current_target_right = to_int16(values.current_target_right_mA, 1.0f);
  row.current_left = to_int16(values.current_left_mA, 1.0f);
  row.current_right = to_int16(values.current_right_mA, 1.0f);
  row.duty_left = to_int16(values.duty_left, SCALE_DUTY);
  row.duty_right = to_int16(values.duty_right, SCALE_DUTY);
  row.battery = to_int16(values.battery_v, SCALE_BATT);
  row.sensor_fl = to_int16((float)values.sensor_fl, 1.0f);
  row.sensor_l = to_int16((float)values.sensor_l, 1.0f);
  row.sensor_r = to_int16((float)values.sensor_r, 1.0f);
  row.sensor_fr = to_int16((float)values.sensor_fr, 1.0f);
  row.dist_left = to_int16(values.wall_dist_left_mm, SCALE_DIST);
  row.dist_right = to_int16(values.wall_dist_right_mm, SCALE_DIST);
  row.dist_front = to_int16(values.wall_dist_front_mm, SCALE_DIST);
  row.wall_error = to_int16(values.wall_error, SCALE_ERROR);
  row.wall_out = to_int16(values.wall_out_deg_s, SCALE_OMEGA);
  row.fan_current = to_int16(values.fan_current_mA, 1.0f);
  row.wall_used = (int8_t)values.wall_used;
  row.phase = (int8_t)values.phase;
  row.flags = (int8_t)values.flags;
  store_row(&row, sizeof(run_row_t));
}

/* sensor の値を記録する。4kHz の処理から毎回呼ぶ(sys/scheduler.c)。sensor を取っているときだけ */
void log_record_fast(void)
{
  if (!s_recording || s_recorded_kind != LOG_KIND_SENSOR) {
    return;
  }
  if (s_first_row) {
    s_start_distance_mm = odometry_get_distance_mm();
    s_first_row = false;
  }
  sensor_row_t row;
  /* 受光の番号は 1 = FL、2 = R、3 = L、4 = FR(drv/wall.h)。列は FL・L・R・FR の順に並べる */
  row.off[0] = wall_get_dark(1);
  row.off[1] = wall_get_dark(3);
  row.off[2] = wall_get_dark(2);
  row.off[3] = wall_get_dark(4);
  row.on_fl = wall_get_lit(1);
  row.on_r = wall_get_lit(2);
  row.on_l = wall_get_lit(3);
  row.on_fr = wall_get_lit(4);
  /* x3 の列(前の、点けない順番 3)は、2026-11-30 に発光を 1 個ずつにして順番がなくなったので 0。列はビューアのために残す */
  row.extra[0] = 0;
  row.extra[1] = 0;
  row.extra[2] = 0;
  row.extra[3] = 0;
  row.distance = to_int16(odometry_get_distance_mm() - s_start_distance_mm, SCALE_DIST);
  row.angle = to_int16(imu_get_angle_deg(), SCALE_OMEGA);
  store_row(&row, sizeof(sensor_row_t));
}

/* current の値を記録する。20kHz の処理から毎回呼ぶ(sys/scheduler.c)。current を取っているときだけ */
void log_record_current(void)
{
  if (!s_recording || s_recorded_kind != LOG_KIND_CURRENT) {
    return;
  }
  current_row_t row;
  row.current_target_left = to_int16(current_ctrl_get_left_target_mA(), 1.0f);
  row.current_left = to_int16(current_get_left_mA(), 1.0f);
  row.current_target_right = to_int16(current_ctrl_get_right_target_mA(), 1.0f);
  row.current_right = to_int16(current_get_right_mA(), 1.0f);
  row.duty_left = to_int16(current_ctrl_get_left_duty(), SCALE_DUTY);
  row.duty_right = to_int16(current_ctrl_get_right_duty(), SCALE_DUTY);
  row.battery = to_int16(current_get_battery_v(), SCALE_BATT);
  row.speed_left = to_int16(odometry_get_left_speed_mm_s(), SCALE_SPEED);
  row.speed_right = to_int16(odometry_get_right_speed_mm_s(), SCALE_SPEED);
  store_row(&row, sizeof(current_row_t));
}

/* 記録をやめる(記録した行は残る) */
void log_stop(void)
{
  s_recording = false;
}

/* 記録した行があるか */
bool log_has_data(void)
{
  if (s_count > 0) {
    return true;
  }
  return false;
}

/* 一周して、古い行を上書きしたか(直前の s_count 行だけが残っている) */
bool log_is_full(void)
{
  if (s_count >= s_capacity) {
    return true;
  }
  return false;
}

/* 記録した行数 */
int log_get_count(void)
{
  return s_count;
}

/* 古いほうから i 番目(0 から)の行の、場所の行の番号 */
static int stored_row_of(int i)
{
  int oldest = 0;
  if (s_count >= s_capacity) {
    oldest = s_write_row;  /* 一周していれば、次に書く所がいちばん古い */
  }
  int row = oldest + i;
  if (row >= s_capacity) {
    row = row - s_capacity;
  }
  return row;
}

/* run・tune の 1 行を、元の単位に戻して出す。time_s はその行の時刻 [s] */
static void print_run_row(int i, float time_s)
{
  run_row_t row;
  memcpy(&row, &s_area[stored_row_of(i) * sizeof(run_row_t)], sizeof(run_row_t));
  printf("%.4f,%.1f,%d,%d,%.0f,%.0f,%d,%d,%.1f,%.1f,%.1f,%.1f,%d,%d,%d,%d,%.1f,%.1f,%.3f,%d,%d,%d,%d,%.1f,%.1f,%.1f,%.1f,%.1f,%d,%d,%d,%d\r\n",
         time_s, row.distance_mm, row.speed, row.speed_target,
         row.accel / SCALE_ACCEL, row.accel_target / SCALE_ACCEL,
         row.speed_left, row.speed_right,
         row.omega / SCALE_OMEGA, row.omega_target / SCALE_OMEGA,
         row.angle / SCALE_OMEGA, row.angle_target / SCALE_OMEGA,
         row.current_target_left, row.current_target_right, row.current_left, row.current_right,
         row.duty_left / 10.0f, row.duty_right / 10.0f,  /* 0.1 % → % */
         row.battery / SCALE_BATT,
         row.sensor_fl, row.sensor_l, row.sensor_r, row.sensor_fr,
         row.dist_left / SCALE_DIST, row.dist_right / SCALE_DIST, row.dist_front / SCALE_DIST,
         row.wall_error / SCALE_ERROR, row.wall_out / SCALE_OMEGA,
         row.fan_current, row.wall_used, row.phase, row.flags);
}

/* current の 1 行を出す */
static void print_current_row(int i, float time_s)
{
  current_row_t row;
  memcpy(&row, &s_area[stored_row_of(i) * sizeof(current_row_t)], sizeof(current_row_t));
  printf("%.5f,%d,%d,%d,%d,%.1f,%.1f,%.3f,%d,%d\r\n",
         time_s, row.current_target_left, row.current_left, row.current_target_right, row.current_right,
         row.duty_left / 10.0f, row.duty_right / 10.0f, row.battery / SCALE_BATT,
         row.speed_left, row.speed_right);
}

/* sensor の 1 行を出す */
static void print_sensor_row(int i, float time_s)
{
  sensor_row_t row;
  memcpy(&row, &s_area[stored_row_of(i) * sizeof(sensor_row_t)], sizeof(sensor_row_t));
  printf("%.5f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.1f,%.1f\r\n",
         time_s, row.off[0], row.off[1], row.off[2], row.off[3],
         row.on_fl, row.on_r, row.on_l, row.on_fr,
         row.extra[0], row.extra[1], row.extra[2], row.extra[3],
         row.distance / SCALE_DIST, row.angle / SCALE_OMEGA);
}

/* 1 行の間隔 [s] */
static float row_interval_s(void)
{
  if (s_recorded_kind == LOG_KIND_RUN) {
    return s_interval_ms / 1000.0f;
  }
  if (s_recorded_kind == LOG_KIND_CURRENT) {
    return CURRENT_CTRL_PERIOD_S;
  }
  return CTRL_PERIOD_S;
}

/* 列の名前の行を出す */
static void print_header(void)
{
  if (s_recorded_kind == LOG_KIND_CURRENT) {
    printf("t,i_L_target,i_L,i_R_target,i_R,duty_L,duty_R,batt,v_L,v_R\r\n");
  } else if (s_recorded_kind == LOG_KIND_SENSOR) {
    printf("t,off_FL,off_L,off_R,off_FR,on_FL,on_R,on_L,on_FR,x3_FL,x3_L,x3_R,x3_FR,x,angle\r\n");
  } else {
    printf("t,x,v,v_target,a,a_target,v_L,v_R,w,w_target,angle,angle_target,i_L_target,i_R_target,i_L,i_R,"
           "duty_L,duty_R,batt,s_FL,s_L,s_R,s_FR,dist_L,dist_R,dist_F,wall_err,wall_out,fan_i,wall,phase,flags\r\n");
  }
}

/* 記録したログを、ビューアで読める形で出す(記録していないときに呼ぶ)。
 * 1 行ずつ、UART の送信待ちバッファに空きができるのを待ってから出す(一杯になって文字を捨てないように) */
void log_print(void)
{
  int count = s_count;
  int full = 0;
  if (log_is_full()) {
    full = 1;
  }
  float interval_s = row_interval_s();
  int div = 1;  /* 何 ms ごとに 1 行か(ToraNeko と同じ div=。run だけ。ほかは毎回なので 1) */
  if (s_recorded_kind == LOG_KIND_RUN) {
    div = s_interval_ms;
  }

  uart_wait_free(LINE_LENGTH_MAX);
  printf("\r\n#BEGIN LOG kind=%s dt=%.5f n=%d div=%d full=%d\r\n",
         log_get_kind_name(s_recorded_kind), interval_s, count, div, full);
  output_block_start();
  uart_wait_free(LINE_LENGTH_MAX);
  print_header();

  for (int i = 0; i < count; i++) {
    uart_wait_free(LINE_LENGTH_MAX);
    if (s_recorded_kind == LOG_KIND_CURRENT) {
      print_current_row(i, i * interval_s);
    } else if (s_recorded_kind == LOG_KIND_SENSOR) {
      print_sensor_row(i, i * interval_s);
    } else {
      print_run_row(i, i * interval_s);
    }
  }

  output_block_end("LOG");
}

/* 探索の判断のログを最初から取る(探索の始めに sys/explore.c が呼ぶ) */
void log_explore_start(void)
{
  s_explore_count = 0;
  s_explore_log_is_new = true;
  s_explore_start_ms = timebase_get_ms();
}

/* bool を 0・1 にする */
static int8_t bool_to_int8(bool value)
{
  if (value) {
    return 1;
  }
  return 0;
}

/* 探索の判断を 1 行残す(区画で動きを決めるたびに sys/explore.c が呼ぶ。メインの処理の中)。
 * 壁センサの値と速さは、ここで今の値を読む。2000 行(2000 区画)でいっぱいになったら、それより先は残さない */
void log_record_explore(int x, int y, int dir, bool wall_front, bool wall_left, bool wall_right, int action, uint32_t calc_us)
{
  if (s_explore_count >= LOG_EXPLORE_ROW_MAX) {
    return;
  }
  explore_row_t row;
  row.time_ms = timebase_get_ms() - s_explore_start_ms;
  row.sensor[0] = to_int16((float)wall_ctrl_get_front_left(), 1.0f);
  row.sensor[1] = to_int16((float)wall_ctrl_get_left(), 1.0f);
  row.sensor[2] = to_int16((float)wall_ctrl_get_right(), 1.0f);
  row.sensor[3] = to_int16((float)wall_ctrl_get_front_right(), 1.0f);
  if (calc_us > 65535) {
    calc_us = 65535;
  }
  row.calc_us = (uint16_t)calc_us;
  row.speed = to_int16(odometry_get_speed_mm_s(), SCALE_SPEED);
  row.x = (int8_t)x;
  row.y = (int8_t)y;
  row.dir = (int8_t)dir;
  row.walls[0] = bool_to_int8(wall_front);
  row.walls[1] = bool_to_int8(wall_left);
  row.walls[2] = bool_to_int8(wall_right);
  row.action = (int8_t)action;
  row.reserved = 0;
  memcpy(&s_explore_area[s_explore_count * sizeof(explore_row_t)], &row, sizeof(row));
  s_explore_count = s_explore_count + 1;
}

/* 探索の判断のログの行数 */
int log_get_explore_count(void)
{
  return s_explore_count;
}

/* 探索の判断のログを、ビューアで読める形で出す(docs/log.md の 5 章)。
 *   #BEGIN EXPLORE n=行数
 *   列名の行
 *   値の行(CSV)
 *   #END EXPLORE */
void log_print_explore(void)
{
  uart_wait_free(LINE_LENGTH_MAX);
  printf("\r\n#BEGIN EXPLORE n=%d\r\n", s_explore_count);
  output_block_start();
  uart_wait_free(LINE_LENGTH_MAX);
  printf("t_ms,cell_x,cell_y,dir,wall_F,wall_L,wall_R,s_FL,s_L,s_R,s_FR,action,calc_us,v\r\n");
  for (int i = 0; i < s_explore_count; i++) {
    explore_row_t row;
    memcpy(&row, &s_explore_area[i * sizeof(explore_row_t)], sizeof(row));
    unsigned long time_ms = row.time_ms;  /* PC のテストでも %lu で出せるように、unsigned long の変数に入れる */
    uart_wait_free(LINE_LENGTH_MAX);
    printf("%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%u,%d\r\n",
           time_ms, row.x, row.y, row.dir, row.walls[0], row.walls[1], row.walls[2],
           row.sensor[0], row.sensor[1], row.sensor[2], row.sensor[3], row.action, row.calc_us, row.speed);
  }
  output_block_end("EXPLORE");
}

/* ---------------------------------------------------------------------------
 * Flash に残す・戻す
 * ------------------------------------------------------------------------- */

#define LOG_FLASH_MARK 0x4C4F4731      /* ログを残した目印("LOG1") */
#define EXPLORE_FLASH_MARK 0x45584C31  /* 探索の判断を残した目印("EXL1") */
#define LOG_HEADER_BYTES 32
#define EXPLORE_HEADER_BYTES 16

/* ログの見出し(32 バイト) */
typedef struct {
  uint32_t mark;
  uint32_t kind;
  uint32_t count;
  uint32_t write_row;
  uint32_t interval_ms;
  uint32_t periods_per_row;
  uint32_t checksum;
  uint32_t reserved;
} log_flash_header_t;

/* 探索の判断の見出し(16 バイト) */
typedef struct {
  uint32_t mark;
  uint32_t count;
  uint32_t checksum;
  uint32_t reserved;
} explore_flash_header_t;

/* data の length バイトを全部足した数(確かめの数) */
static uint32_t byte_sum(const uint8_t data[], uint32_t length)
{
  uint32_t sum = 0;
  for (uint32_t i = 0; i < length; i++) {
    sum = sum + data[i];
  }
  return sum;
}

/* data の length バイトを、block の offset バイト目から 16 バイトずつ書く(最後の半端は 0xFF で埋める)。うまくいったら true */
static bool write_bytes(flash_block_t block, uint32_t offset, const uint8_t data[], uint32_t length)
{
  uint8_t chunk[16];
  for (uint32_t done = 0; done < length; done = done + 16) {
    uint32_t size = length - done;
    if (size > 16) {
      size = 16;
    }
    memset(chunk, 0xFF, sizeof(chunk));
    memcpy(chunk, &data[done], size);
    if (!flash_memory_write_block16(block, offset + done, chunk)) {
      return false;
    }
  }
  return true;
}

/* 今 RAM にあるログの、使っているバイトの数 */
static uint32_t used_log_bytes(void)
{
  return (uint32_t)s_count * (uint32_t)s_row_bytes;
}

/* 最後のログと探索の判断のログを Flash に残す(止まっているときに呼ぶ。約 1〜2 秒)。うまくいったら true */
bool log_save_to_flash(void)
{
  log_stop();  /* 写しているあいだに中身が変わらないように、記録を止める */
  /* 新しく取ったものだけを書く。前と同じもの(電源を入れたときに Flash から戻したもの)は書き直さない
   * (書き直すと、ログを取らないモードのたびに、Flash を 39 セクタ消すことになる。2026-11-29) */
  bool log_ok = true;
  bool explore_ok = true;
  if (s_count > 0 && s_run_log_is_new) {
    /* 一周していれば、場所の全部(s_capacity 行)を写す */
    uint32_t length = used_log_bytes();
    log_flash_header_t header = {0};
    header.mark = LOG_FLASH_MARK;
    header.kind = (uint32_t)s_recorded_kind;
    header.count = (uint32_t)s_count;
    header.write_row = (uint32_t)s_write_row;
    header.interval_ms = (uint32_t)s_interval_ms;
    header.periods_per_row = (uint32_t)s_periods_per_row;
    header.checksum = byte_sum(s_area, length);
    uint8_t header_bytes[LOG_HEADER_BYTES];
    memcpy(header_bytes, &header, sizeof(header));  /* 見出しを、バイトの並びにする */
    log_ok = flash_memory_erase_block(FLASH_BLOCK_LOG)
             && write_bytes(FLASH_BLOCK_LOG, LOG_HEADER_BYTES, s_area, length)
             && write_bytes(FLASH_BLOCK_LOG, 0, header_bytes, LOG_HEADER_BYTES);
    s_run_log_is_new = false;
  }
  if (s_explore_count > 0 && s_explore_log_is_new) {
    uint32_t length = (uint32_t)s_explore_count * sizeof(explore_row_t);
    explore_flash_header_t header = {0};
    header.mark = EXPLORE_FLASH_MARK;
    header.count = (uint32_t)s_explore_count;
    header.checksum = byte_sum(s_explore_area, length);
    uint8_t header_bytes[EXPLORE_HEADER_BYTES];
    memcpy(header_bytes, &header, sizeof(header));
    /* 走行ログを書けなかったときも、探索の判断のログは書く(前は書かずに、古いものが Flash に残っていた) */
    explore_ok = flash_memory_erase_block(FLASH_BLOCK_EXPLORE)
                 && write_bytes(FLASH_BLOCK_EXPLORE, EXPLORE_HEADER_BYTES, s_explore_area, length)
                 && write_bytes(FLASH_BLOCK_EXPLORE, 0, header_bytes, EXPLORE_HEADER_BYTES);
    s_explore_log_is_new = false;
  }
  return log_ok && explore_ok;
}

/* log_start() してから、まだ Flash に残していない走行ログがあれば true(走り終わったあとに sys/mode.c が見る) */
bool log_is_run_log_new(void)
{
  if (s_count > 0 && s_run_log_is_new) {
    return true;
  }
  return false;
}

/* 同じく、探索の判断のログ */
bool log_is_explore_log_new(void)
{
  if (s_explore_count > 0 && s_explore_log_is_new) {
    return true;
  }
  return false;
}

/* Flash に残したログを RAM に戻す(電源を入れたときに 1 回呼ぶ)。何か戻せたら true。確かめの数が合わないものは戻さない */
bool log_load_from_flash(void)
{
  bool loaded = false;
  log_flash_header_t header;
  uint8_t header_bytes[LOG_HEADER_BYTES];
  flash_memory_read_block(FLASH_BLOCK_LOG, 0, header_bytes, LOG_HEADER_BYTES);
  memcpy(&header, header_bytes, sizeof(header));
  if (header.mark == LOG_FLASH_MARK && header.kind <= LOG_KIND_SENSOR) {
    log_kind_t kind = (log_kind_t)header.kind;
    int row_bytes = row_bytes_of(kind);
    int capacity = LOG_AREA_BYTES / row_bytes;
    if (header.count > 0 && header.count <= (uint32_t)capacity && header.write_row < (uint32_t)capacity) {
      uint32_t length = header.count * (uint32_t)row_bytes;
      flash_memory_read_block(FLASH_BLOCK_LOG, LOG_HEADER_BYTES, s_area, length);
      if (byte_sum(s_area, length) == header.checksum) {
        s_recorded_kind = kind;
        s_row_bytes = row_bytes;
        s_capacity = capacity;
        s_count = (int)header.count;
        s_write_row = (int)header.write_row;
        s_interval_ms = (int)header.interval_ms;
        s_periods_per_row = (int)header.periods_per_row;
        loaded = true;
      }
    }
  }
  explore_flash_header_t explore_header;
  uint8_t explore_header_bytes[EXPLORE_HEADER_BYTES];
  flash_memory_read_block(FLASH_BLOCK_EXPLORE, 0, explore_header_bytes, EXPLORE_HEADER_BYTES);
  memcpy(&explore_header, explore_header_bytes, sizeof(explore_header));
  if (explore_header.mark == EXPLORE_FLASH_MARK && explore_header.count > 0 && explore_header.count <= LOG_EXPLORE_ROW_MAX) {
    uint32_t length = explore_header.count * sizeof(explore_row_t);
    flash_memory_read_block(FLASH_BLOCK_EXPLORE, EXPLORE_HEADER_BYTES, s_explore_area, length);
    if (byte_sum(s_explore_area, length) == explore_header.checksum) {
      s_explore_count = (int)explore_header.count;
      loaded = true;
    }
  }
  return loaded;
}
