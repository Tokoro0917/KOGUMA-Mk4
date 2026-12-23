/*
 * params.c
 * コマンドで変えられる値の表と、Flash への保存。MK4 で足したもの(2026-11-28。docs/software.md の 8.3)
 *
 * ■ 表(s_params)
 * 1 行 = 名前(コマンドで使う。英数字と . _)、初めの値、下限、上限、説明。値は全部 float で持つ(0・1 の切り替えも)。
 * set で範囲の外の値を入れようとしたら、変えずに断る(sys/cmd.c が #ERR range を返す)。
 *
 * ■ Flash の形(drv/flash_memory.c の FLASH_AREA_PARAMS)
 *   [0] 目印 PARAMS_MARK
 *   [1] 書いた値の数 n
 *   [2]〜 値ごとに 2 語: 名前から作った数(name_number())、値(float の 4 バイトをそのまま)
 *   [2 + 2n] 確かめの数(それより前の語を全部足したもの。sys/flash.c と同じ考え)
 * 名前で照らし合わせるので、表に値を足したり並べ替えたりしても、前に保存した値はそのまま読める
 * (表にない名前は読み飛ばし、Flash にない値は初めの値のまま)。
 *
 * ■ ターンの調整(docs/ble.md の 5 章)
 * turn.<ターン>.pre_mm・post_mm は、そのターンの前距離・後距離に足す(ToraNeko の *_ADJUST_MM を、ビルドし直さずに変える)。
 * 例: run turn_test 1 turn.big90.post_mm=2.5 → 大回り 90° の後距離を 2.5mm 長くして 1 回走り、ログを返す。
 * slip.creep・slip.angle は、ターンの滑りの係数(2026-11-30)。0 でなければ、ctrl/run.c が、どの組・どの速さのターンでも
 * 滑ってずれる分を計算して前距離・後距離に足す(ctrl/turn_slip.c)。PC の tools/tune.py fit が決めて set・save する。
 *
 * ■ その 1 回だけ変える(コマンドの run <種類> 名前=値 …。docs/ble.md の 5 章)
 * params_backup() で今の値を写しておき、走り終わったら params_restore() で戻す。
 */
#include "sys/params.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "config/turn_params.h"
#include "ctrl/control.h"
#include "ctrl/current_ctrl.h"
#include "ctrl/run.h"
#include "drv/buzzer.h"
#include "drv/flash_memory.h"
#include "drv/imu.h"

#define PARAMS_MARK 0x50524D31  /* 保存した目印("PRM1" の文字コード) */

/* 表の 1 行 */
typedef struct {
  const char *name;        /* 名前 */
  float default_value;     /* 初めの値 */
  float min_value;         /* 下限 */
  float max_value;         /* 上限 */
  const char *description; /* 説明(get params で出す) */
} param_entry_t;

/* 表(並びは params.h の param_id_t と同じ) */
static const param_entry_t s_params[PARAM_COUNT] = {
  {"buzzer.mute", 0.0f, 0.0f, 1.0f, "1 = no sound"},
  {"current.limit_mA", 3000.0f, 0.0f, 5000.0f, "motor current limit [mA]"},
  {"log.div_ms", 0.0f, 0.0f, 100.0f, "run log interval [ms] (0 = default of each run)"},
  {"link.auto_send", 1.0f, 0.0f, 1.0f, "1 = send log after each run when BLE is connected"},
  {"ctrl.use_accel", 0.0f, 0.0f, 1.0f, "1 = speed feedback uses encoder + accelerometer (complementary filter)"},
  {"turn.test_set", (float)TURN_TEST_TURN_SET, 1.0f, 6.0f, "turn set for mode 3 (turn test)"},
  {"turn.big90.pre_mm", 0.0f, -30.0f, 30.0f, "added to the big90 pre straight [mm]"},
  {"turn.big90.post_mm", 0.0f, -30.0f, 30.0f, "added to the big90 post straight [mm]"},
  {"turn.big180.pre_mm", 0.0f, -30.0f, 30.0f, "added to the big180 pre straight [mm]"},
  {"turn.big180.post_mm", 0.0f, -30.0f, 30.0f, "added to the big180 post straight [mm]"},
  {"turn.in45.pre_mm", 0.0f, -30.0f, 30.0f, "added to the in45 pre straight [mm]"},
  {"turn.in45.post_mm", 0.0f, -30.0f, 30.0f, "added to the in45 post straight [mm]"},
  {"turn.in135.pre_mm", 0.0f, -30.0f, 30.0f, "added to the in135 pre straight [mm]"},
  {"turn.in135.post_mm", 0.0f, -30.0f, 30.0f, "added to the in135 post straight [mm]"},
  {"turn.out45.pre_mm", 0.0f, -30.0f, 30.0f, "added to the out45 pre straight [mm]"},
  {"turn.out45.post_mm", 0.0f, -30.0f, 30.0f, "added to the out45 post straight [mm]"},
  {"turn.out135.pre_mm", 0.0f, -30.0f, 30.0f, "added to the out135 pre straight [mm]"},
  {"turn.out135.post_mm", 0.0f, -30.0f, 30.0f, "added to the out135 post straight [mm]"},
  {"turn.v90.pre_mm", 0.0f, -30.0f, 30.0f, "added to the v90 pre straight [mm]"},
  {"turn.v90.post_mm", 0.0f, -30.0f, 30.0f, "added to the v90 post straight [mm]"},
  {"turn.fix_heading", 1.0f, 0.0f, 1.0f, "1 = big/diagonal turns end exactly on the maze direction (fixes the start heading error)"},
  {"imu.gyro_scale", 1.0f, 0.95f, 1.05f, "gyro scale correction (multiplied to the angular rate. BRINGUP.md chapter 7)"},
  {"ctrl.heading_reset", 1.0f, 0.0f, 1.0f, "1 = reset the heading reference while running between two walls (explore and fast run)"},
  {"slip.creep", 0.0f, -0.0001f, 0.0001f, "turn creep coefficient (tools/tune.py fit)"},
  {"slip.angle", 0.0f, -0.0001f, 0.0001f, "turn slip angle coefficient [rad/(mm/s2)] (tools/tune.py fit)"},
  {"ctrl.spin_guard", 0.0f, 0.0f, 1.0f, "1 = reduce the turning current when the wheels spin (encoder and gyro disagree)"},
};

static float s_values[PARAM_COUNT];   /* 今の値 */
static float s_backup[PARAM_COUNT];   /* params_backup() で写した値 */

/* 初めの値にする(起動時に 1 回、params_load() の前に呼ぶ) */
void params_init(void)
{
  for (int i = 0; i < PARAM_COUNT; i++) {
    s_values[i] = s_params[i].default_value;
  }
}

/* 名前から、照らし合わせに使う数を作る(1 文字ずつ、前の数 × 31 + 文字の番号。uint32_t に入りきらない分は捨てる) */
static uint32_t name_number(const char *name)
{
  uint32_t number = 0;
  for (int i = 0; name[i] != '\0'; i++) {
    number = number * 31 + (uint8_t)name[i];
  }
  return number;
}

/* float の 4 バイトを、そのまま uint32_t にする(Flash に書くため。memcpy は 4 バイトをそのまま写す) */
static uint32_t float_to_word(float value)
{
  uint32_t word = 0;
  memcpy(&word, &value, sizeof(word));
  return word;
}

static float word_to_float(uint32_t word)
{
  float value = 0.0f;
  memcpy(&value, &word, sizeof(value));
  return value;
}

/* Flash から読む。保存したことがあり、確かめの数が合えば true(合わなければ、今の値のまま) */
bool params_load(void)
{
  if (flash_memory_read_word(FLASH_AREA_PARAMS, 0) != PARAMS_MARK) {
    return false;
  }
  uint32_t count = flash_memory_read_word(FLASH_AREA_PARAMS, 1);
  if (count > 500) {
    return false;  /* 壊れている */
  }
  /* まず確かめの数を調べる */
  uint32_t sum = PARAMS_MARK + count;
  for (uint32_t i = 0; i < count * 2; i++) {
    sum = sum + flash_memory_read_word(FLASH_AREA_PARAMS, 2 + i);
  }
  if (sum != flash_memory_read_word(FLASH_AREA_PARAMS, 2 + count * 2)) {
    return false;
  }
  /* 名前が合う値だけ、範囲の中なら入れる */
  for (uint32_t i = 0; i < count; i++) {
    uint32_t number = flash_memory_read_word(FLASH_AREA_PARAMS, 2 + i * 2);
    float value = word_to_float(flash_memory_read_word(FLASH_AREA_PARAMS, 3 + i * 2));
    for (int index = 0; index < PARAM_COUNT; index++) {
      if (name_number(s_params[index].name) == number) {
        params_set_by_index(index, value);
      }
    }
  }
  return true;
}

/* 今の値を Flash に書く(止まっているときに呼ぶ)。うまくいったら true */
bool params_save(void)
{
  if (!flash_memory_erase(FLASH_AREA_PARAMS)) {
    return false;
  }
  bool ok = true;
  uint32_t sum = 0;
  int index_in_flash = 0;
  uint32_t words[2] = {PARAMS_MARK, PARAM_COUNT};
  for (int i = 0; i < 2; i++) {
    ok = ok && flash_memory_write_word(FLASH_AREA_PARAMS, index_in_flash, words[i]);
    sum = sum + words[i];
    index_in_flash = index_in_flash + 1;
  }
  for (int index = 0; index < PARAM_COUNT; index++) {
    uint32_t number = name_number(s_params[index].name);
    uint32_t value_word = float_to_word(s_values[index]);
    ok = ok && flash_memory_write_word(FLASH_AREA_PARAMS, index_in_flash, number);
    ok = ok && flash_memory_write_word(FLASH_AREA_PARAMS, index_in_flash + 1, value_word);
    sum = sum + number + value_word;
    index_in_flash = index_in_flash + 2;
  }
  ok = ok && flash_memory_write_word(FLASH_AREA_PARAMS, index_in_flash, sum);
  return ok;
}

/* 値を、それを使う所に渡す(起動したとき、set・読み込みのあとに呼ぶ) */
void params_apply(void)
{
  buzzer_set_mute(s_values[PARAM_BUZZER_MUTE] > 0.5f);
  current_ctrl_set_limit_mA(s_values[PARAM_CURRENT_LIMIT_MA]);
  control_set_use_estimated_speed(s_values[PARAM_CTRL_USE_ACCEL] > 0.5f);
  control_set_spin_guard(s_values[PARAM_CTRL_SPIN_GUARD] > 0.5f);
  /* ターンごとの前距離・後距離に足す分(ctrl/run.c。並びは run_fast_turn_t と同じ) */
  run_fast_set_turn_extra(RUN_FAST_TURN_BIG90, s_values[PARAM_TURN_BIG90_PRE_MM], s_values[PARAM_TURN_BIG90_POST_MM]);
  run_fast_set_turn_extra(RUN_FAST_TURN_BIG180, s_values[PARAM_TURN_BIG180_PRE_MM], s_values[PARAM_TURN_BIG180_POST_MM]);
  run_fast_set_turn_extra(RUN_FAST_TURN_IN45, s_values[PARAM_TURN_IN45_PRE_MM], s_values[PARAM_TURN_IN45_POST_MM]);
  run_fast_set_turn_extra(RUN_FAST_TURN_IN135, s_values[PARAM_TURN_IN135_PRE_MM], s_values[PARAM_TURN_IN135_POST_MM]);
  run_fast_set_turn_extra(RUN_FAST_TURN_OUT45, s_values[PARAM_TURN_OUT45_PRE_MM], s_values[PARAM_TURN_OUT45_POST_MM]);
  run_fast_set_turn_extra(RUN_FAST_TURN_OUT135, s_values[PARAM_TURN_OUT135_PRE_MM], s_values[PARAM_TURN_OUT135_POST_MM]);
  run_fast_set_turn_extra(RUN_FAST_TURN_V90, s_values[PARAM_TURN_V90_PRE_MM], s_values[PARAM_TURN_V90_POST_MM]);
  run_set_turn_heading_fix(s_values[PARAM_TURN_FIX_HEADING] > 0.5f);
  imu_set_gyro_scale(s_values[PARAM_IMU_GYRO_SCALE]);
  run_set_heading_auto_reset(s_values[PARAM_CTRL_HEADING_RESET] > 0.5f);
  /* ターンの滑りの係数(ctrl/run.c が、今の組の前距離・後距離に足す分を計算し直す) */
  run_fast_set_slip(s_values[PARAM_SLIP_CREEP], s_values[PARAM_SLIP_ANGLE]);
}

/* 番号 id の今の値 */
float params_get(param_id_t id)
{
  return s_values[id];
}

/* 名前 name の、表の何番目か。なければ -1 */
int params_find(const char *name)
{
  for (int index = 0; index < PARAM_COUNT; index++) {
    if (strcmp(s_params[index].name, name) == 0) {
      return index;
    }
  }
  return -1;
}

/* 表の index 番目の名前(index が範囲の外なら "") */
const char *params_get_name(int index)
{
  if (index < 0 || index >= PARAM_COUNT) {
    return "";
  }
  return s_params[index].name;
}

/* 表の index 番目の今の値 */
float params_get_by_index(int index)
{
  if (index < 0 || index >= PARAM_COUNT) {
    return 0.0f;
  }
  return s_values[index];
}

/* 表の index 番目の値を value にする。範囲の外なら変えずに false */
bool params_set_by_index(int index, float value)
{
  if (index < 0 || index >= PARAM_COUNT) {
    return false;
  }
  /* 「下限以上 かつ 上限以下」でなければ入れない。nan(数でない値)はどの比べ方も false になるので、
   * 「下限より小さい か 上限より大きい」で調べると nan が通ってしまう(2026-11-29 に直した) */
  bool in_range = value >= s_params[index].min_value && value <= s_params[index].max_value;
  if (!in_range) {
    return false;
  }
  s_values[index] = value;
  return true;
}

/* 全部の値を「名前=値 (下限〜上限) 説明」の形で出す(コマンドの get params) */
void params_print_all(void)
{
  for (int index = 0; index < PARAM_COUNT; index++) {
    printf("%s=%g (%g..%g) %s\r\n", s_params[index].name, s_values[index],
           s_params[index].min_value, s_params[index].max_value, s_params[index].description);
  }
}

/* 今の値を写しておく(その 1 回だけ変える前に) */
void params_backup(void)
{
  for (int i = 0; i < PARAM_COUNT; i++) {
    s_backup[i] = s_values[i];
  }
}

/* params_backup() で写した値に戻す */
void params_restore(void)
{
  for (int i = 0; i < PARAM_COUNT; i++) {
    s_values[i] = s_backup[i];
  }
  params_apply();
}
